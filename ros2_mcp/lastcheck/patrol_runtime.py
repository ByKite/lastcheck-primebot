"""Closed-loop patrol over pre-surveyed, clear waypoint segments."""

import math
from dataclasses import asdict, dataclass, field
from uuid import uuid4

from . import aimdk_schema as sdk
from .aimdk_schema import McAction as Action
from .aimdk_schema import RobotModel
from .checkpoints import CHECKPOINTS
from .checkpoints import InspectionVerdict as Verdict
from .ros2_transport import (
    PRIORITY,
    SOURCE,
    SimulatedTransportAdapter,
    TransportAdapter,
)
from .scenes import SCENARIOS
from .vision_diff import compare_jpegs, generate_jpeg

DESK_EDGE = (-1.45, 1.4, 3.14)


@dataclass
class PatrolReceipt:
    robot_model: RobotModel
    requested: list[str]
    simulated: bool
    patrol_id: str = field(default_factory=lambda: uuid4().hex)
    results: list[dict] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    status: str = "RUNNING"
    stop_reason: str | None = None

    def to_dict(self):
        data = asdict(self)
        data["summary"] = {v.value: sum(r["verdict"] == v for r in data["results"]) for v in Verdict}
        data["uninspected"] = self.requested[len(data["results"]):]
        return data


class _Stopped(Exception):
    pass


class LastCheckPatrolRuntime:
    def __init__(self, robot_model=RobotModel.T1_PRO, transport: TransportAdapter | None = None,
                 *, source=SOURCE, baselines=None, speed_mps=.38, simulated_frames=None,
                 allow_real_camera: bool = False, scene_clear_checker=None):
        if source in sdk.BUILTIN_INPUT_SOURCES or source != SOURCE:
            raise ValueError("巡检必须使用独立输入源 lastcheck_patrol")
        if not math.isfinite(speed_mps):
            raise ValueError("无效速度")
        self.speed = max(.26, min(.55, speed_mps))
        self.model = RobotModel(robot_model)
        self.profile = sdk.ROBOT_CAPABILITIES[self.model]
        self.io = transport or SimulatedTransportAdapter(self.model)
        if self.model != self.io.model:
            raise ValueError("机型与传输配置不一致")
        self.simulated = isinstance(self.io, SimulatedTransportAdapter)
        self.baselines = baselines or {}
        self.simulated_frames = simulated_frames or {}
        self.allow_real_camera = bool(allow_real_camera)
        self.scene_clear_checker = scene_clear_checker
        self._input_source_registered = False
        self.damping_confirmed: bool | None = None
        self.low = False
        self.gait = None
        self.lock = self.io.command_lock
        self.stop_reason = None
        self.last_command = None
        self.receipt = None
        self.active = False
        self.io.on_tick = self.watchdog

    def _velocity(self, forward=0., turn=0., level=0.):
        with self.lock:
            if self.stop_reason and (forward or turn or level):
                raise _Stopped
            now = self.io.now_ms()
            self.last_command = now if forward or turn else None
            self.io.publish_velocity(sdk.McLocomotionVelocity(
                SOURCE, forward_velocity=forward, angular_velocity=turn, timestamp_ms=now,
                level=level if self.profile.supports_wbc_level else 0.))

    def emergency_stop(self, reason="USER_STOP"):
        with self.lock:
            if not self.stop_reason:
                self.stop_reason = reason
                self.io.halted = True
                if self.receipt and self.active:
                    self.receipt.status = "STOPPED"
                    self.receipt.stop_reason = reason
                try:
                    self._velocity()
                finally:
                    try:
                        resp = self.io.call_service(sdk.SRV_SET_MC_ACTION, {
                            "source": SOURCE, "command.action.value": int(Action.DAMPING_DEFAULT)})
                        if isinstance(resp, dict) and "confirmed" in resp:
                            self.damping_confirmed = resp["confirmed"]
                        elif isinstance(resp, dict) and resp.get("accepted") is False:
                            self.damping_confirmed = False
                        else:
                            self.damping_confirmed = getattr(self.io, "damping_confirmed", True)
                    except (OSError, RuntimeError, TimeoutError):
                        self.damping_confirmed = False
            confirmed = self.damping_confirmed
            if confirmed is None:
                confirmed = getattr(self.io, "damping_confirmed", None)
            damping_state = "CONFIRMED" if confirmed is True else (
                "UNCONFIRMED" if confirmed is False else "REQUESTED")
            return {"status": "STOPPED", "reason": self.stop_reason,
                    "action": 2 if confirmed is True else None,
                    "requested_action": 2,
                    "damping_confirmed": confirmed,
                    "damping_status": damping_state,
                    "receipt": self.receipt.to_dict() if self.receipt else None}

    def watchdog(self):
        s = self.io.sensors
        if self.stop_reason:
            return
        if not all(math.isfinite(v) for v in vars(s).values()):
            self.emergency_stop("INVALID_TELEMETRY")
        elif s.touch_event == sdk.TouchEvent.TOUCH_EVENT_DOUBLE_CLICK:
            self.emergency_stop("DOUBLE_CLICK")
        elif s.tof_distance_m < .45:
            self.emergency_stop("TOF_OBSTACLE")
        elif abs(s.imu_tilt_deg) > 12:
            self.emergency_stop("IMU_TILT")
        elif s.bms_soc_pct < 15:
            self.emergency_stop("LOW_BATTERY")
        elif self.active and not self.io.fresh():
            self.emergency_stop("STALE_TELEMETRY")
        elif self.last_command is not None and self.io.now_ms() - self.last_command > 1000:
            self.emergency_stop("VELOCITY_TIMEOUT")

    def _check(self):
        self.watchdog()
        if self.stop_reason:
            raise _Stopped

    def _service(self, endpoint, payload):
        self._check()
        response = self.io.call_service(endpoint, payload)
        self._check()
        return response

    def _action(self, action):
        self._service(sdk.SRV_SET_MC_ACTION, {"source": SOURCE, "command.action.value": int(action)})
        accepted = {action}
        if action == Action.BIPED_TO_QUADRUPED:
            accepted.add(Action.QUADRUPED_STAND_DEFAULT)
        elif action == Action.QUADRUPED_TO_BIPED:
            accepted.add(Action.BIPED_STAND_DEFAULT)
        until = self.io.now_ms() + 10000
        while self.io.now_ms() < until:
            state = self._service(sdk.SRV_GET_MC_ACTION, {})
            if state["action"] in accepted and state["status"] == "RUNNING" and state.get("switch_ready", True):
                return
            self.io.advance(40)
        self.emergency_stop("ACTION_TIMEOUT")
        raise _Stopped

    def _gait(self, low):
        if low != self.low:
            self._action(Action.BIPED_TO_QUADRUPED if low else Action.QUADRUPED_TO_BIPED)
            self.low = low
        target = Action.QUADRUPED_LOCOMOTION_DEFAULT if low else Action.BIPED_LOCOMOTION_WBC
        if self.profile.supports_quiet_walk:
            target = Action.BIPED_QUIET_WALK
        if self.gait != target:
            self._action(target)
            self.gait = target

    def _settle(self, level):
        self._velocity(level=level)
        start = self.io.now_ms()
        quiet = None
        while self.io.now_ms() - start <= 2500:
            self._check()
            s = self.io.sensors
            now = self.io.now_ms()
            if s.speed != 0. or abs(s.omega) >= .05:
                quiet = None
            elif quiet is None or self.io.last_motion_ms > quiet:
                quiet = now
            elif now - quiet >= 400:
                return True
            self.io.advance(20)
        return False

    def _navigate(self, goal, level):
        x, y, yaw = goal
        deadline = self.io.now_ms() + 60000
        while self.io.now_ms() < deadline:
            self._check()
            pose = self.io.sensors
            dx, dy = x - pose.x, y - pose.y
            arrived = math.hypot(dx, dy) <= .035
            heading = yaw if arrived else math.atan2(dy, dx)
            error = math.remainder(heading - pose.yaw, math.tau)
            if abs(error) > .035:
                turn = math.copysign(max(.26, min(.8, abs(error)*3)), error)
                self._velocity(turn=turn, level=level)
            elif not arrived:
                self._velocity(forward=self.speed, level=level)
            else:
                return self._settle(level)
            self.io.advance(20)
        self.emergency_stop("NAVIGATION_TIMEOUT")
        raise _Stopped

    def _inspect(self, key, scenario):
        point = CHECKPOINTS[key]
        low = point.required_morphology == "quadruped" and self.profile.supports_quadruped_morph
        height = self.profile.quadruped_height_m if low else self.profile.standing_height_m
        blocked = height >= point.clearance_m
        self._gait(low)
        settled = self._navigate(DESK_EDGE if blocked else point.waypoint, point.wbc_level)
        row = {"checkpoint_id": key, "verdict": Verdict.NEEDS_HUMAN_CHECK,
               "morphology": "quadruped" if low else "biped", "confidence": 0.}
        if not settled:
            row.update(reason_code="SETTLE_TIMEOUT", reason_zh="机身未持续停稳，取消拍摄")
        elif blocked:
            row.update(reason_code="UNREACHABLE_LOW_CLEARANCE", reason_zh="桌底净空不足，已在桌沿停稳")
        else:
            baseline = self.baselines.get(key, b"")
            precheck_error = None
            if not self.simulated:
                if not self.allow_real_camera:
                    precheck_error = ("CAMERA_DISABLED", "实机相机默认关闭，请确认隐私前提后再启用")
                elif not (baseline.startswith(b"\xff\xd8") and baseline.endswith(b"\xff\xd9")):
                    precheck_error = ("BASELINE_MISSING", "缺少有效安全基准图，取消实机拍摄")
                elif self.scene_clear_checker is None or not self.scene_clear_checker(key):
                    precheck_error = ("SCENE_NOT_CLEARED", "未确认取景区无人，取消实机拍摄")
            if precheck_error:
                row.update(reason_code=precheck_error[0], reason_zh=precheck_error[1])
            else:
                if self.profile.supports_neck_light:
                    self._service(sdk.SRV_SET_NECK_LIGHT, {"enable": True, "brightness": point.neck_light_pct})
                if self.simulated:
                    if key not in self.baselines:
                        baseline = generate_jpeg(key, jitter=False)
                    self.io.frame = (self.simulated_frames[key] if key in self.simulated_frames else
                                     generate_jpeg(key, scenario, seed=19, brightness=-12))
                # Light setup and reference loading can take time; check stability again.
                if self.io.now_ms() - self.io.last_motion_ms < 400 and not self._settle(point.wbc_level):
                    row.update(reason_code="SETTLE_TIMEOUT", reason_zh="拍摄前检测到机身晃动")
                else:
                    motion = self.io.last_motion_ms
                    try:
                        photo = self._service(sdk.SRV_CAPTURE_JPEG, {
                            "camera_id": self.profile.camera_ids[0], "timeout_ms": 1000})
                    except (OSError, RuntimeError):
                        row.update(reason_code="CAPTURE_FAILED", reason_zh="未取得指定相机照片，请人工复核")
                    else:
                        if motion != self.io.last_motion_ms:
                            row.update(reason_code="SETTLE_TIMEOUT", reason_zh="曝光期间机身晃动")
                        else:
                            row.update(asdict(compare_jpegs(key, baseline, photo["jpeg"])))
        with self.lock:
            self._check()
            self.receipt.results.append(row)
        if row["verdict"] == Verdict.ANOMALY_FLAGGED:
            text = f"{point.name}：{row['reason_zh']}，请人工复核。"
            self.receipt.alerts.append({"checkpoint_id": key, "message": text, "reason_code": row["reason_code"]})
            led = sdk.LedStripRequest(sdk.LedStripMode.LED_CUSTOM_BLINK, 220, 38, 38, 500).to_ros2_dict()
            led["led_strip_mode"] = led.pop("mode")
            self._service(sdk.SRV_LED_STRIP, led)
            self._service(sdk.SRV_PLAY_TTS, {"tts_req.text": text, "tts_req.domain": "lastcheck",
                                             "tts_req.is_interrupted": True})
        if row["reason_code"] == "SETTLE_TIMEOUT":
            self.emergency_stop("SETTLE_TIMEOUT")
            raise _Stopped

    def run(self, scenario_overrides=None, *, checkpoint_id=None):
        keys = list(CHECKPOINTS) if checkpoint_id is None else [checkpoint_id]
        scenarios = {} if scenario_overrides is None else scenario_overrides
        if (not isinstance(scenarios, dict) or (scenarios and not self.simulated)
                or any(k not in CHECKPOINTS for k in keys)
                or any(k not in keys or v not in SCENARIOS for k, v in scenarios.items())):
            raise ValueError("点位或模拟场景无效")
        with self.lock:
            if self.active or self.stop_reason:
                raise ValueError("巡检运行中或急停已锁定")
            self.receipt = PatrolReceipt(self.model, keys, self.simulated)
            self.gait = None
            self.active = True
        try:
            if not self._input_source_registered:
                base_payload = {"input_source.name": SOURCE,
                                "input_source.priority": PRIORITY, "input_source.timeout": 1000}
                try:
                    self._service(sdk.SRV_SET_MC_INPUT_SOURCE, {"action.value": 1001, **base_payload})
                except RuntimeError:
                    # Cross-process reuse on the same robot: fall back to INPUTACTION_MODIFY (1002).
                    self._service(sdk.SRV_SET_MC_INPUT_SOURCE, {"action.value": 1002, **base_payload})
                self._input_source_registered = True
            if self.model == RobotModel.Q1_EXPLORER:
                self._action(Action.STAND_UP)
            for key in keys:
                self._inspect(key, scenarios.get(key, "safe"))
                # Leave the low bay before rising or moving to a different room.
                if self.low and key == "desk_power_strip" and not self._navigate(DESK_EDGE, 0.):
                    self.emergency_stop("SETTLE_TIMEOUT")
                    raise _Stopped
            if self.low:
                self._gait(False)
            if self.profile.supports_neck_light:
                self._service(sdk.SRV_SET_NECK_LIGHT, {"enable": False, "brightness": 0})
            with self.lock:
                self._check()
                self._velocity()
                self.receipt.status = "COMPLETED"
        except _Stopped:
            pass
        except (TimeoutError, RuntimeError, OSError):
            self.emergency_stop("TRANSPORT_FAILURE")
        except Exception:
            self.emergency_stop("RUNTIME_FAILURE")
            raise
        finally:
            self.active = False
        return self.receipt
