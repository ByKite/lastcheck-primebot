import json
import math
import subprocess
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache
from threading import Event
from types import SimpleNamespace as Obj

import cv2
import numpy as np
import pytest
from lastcheck import aimdk_schema as sdk
from lastcheck.checkpoints import CHECKPOINTS, FORBIDDEN_PHYSICAL_ACTUATIONS
from lastcheck.checkpoints import InspectionVerdict as Verdict
from lastcheck.mcp_server import START, STOP, Server
from lastcheck.patrol_runtime import DESK_EDGE, SOURCE, LastCheckPatrolRuntime
from lastcheck.ros2_transport import (
    AIMDK_FIELD_MAPPINGS,
    RclpyTransportAdapter,
    SimulatedTransportAdapter,
)
from lastcheck.vision_diff import compare_jpegs, generate_jpeg

T1, Q1 = sdk.RobotModel.T1_PRO, sdk.RobotModel.Q1_EXPLORER
STOVE, WINDOW, DESK, DRAIN = CHECKPOINTS


@lru_cache(maxsize=4)
def reference(key):
    return generate_jpeg(key, jitter=False)


def messages(io, endpoint):
    return [e.payload for e in io.events if e.endpoint == endpoint]


def actions(io):
    return [p["command.action.value"] for p in messages(io, sdk.SRV_SET_MC_ACTION)]


def assert_stopped(io):
    brake, damping = io.events[-2:]
    assert brake.endpoint == sdk.TOPIC_LOCOMOTION_VELOCITY
    assert brake.payload["forward_velocity"] == brake.payload["angular_velocity"] == brake.payload["level"] == 0
    assert damping.endpoint == sdk.SRV_SET_MC_ACTION and damping.payload["command.action.value"] == 2


@pytest.fixture(scope="module")
def t1():
    run = LastCheckPatrolRuntime(speed_mps=.2)
    run.run({STOVE: "anomaly", DESK: "anomaly"})
    return run


@pytest.fixture(scope="module")
def q1():
    run = LastCheckPatrolRuntime(Q1, speed_mps=.9)
    run.run()
    return run


def test_contract():
    assert sdk.ROBOT_CAPABILITIES[T1].camera_ids == ("head_stereo_left", "head_stereo_right")
    assert sdk.ROBOT_CAPABILITIES[Q1].camera_ids == ("head_monocular_centra",)
    assert sdk.TOPIC_LOCOMOTION_VELOCITY == "/aima/mc/locomotion/velocity"
    assert sdk.SRV_CAPTURE_JPEG == "/aima/hal/camera/CaptureJpegImage"
    assert sdk.ROBOT_CAPABILITIES[T1].quadruped_height_m < CHECKPOINTS[DESK].clearance_m < .88
    assert sdk.McAction.BIPED_TO_QUADRUPED == 20 and sdk.McAction.QUADRUPED_TO_BIPED == 10
    assert sdk.TouchEvent.TOUCH_EVENT_DOUBLE_CLICK == 2
    assert sdk.LedStripMode.LED_CUSTOM_BLINK == 255


@pytest.mark.parametrize("source", sorted(sdk.BUILTIN_INPUT_SOURCES))
def test_reserved_source_rejected_before_dispatch(source):
    io = SimulatedTransportAdapter()
    with pytest.raises(ValueError):
        LastCheckPatrolRuntime(transport=io, source=source)
    assert not io.events


def test_registration_precedes_motion(t1):
    first = t1.io.events[0]
    assert first.endpoint == sdk.SRV_SET_MC_INPUT_SOURCE
    assert first.payload == {"action.value": 1001, "input_source.name": "lastcheck_patrol",
                             "input_source.priority": 35, "input_source.timeout": 1000}


def test_t1_switch_waits_for_ack_and_controls_light(t1):
    io = t1.io
    assert actions(io) == [300, 20, 102, 10, 300]
    commands = [e for e in io.events if e.endpoint == sdk.SRV_SET_MC_ACTION]
    for start, end in [(commands[1], commands[2]), (commands[3], commands[4])]:
        between = io.events[io.events.index(start)+1:io.events.index(end)]
        assert between and all(e.endpoint == sdk.SRV_GET_MC_ACTION for e in between)
        assert between[-1].timestamp_ms - start.timestamp_ms >= 80
    assert [p["brightness"] for p in messages(io, sdk.SRV_SET_NECK_LIGHT)] == [70, 35, 95, 85, 0]
    assert all(p["camera_id"] == "head_stereo_left" for p in messages(io, sdk.SRV_CAPTURE_JPEG))
    assert [r["morphology"] for r in t1.receipt.results] == ["biped", "biped", "quadruped", "quadruped"]


def test_wrong_running_action_is_not_transition_ack():
    class Stale(SimulatedTransportAdapter):
        def call_service(self, endpoint, payload):
            reply = super().call_service(endpoint, payload)
            if endpoint == sdk.SRV_GET_MC_ACTION:
                return {"action": 300, "status": "RUNNING"}
            return reply

    run = LastCheckPatrolRuntime(transport=Stale())
    assert run.run(checkpoint_id=DESK).stop_reason == "ACTION_TIMEOUT"
    assert actions(run.io) == [20, 2]
    assert_stopped(run.io)


def test_q1_hardware_gates(q1):
    io = q1.io
    assert actions(io) == [1007, 1011]
    assert not messages(io, sdk.SRV_SET_NECK_LIGHT)
    assert all(not p["level"] for p in messages(io, sdk.TOPIC_LOCOMOTION_VELOCITY))
    assert [p["camera_id"] for p in messages(io, sdk.SRV_CAPTURE_JPEG)] == ["head_monocular_centra"]*3
    assert q1.receipt.results[3]["verdict"] == Verdict.VERIFIED_SAFE
    assert q1.receipt.to_dict()["summary"]["NEEDS_HUMAN_CHECK"] == 1


def test_q1_stops_at_desk_edge_even_with_safe_image():
    run = LastCheckPatrolRuntime(Q1, simulated_frames={DESK: reference(DESK)})
    row = run.run(checkpoint_id=DESK).results[0]
    assert row["verdict"] == Verdict.NEEDS_HUMAN_CHECK
    assert row["reason_code"] == "UNREACHABLE_LOW_CLEARANCE"
    assert math.dist((run.io.sensors.x, run.io.sensors.y), DESK_EDGE[:2]) < .04
    assert not messages(run.io, sdk.SRV_CAPTURE_JPEG)
    assert run.io.sensors.speed == 0


@pytest.mark.parametrize("scenario", ["oblique", "dark"])
def test_q1_drain_requires_clear_view(scenario):
    row = LastCheckPatrolRuntime(Q1).run({DRAIN: scenario}, checkpoint_id=DRAIN).results[0]
    assert row["verdict"] == Verdict.NEEDS_HUMAN_CHECK


def test_velocity_deadband_pitch_and_limits(t1, q1):
    for run, expected in [(t1, .26), (q1, .55)]:
        velocities = messages(run.io, sdk.TOPIC_LOCOMOTION_VELOCITY)
        assert {p["forward_velocity"] for p in velocities} == {0., expected}
        assert all(p["source"] == SOURCE and p["pitch_velocity"] == 0 for p in velocities)
        assert all(not p["angular_velocity"] or abs(p["angular_velocity"]) > .2 for p in velocities)


def test_capture_after_continuous_brake(t1):
    for i, event in enumerate(t1.io.events):
        if event.endpoint == sdk.SRV_CAPTURE_JPEG:
            last = next(e for e in reversed(t1.io.events[:i]) if e.kind == "topic")
            assert last.payload["forward_velocity"] == last.payload["angular_velocity"] == 0
            assert event.timestamp_ms - last.timestamp_ms >= 400


@pytest.mark.parametrize(("sensor", "value"), [("omega", -.05), ("speed", .0001)])
def test_unsettled_refuses_photo(sensor, value):
    class Vibrating(SimulatedTransportAdapter):
        def publish_velocity(self, message):
            super().publish_velocity(message)
            if not message.forward_velocity and not message.angular_velocity:
                self.update(**{sensor: value})

    run = LastCheckPatrolRuntime(transport=Vibrating())
    row = run.run(checkpoint_id=STOVE).results[0]
    assert row["verdict"] == Verdict.NEEDS_HUMAN_CHECK and row["reason_code"] == "SETTLE_TIMEOUT"
    assert not messages(run.io, sdk.SRV_CAPTURE_JPEG)
    assert_stopped(run.io)


def test_transient_motion_resets_quiet_period():
    class Bump(SimulatedTransportAdapter):
        def advance(self, ms):
            super().advance(ms)
            if self.clock == 360:
                self.update(omega=.08)
                self.update(omega=0.)

    run = LastCheckPatrolRuntime(transport=Bump())
    assert run._settle(0.) and run.io.clock >= 760


def test_watchdog_fires_without_another_command():
    run = LastCheckPatrolRuntime()
    run._velocity(.4)
    run.io.advance(1000)
    assert run.io.sensors.speed == .4
    run.io.advance(1)
    assert run.stop_reason == "VELOCITY_TIMEOUT"
    assert_stopped(run.io)


@pytest.mark.parametrize(("fields", "reason"), [
    ({"tof_distance_m": .449}, "TOF_OBSTACLE"), ({"imu_tilt_deg": 12.01}, "IMU_TILT"),
    ({"bms_soc_pct": 14.99}, "LOW_BATTERY"), ({"touch_event": 2}, "DOUBLE_CLICK"),
    ({"tof_distance_m": math.nan}, "INVALID_TELEMETRY"),
])
def test_emergency_interrupts_in_flight_and_latches(fields, reason):
    run = LastCheckPatrolRuntime()
    run._velocity(.38)
    run.io.update(tof_distance_m=.45, imu_tilt_deg=12., bms_soc_pct=15., touch_event=1)
    assert not run.stop_reason
    run.io.update(**fields)
    assert run.stop_reason == reason
    with pytest.raises(ValueError):
        run.run()
    assert_stopped(run.io)


def test_partial_receipt_survives_mid_route_stop():
    run = LastCheckPatrolRuntime()
    advance = run.io.advance

    def interrupt(ms):
        advance(ms)
        if run.receipt.results and run.io.sensors.speed:
            run.io.update(touch_event=2)

    run.io.advance = interrupt
    receipt = run.run().to_dict()
    assert receipt["status"] == "STOPPED" and receipt["stop_reason"] == "DOUBLE_CLICK"
    assert len(receipt["results"]) == 1 and receipt["uninspected"] == [WINDOW, DESK, DRAIN]
    assert_stopped(run.io)


def test_alerts_only_and_no_actuators(t1):
    assert [a["checkpoint_id"] for a in t1.receipt.alerts] == [STOVE, DESK]
    assert len(messages(t1.io, sdk.SRV_PLAY_TTS)) == 2
    assert messages(t1.io, sdk.SRV_LED_STRIP) == [
        {"led_strip_mode": 255, "r": 220, "g": 38, "b": 38, "period": 500}]*2
    assert {e.endpoint for e in t1.io.events} == {
        sdk.SRV_SET_MC_INPUT_SOURCE, sdk.SRV_SET_MC_ACTION, sdk.SRV_GET_MC_ACTION,
        sdk.TOPIC_LOCOMOTION_VELOCITY, sdk.SRV_SET_NECK_LIGHT, sdk.SRV_CAPTURE_JPEG,
        sdk.SRV_LED_STRIP, sdk.SRV_PLAY_TTS}
    assert all(name not in str(t1.io.events) for name in FORBIDDEN_PHYSICAL_ACTUATIONS)


@pytest.mark.parametrize("key", CHECKPOINTS)
def test_1080p_reference_vs_reprojected_scene(key):
    a = reference(key)
    b = generate_jpeg(key, seed=0, brightness=25)
    assert cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR).shape == (1080, 1920, 3)
    result = compare_jpegs(key, a, b)
    assert result.verdict == Verdict.VERIFIED_SAFE and result.alignment_inliers >= 16
    assert result.current_jpeg_bytes == len(b) and result.baseline_jpeg_bytes == len(a)


@pytest.mark.parametrize("key", CHECKPOINTS)
def test_real_hazard_under_negative_exposure_shift(key):
    frame = generate_jpeg(key, "anomaly", seed=1, brightness=-25, angle=35, flame=False)
    diff = compare_jpegs(key, reference(key), frame)
    assert diff.verdict == Verdict.ANOMALY_FLAGGED
    assert diff.bbox_xywh and diff.roi_delta_score > 0 and diff.processing_ms > 0
    assert 0 < diff.confidence <= 1


@pytest.mark.parametrize("scene", ["occluded", "dark", "blur", "oblique"])
def test_quality_gates(scene):
    result = compare_jpegs(STOVE, reference(STOVE), generate_jpeg(STOVE, scene))
    assert result.verdict == Verdict.NEEDS_HUMAN_CHECK


def test_corrupted_missing_or_flat_frames():
    a = reference(WINDOW)
    for b in [a[:8000], b"", cv2.imencode(".jpg", np.full((1080, 1920), 120, np.uint8))[1].tobytes()]:
        assert compare_jpegs(WINDOW, a, b).verdict == Verdict.NEEDS_HUMAN_CHECK
        assert compare_jpegs(WINDOW, b, a).verdict == Verdict.NEEDS_HUMAN_CHECK


def test_camera_timeout_does_not_replace_missing_evidence():
    class Offline(SimulatedTransportAdapter):
        def call_service(self, endpoint, payload):
            if endpoint == sdk.SRV_CAPTURE_JPEG:
                raise TimeoutError
            return super().call_service(endpoint, payload)

    run = LastCheckPatrolRuntime(transport=Offline())
    row = run.run(checkpoint_id=STOVE).results[0]
    assert row["verdict"] == Verdict.NEEDS_HUMAN_CHECK and row["reason_code"] == "CAPTURE_FAILED"


class FakeNode:
    def __init__(self):
        self.requests = {}
        self.subscriptions = {}
        self.published = []
        self.code = 0

    def create_publisher(self, cls, topic, depth):
        assert topic == sdk.TOPIC_LOCOMOTION_VELOCITY and depth == 1
        return Obj(publish=self.published.append)

    def create_subscription(self, cls, topic, callback, qos):
        self.subscriptions[topic] = callback

    def create_timer(self, period, callback):
        self.tick = callback

    def get_clock(self):
        return Obj(now=lambda: Obj(to_msg=lambda: 42))

    def create_client(self, cls, endpoint):
        def send(request):
            self.requests[endpoint] = request
            future = Future()
            header = Obj(code=self.code)
            body = Obj(header=header, status=Obj(value=1, SUCCESS=1))
            if endpoint == sdk.SRV_GET_MC_ACTION:
                future.set_result(Obj(header=header, info=Obj(current_action=Obj(value=20),
                                                               status=Obj(value=100, RUNNING=100))))
            elif endpoint == sdk.SRV_CAPTURE_JPEG:
                future.set_result(Obj(response=body, jpeg=Obj(camera_id=request.camera_id, image=Obj(data=[45, 2]))))
            elif endpoint in (sdk.SRV_SET_MC_ACTION, sdk.SRV_SET_MC_INPUT_SOURCE):
                future.set_result(Obj(response=Obj(header=header, state=Obj(value=400, SUCCESS=1, RUNNING=400))))
            else:
                future.set_result(Obj(header=body))
            return future

        return Obj(call_async=send)


def fake_type(name):
    if "/srv/" in name:
        return Obj(Request=lambda: Obj(action=Obj(), input_source=Obj(), command=Obj(action=Obj()), tts_req=Obj()))
    return lambda: Obj(header=Obj())


def test_ros_wire_fields_and_response_decoding(t1):
    node = FakeNode()
    io = RclpyTransportAdapter(node, T1, types=fake_type)
    assert len(AIMDK_FIELD_MAPPINGS) >= 12
    for endpoint in io.clients:
        reply = io.call_service(endpoint, messages(t1.io, endpoint)[0])
        if endpoint == sdk.SRV_CAPTURE_JPEG:
            assert reply["jpeg"] == bytes([45, 2])
        if endpoint == sdk.SRV_GET_MC_ACTION:
            assert reply == {"action": 20, "status": "RUNNING", "switch_ready": True}
    source = node.requests[sdk.SRV_SET_MC_INPUT_SOURCE]
    assert source.action.value == 1001 and source.input_source.priority == 35
    assert node.requests[sdk.SRV_SET_MC_ACTION].command.action.value == 300
    assert node.requests[sdk.SRV_LED_STRIP].led_strip_mode == 255
    assert "人工" in node.requests[sdk.SRV_PLAY_TTS].tts_req.text
    io.publish_velocity(sdk.McLocomotionVelocity(SOURCE, forward_velocity=.4, pitch_velocity=.8))
    msg = node.published[0]
    assert msg.header.stamp == 42 and msg.forward_velocity == .4 and msg.pitch_velocity == 0.
    node.code = 12
    with pytest.raises(RuntimeError):
        io.call_service(sdk.SRV_GET_MC_ACTION, {})


def test_live_q1_subscriptions_and_emergency_callback():
    node = FakeNode()
    io = RclpyTransportAdapter(node, Q1, types=fake_type)
    run = LastCheckPatrolRuntime(Q1, io)
    assert sdk.SRV_SET_NECK_LIGHT not in io.clients and sdk.TOPIC_T1_IMU_STATE not in node.subscriptions
    assert not io.fresh()
    cb = node.subscriptions
    cb[sdk.TOPIC_BMS_STATE](Obj(remaining_capacity_percentage=45))
    cb["/lastcheck/tof"](Obj(range=.7))
    quat = Obj(x=0., y=0., z=0., w=1.)
    vec = Obj(x=0., y=0., z=.01)
    cb[sdk.TOPIC_Q1_IMU_STATE](Obj(orientation=quat, orientation_covariance=[0], angular_velocity=vec))
    cb["/lastcheck/odom"](Obj(pose=Obj(pose=Obj(position=vec, orientation=quat)), twist=Obj(twist=Obj(linear=vec))))
    assert io.fresh() and io.sensors.speed == io.sensors.omega == .01
    cb[sdk.TOPIC_TOUCH_STATE](Obj(event_type=2))
    assert run.stop_reason == "DOUBLE_CLICK" and node.published[-1].forward_velocity == 0.
    assert node.requests[sdk.SRV_SET_MC_ACTION].command.action.value == 2


def test_q1_wire_guard_rejects_incompatible_commands():
    node = FakeNode()
    io = RclpyTransportAdapter(node, Q1, types=fake_type)
    for command in (10, 20, 102, 300):
        with pytest.raises(ValueError):
            io.call_service(sdk.SRV_SET_MC_ACTION, {"source": SOURCE, "command.action.value": command})
    with pytest.raises(ValueError):
        io.call_service(sdk.SRV_SET_NECK_LIGHT, {"enable": True, "brightness": 95})
    with pytest.raises(ValueError):
        io.publish_velocity(sdk.McLocomotionVelocity(SOURCE, forward_velocity=.2))
    assert not node.requests and not node.published
    io.publish_velocity(sdk.McLocomotionVelocity(SOURCE, level=-.8))
    assert node.published[0].level == 0.


def test_live_missing_feedback_never_moves():
    node = FakeNode()
    io = RclpyTransportAdapter(node, T1, types=fake_type)
    run = LastCheckPatrolRuntime(T1, io)
    assert run.run().stop_reason == "STALE_TELEMETRY"
    assert [m.forward_velocity for m in node.published] == [0.]


def test_mcp_stop_can_interrupt_blocking_patrol():
    run = LastCheckPatrolRuntime()
    server = Server(run)
    entered, release = Event(), Event()
    advance = run.io.advance

    def pause(ms):
        entered.set()
        assert release.wait(5)
        advance(ms)

    run.io.advance = pause
    with ThreadPoolExecutor(max_workers=1) as worker:
        patrol = worker.submit(server.call, START, {}, 0)
        assert entered.wait(5)
        stop = server.call(STOP, {}, 0)
        release.set()
        assert stop["action"] == 2 and patrol.result()["status"] == "STOPPED"
        assert_stopped(run.io)


def test_stdio_handshake_tools_receipt_and_errors():
    def rpc(i, method, **params):
        return json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params})

    lines = ["{", rpc(1, "initialize", protocolVersion="2025-03-26"),
             '{"jsonrpc":"2.0","method":"notifications/initialized"}', rpc(2, "tools/list"),
             rpc(3, "tools/call", name=START, arguments={"robot_model": Q1, "scenario_overrides": {STOVE: "anomaly"}}),
             rpc(4, "tools/call", name="get_patrol_receipt"),
             rpc(5, "tools/call", name="inspect_single_checkpoint", arguments={"checkpoint_id": "unknown"}),
             rpc(6, "tools/call", name=START, arguments={"scenario_overrides": {STOVE: "typo"}}),
             rpc(7, "tools/call", name="turn_gas_valve"), rpc(8, "unsupported")]
    proc = subprocess.run([sys.executable, "-m", "lastcheck.mcp_server"], input="\n".join(lines)+"\n",
                          text=True, capture_output=True, check=True, timeout=30)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in replies] == [None, *range(1, 9)]
    assert replies[0]["error"]["code"] == -32700
    assert replies[1]["result"]["protocolVersion"] == "2025-03-26"
    assert len(replies[2]["result"]["tools"]) == 4
    receipt = replies[3]["result"]["structuredContent"]
    assert receipt == json.loads(replies[4]["result"]["content"][0]["text"])
    assert receipt["summary"] == {"VERIFIED_SAFE": 2, "NEEDS_HUMAN_CHECK": 1, "ANOMALY_FLAGGED": 1}
    assert [r["error"]["code"] for r in replies[5:]] == [-32602, -32602, -32602, -32601]


def test_repeat_patrol_reuses_registered_input_source():
    run = LastCheckPatrolRuntime()
    first = run.run(checkpoint_id=STOVE)
    second = run.run(checkpoint_id=WINDOW)
    assert first.status == "COMPLETED" and second.status == "COMPLETED"
    assert len(messages(run.io, sdk.SRV_SET_MC_INPUT_SOURCE)) == 1


def test_new_runtime_on_same_robot_reuses_existing_input_source_via_modify():
    io = SimulatedTransportAdapter()
    first = LastCheckPatrolRuntime(transport=io)
    assert first.run(checkpoint_id=STOVE).status == "COMPLETED"
    second = LastCheckPatrolRuntime(transport=io)
    receipt = second.run(checkpoint_id=STOVE)
    assert receipt.status == "COMPLETED" and receipt.stop_reason is None and len(receipt.results) == 1
    assert [m["action.value"] for m in messages(io, sdk.SRV_SET_MC_INPUT_SOURCE)] == [1001, 1001, 1002]


def test_t1_morph_accepts_official_stand_landing_states():
    class OfficialLandingTransport(SimulatedTransportAdapter):
        def call_service(self, endpoint, payload):
            reply = super().call_service(endpoint, payload)
            if endpoint == sdk.SRV_GET_MC_ACTION and self.clock >= self.ready_ms:
                if self.action == int(sdk.McAction.BIPED_TO_QUADRUPED):
                    return {"action": int(sdk.McAction.QUADRUPED_STAND_DEFAULT), "status": "RUNNING", "switch_ready": True}
                if self.action == int(sdk.McAction.QUADRUPED_TO_BIPED):
                    return {"action": int(sdk.McAction.BIPED_STAND_DEFAULT), "status": "RUNNING", "switch_ready": True}
            return reply

    run = LastCheckPatrolRuntime(transport=OfficialLandingTransport())
    receipt = run.run(checkpoint_id=DESK)
    assert receipt.status == "COMPLETED" and receipt.stop_reason is None
    assert receipt.results[0]["morphology"] == "quadruped"


def test_live_camera_privacy_and_baseline_prechecks():
    class NonSimulatedTransport(RclpyTransportAdapter):
        def __init__(self, node, frame_bytes):
            super().__init__(node, T1, types=fake_type)
            self.clock = 1000
            self.capture_calls = 0
            self.frame_bytes = frame_bytes
            self.action = 300
            self.sensors.x, self.sensors.y, self.sensors.yaw = CHECKPOINTS[STOVE].waypoint
            self.last_motion_ms = 0

        def now_ms(self):
            return self.clock

        def advance(self, ms):
            self.clock += ms

        def fresh(self):
            return True

        def call_service(self, endpoint, payload):
            if endpoint == sdk.SRV_SET_MC_ACTION:
                self.action = payload["command.action.value"]
                return {"accepted": True, "confirmed": True}
            if endpoint == sdk.SRV_GET_MC_ACTION:
                return {"action": self.action, "status": "RUNNING", "switch_ready": True}
            if endpoint == sdk.SRV_CAPTURE_JPEG:
                self.capture_calls += 1
                return {"jpeg": self.frame_bytes}
            return super().call_service(endpoint, payload)

    ref = reference(STOVE)
    # 1. Default real camera disabled
    io1 = NonSimulatedTransport(FakeNode(), ref)
    r1 = LastCheckPatrolRuntime(T1, io1, baselines={STOVE: ref}).run(checkpoint_id=STOVE)
    assert r1.results[0]["verdict"] == Verdict.NEEDS_HUMAN_CHECK
    assert r1.results[0]["reason_code"] == "CAMERA_DISABLED" and io1.capture_calls == 0

    # 2. Enabled but missing valid JPEG baseline
    io2 = NonSimulatedTransport(FakeNode(), ref)
    r2 = LastCheckPatrolRuntime(T1, io2, allow_real_camera=True, scene_clear_checker=lambda _: True).run(checkpoint_id=STOVE)
    assert r2.results[0]["reason_code"] == "BASELINE_MISSING" and io2.capture_calls == 0

    # 3. Valid baseline but scene-clear precheck absent or false
    io3 = NonSimulatedTransport(FakeNode(), ref)
    r3 = LastCheckPatrolRuntime(T1, io3, baselines={STOVE: ref}, allow_real_camera=True,
                                scene_clear_checker=lambda _: False).run(checkpoint_id=STOVE)
    assert r3.results[0]["reason_code"] == "SCENE_NOT_CLEARED" and io3.capture_calls == 0

    # 4. All prechecks pass -> capture executes once and verifies safe
    io4 = NonSimulatedTransport(FakeNode(), ref)
    r4 = LastCheckPatrolRuntime(T1, io4, baselines={STOVE: ref}, allow_real_camera=True,
                                scene_clear_checker=lambda _: True).run(checkpoint_id=STOVE)
    assert io4.capture_calls == 1 and r4.results[0]["verdict"] == Verdict.VERIFIED_SAFE


def test_emergency_stop_reports_unconfirmed_when_damping_rejected():
    node = FakeNode()
    node.code = -10001
    io = RclpyTransportAdapter(node, T1, types=fake_type)
    run = LastCheckPatrolRuntime(T1, io)
    stop = run.emergency_stop("USER_STOP")
    assert node.published[-1].forward_velocity == 0.
    assert stop["requested_action"] == 2
    assert stop["damping_confirmed"] is False
    assert stop["damping_status"] == "UNCONFIRMED"
    assert stop["action"] is None

    node_ok = FakeNode()
    io_ok = RclpyTransportAdapter(node_ok, T1, types=fake_type)
    run_ok = LastCheckPatrolRuntime(T1, io_ok)
    stop_ok = run_ok.emergency_stop("USER_STOP")
    assert stop_ok["damping_confirmed"] is True
    assert stop_ok["damping_status"] == "CONFIRMED"
    assert stop_ok["action"] == 2
