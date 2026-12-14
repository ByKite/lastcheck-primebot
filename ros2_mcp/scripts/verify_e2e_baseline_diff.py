"""20 synthetic JPEG pairs. Time decoding through verdict, excluding rendering and travel."""

import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median

import cv2
from lastcheck.aimdk_schema import SRV_CAPTURE_JPEG, RobotModel
from lastcheck.checkpoints import CHECKPOINTS
from lastcheck.checkpoints import InspectionVerdict as Verdict
from lastcheck.patrol_runtime import LastCheckPatrolRuntime
from lastcheck.vision_diff import compare_jpegs, generate_jpeg


def main():
    cv2.setNumThreads(3)
    keys = list(CHECKPOINTS)
    safe, risk, manual = Verdict.VERIFIED_SAFE, Verdict.ANOMALY_FLAGGED, Verdict.NEEDS_HUMAN_CHECK
    t1, q1 = RobotModel.T1_PRO, RobotModel.Q1_EXPLORER
    cases = [(t1, keys[i % 4], "safe", safe) for i in range(6)]
    cases += [(t1, key, "anomaly", risk) for key in keys for _ in range(2)]
    cases += [(t1, key, scene, manual) for key, scene in zip(keys, ["occluded", "dark"]*2)]
    cases += [(q1, keys[2], "occluded", manual), (q1, keys[3], "dark", manual)]
    references = {key: generate_jpeg(key, jitter=False) for key in keys}
    rows = []
    for i, (model, key, scene, expected) in enumerate(cases):
        settings = {"seed": 107+i, "brightness": (25, -25, 17, -19, 22, -23)[i % 6]}
        if key == "kitchen_stove" and scene == "anomaly":
            settings.update(angle=60 if i % 2 else 35, flame=bool(i % 2))
        photo = generate_jpeg(key, scene, **settings)
        runtime = LastCheckPatrolRuntime(model, baselines=references, simulated_frames={key: photo})
        receipt = runtime.run(checkpoint_id=key)
        assert receipt.status == "COMPLETED" and len(receipt.results) == 1
        row = receipt.results[0]
        captured = any(e.endpoint == SRV_CAPTURE_JPEG for e in runtime.io.events)
        if model == q1 and key == "desk_power_strip":
            assert not captured and row["reason_code"] == "UNREACHABLE_LOW_CLEARANCE"
            # Separately replay a blocked view for JPEG timing. Never substitute
            # that verdict for the robot's pre-capture clearance decision.
            replay = asdict(compare_jpegs(key, references[key], photo))
            assert replay["verdict"] == manual
            row["offline_replay"] = replay
        else:
            assert captured
        rows.append(dict(row, case_id=i+1, robot_model=model, scenario=scene, expected=expected,
                         capture_requested=captured, perturbation=settings))
        print(f"{i+1:02} {model.value:12} {key:21} {scene:9} {row['verdict'].value:18} {row['reason_code']}")

    images = [r.get("offline_replay", r) for r in rows]
    latency = [r["processing_ms"] for r in images]
    anomalies = [r for r in rows if r["expected"] == risk]
    unknown = [r for r in rows if r["expected"] == manual]
    report = {
        "total_cases": len(rows),
        "exact_verdict_accuracy": mean(r["verdict"] == r["expected"] for r in rows),
        "anomaly_recall": mean(r["verdict"] == risk for r in anomalies),
        "false_safe_on_anomaly": sum(r["verdict"] == safe for r in anomalies),
        "honest_human_check_recall": mean(r["verdict"] == manual for r in unknown),
        "avg_processing_ms": round(mean(latency), 3),
        "median_processing_ms": round(median(latency), 3),
        "avg_jpeg_kb": round(mean(r["current_jpeg_bytes"] for r in images) / 1024, 3),
        "measurement": "20 synthetic 1920x1080 pairs; 19 simulated captures + 1 offline replay; "
                       "decode through decision; current JPEG bytes / 1024",
    }
    print(json.dumps(report, indent=2))
    report["cases"] = rows
    path = Path(__file__).parents[1] / "e2e_diff_report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
