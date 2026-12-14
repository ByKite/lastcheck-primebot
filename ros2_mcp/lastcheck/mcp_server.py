"""Newline-delimited JSON-RPC over stdio. Only protocol messages go to stdout."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from .aimdk_schema import RobotModel
from .checkpoints import CHECKPOINTS
from .patrol_runtime import LastCheckPatrolRuntime
from .scenes import SCENARIOS

START = "start_lastcheck_patrol"
SINGLE = "inspect_single_checkpoint"
GET = "get_patrol_receipt"
STOP = "emergency_stop"
MODEL = {"type": "string", "enum": list(RobotModel)}
SCENE = {"type": "string", "enum": list(SCENARIOS)}


def tool(name, description, fields, required=()):
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": fields, "required": list(required), "additionalProperties": False}}


TOOLS = [
    tool(START, "执行离家巡检，场景覆盖仅限模拟环境", {
        "robot_model": MODEL, "scenario_overrides": {"type": "object", "additionalProperties": False,
                                                     "properties": dict.fromkeys(CHECKPOINTS, SCENE)}}),
    tool(SINGLE, "复核单个点位", {"robot_model": MODEL, "checkpoint_id": {
        "type": "string", "enum": list(CHECKPOINTS)}, "scenario": SCENE}, ("checkpoint_id",)),
    tool(GET, "读取最近一次回执和三态计数", {}),
    tool(STOP, "立即制动并切换阻尼模式", {}),
]


class Server:
    def __init__(self, runtime=None):
        self.live = runtime is not None
        self.runtime = runtime or LastCheckPatrolRuntime()
        self.last = None
        self.lock = Lock()
        self.generation = 0

    def call(self, name, args, generation):
        schema = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
        if (schema is None or not isinstance(args, dict) or args.keys() - schema["properties"].keys()
                or set(schema["required"]) - args.keys()):
            raise ValueError("工具名或参数不正确")
        for key, value in args.items():
            field = schema["properties"][key]
            if "enum" in field and value not in field["enum"]:
                raise ValueError("参数取值无效")
        if name == GET:
            return self.last or {"status": "NO_RECEIPT"}
        with self.lock:
            if name == STOP:
                self.generation += 1
                return self.runtime.emergency_stop()
            if generation != self.generation:
                raise ValueError("急停已取消排队巡检")
            model = args.get("robot_model", self.runtime.model if self.live else RobotModel.T1_PRO)
            if self.live and model != self.runtime.model:
                raise ValueError("机型与当前节点不符")
            if not self.live:
                self.runtime = LastCheckPatrolRuntime(model)
            runtime = self.runtime
        scenarios = args.get("scenario_overrides", {})
        if not isinstance(scenarios, dict):
            raise TypeError("场景覆盖必须为对象")
        if "scenario" in args:
            scenarios = {args["checkpoint_id"]: args["scenario"]}
        receipt = runtime.run(scenarios, checkpoint_id=args.get("checkpoint_id"))
        self.last = receipt.to_dict()
        return self.last

    def dispatch(self, req, generation):
        valid = isinstance(req, dict) and req.get("jsonrpc") == "2.0" and isinstance(req.get("method"), str)
        response = {"jsonrpc": "2.0", "id": req.get("id") if valid else None}
        if not valid:
            return {**response, "error": {"code": -32600, "message": "Invalid Request"}}
        if "id" not in req:
            return None
        method, params = req["method"], req.get("params", {})
        try:
            if not isinstance(params, dict):
                raise TypeError("参数必须为对象")
            if method == "initialize":
                version = params.get("protocolVersion")
                result = {"protocolVersion": version if version in (
                    "2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25") else "2025-06-18",
                    "capabilities": {"tools": {}}, "serverInfo": {"name": "lastcheck-primebot", "version": "1.0.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                data = self.call(params.get("name"), params.get("arguments", {}), generation)
                result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                          "structuredContent": data, "isError": False}
            else:
                return {**response, "error": {"code": -32601, "message": "Method not found"}}
            return {**response, "result": result}
        except (ValueError, TypeError):
            return {**response, "error": {"code": -32602, "message": "Invalid params"}}
        except Exception:  # noqa: BLE001 - never expose driver errors on the wire
            return {**response, "error": {"code": -32603, "message": "Internal error"}}

    def serve(self):
        output = Lock()

        def send(response):
            if response is not None:
                with output:
                    print(json.dumps(response, ensure_ascii=False, allow_nan=False), flush=True)

        def handle(req, generation):
            send(self.dispatch(req, generation))

        # A blocking patrol must never prevent the reader from dispatching STOP.
        with ThreadPoolExecutor(max_workers=1) as worker:
            for line in sys.stdin:
                try:
                    req = json.loads(line)
                except ValueError:
                    send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                    continue
                params = req.get("params") if isinstance(req, dict) else None
                if isinstance(params, dict) and params.get("name") == STOP:
                    handle(req, self.generation)
                else:
                    worker.submit(handle, req, self.generation)


if __name__ == "__main__":
    Server().serve()
