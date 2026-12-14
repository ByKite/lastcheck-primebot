"""ROS Humble entry point: run once under launch or serve a live MCP session."""

import argparse
import json
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

from .aimdk_schema import RobotModel
from .checkpoints import CHECKPOINTS
from .mcp_server import Server
from .patrol_runtime import LastCheckPatrolRuntime
from .ros2_transport import RclpyTransportAdapter


def main():
    import rclpy

    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=list(RobotModel), required=True)
    parser.add_argument("--baselines", type=Path, required=True)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--enable-real-camera", action="store_true",
                        help="仅在确认现场无人且合规基线就绪后允许实机拍照")
    args = parser.parse_args()
    root = args.baselines / args.model
    references = {k: (root / f"{k}.jpg").read_bytes() for k in CHECKPOINTS
                  if (root / f"{k}.jpg").is_file()}
    rclpy.init(args=[])
    node = rclpy.create_node("lastcheck_patrol")
    io = RclpyTransportAdapter(node, args.model)
    runtime = LastCheckPatrolRuntime(
        args.model, io, baselines=references,
        allow_real_camera=args.enable_real_camera,
        scene_clear_checker=None,  # 赛程二接入实机无人确认回调后再放行拍摄
    )
    thread = Thread(target=rclpy.spin, args=(node,), daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 10
        while not io.fresh() and monotonic() < deadline:
            sleep(.05)
        if not io.fresh():
            raise RuntimeError("未收到有效的里程计、测距、IMU 和电量数据")
        if args.once:
            receipt = runtime.run()
            print(json.dumps(receipt.to_dict(), ensure_ascii=False), flush=True)
            if receipt.status != "COMPLETED":
                raise SystemExit(1)
        else:
            Server(runtime).serve()
    finally:
        if runtime.active:
            runtime.emergency_stop()
        if rclpy.ok():
            rclpy.shutdown()
        thread.join(timeout=2)
        node.destroy_node()


if __name__ == "__main__":
    main()
