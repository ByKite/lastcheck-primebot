#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../ros2_mcp"
uv run pytest -q
uv run python scripts/verify_e2e_baseline_diff.py
uv run python - <<'PY'
import json
import subprocess
import sys
from pathlib import Path

report = json.loads(Path("e2e_diff_report.json").read_text())
assert report["total_cases"] == len(report["cases"]) == 20
assert report["false_safe_on_anomaly"] == 0
assert report["exact_verdict_accuracy"] >= .95
requests = [
    ("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "verify", "version": "1"}}),
    ("tools/list", {}),
    ("tools/call", {"name": "inspect_single_checkpoint",
                    "arguments": {"checkpoint_id": "kitchen_stove", "scenario": "anomaly"}}),
]
lines = [json.dumps({"jsonrpc":"2.0", "id":i, "method":m, "params":p}) for i,(m,p) in enumerate(requests)]
lines.insert(1, json.dumps({"jsonrpc":"2.0", "method":"notifications/initialized"}))
proc = subprocess.run([sys.executable, "-m", "lastcheck.mcp_server"], text=True, check=True,
                      input="\n".join(lines)+"\n", capture_output=True, timeout=30)
responses = list(map(json.loads, proc.stdout.splitlines()))
assert [r["id"] for r in responses] == [0, 1, 2]
assert all(r["jsonrpc"] == "2.0" and "result" in r for r in responses)
assert {t["name"] for t in responses[1]["result"]["tools"]} == {
    "start_lastcheck_patrol", "inspect_single_checkpoint", "get_patrol_receipt", "emergency_stop"}
receipt = json.loads(responses[2]["result"]["content"][0]["text"])
assert receipt["status"] == "COMPLETED" and receipt["patrol_id"]
assert receipt["summary"]["ANOMALY_FLAGGED"] == 1 and len(receipt["alerts"]) == 1
assert receipt["results"][0]["checkpoint_id"] == "kitchen_stove"
print("MCP stdio：握手、4 个工具、单点告警回执通过")
PY
