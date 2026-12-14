"""ROS service calls run outside the executor; sensor callbacks never wait for RPCs."""

import math
import time
from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass
from threading import Event, RLock

from . import aimdk_schema as sdk

SOURCE = "lastcheck_patrol"
PRIORITY = 35

# Request fields follow the SDK IDL. Odometry and range are installation inputs.
AIMDK_FIELD_MAPPINGS = {
    sdk.TOPIC_LOCOMOTION_VELOCITY: ("aimdk_msgs/msg/McLocomotionVelocity", (
        "source", "forward_velocity", "lateral_velocity", "angular_velocity", "pitch_velocity", "level")),
    sdk.SRV_SET_MC_INPUT_SOURCE: ("aimdk_msgs/srv/SetMcInputSource", (
        "action.value", "input_source.name", "input_source.priority", "input_source.timeout")),
    sdk.SRV_SET_MC_ACTION: ("aimdk_msgs/srv/SetMcAction", ("source", "command.action.value")),
    sdk.SRV_GET_MC_ACTION: ("aimdk_msgs/srv/GetMcAction", ()),
    sdk.SRV_CAPTURE_JPEG: ("aimdk_msgs/srv/CaptureJpegImage", ("camera_id", "timeout_ms")),
    sdk.SRV_LED_STRIP: ("aimdk_msgs/srv/LedStripCommand", ("led_strip_mode", "r", "g", "b", "period")),
    sdk.SRV_SET_NECK_LIGHT: ("aimdk_msgs/srv/SetNeckLight", ("enable", "brightness")),
    sdk.SRV_PLAY_TTS: ("aimdk_msgs/srv/PlayTts", ("tts_req.text", "tts_req.domain", "tts_req.is_interrupted")),
    sdk.TOPIC_BMS_STATE: ("aimdk_msgs/msg/Bms", ("remaining_capacity_percentage",)),
    sdk.TOPIC_TOUCH_STATE: ("aimdk_msgs/msg/TouchState", ("event_type",)),
    sdk.TOPIC_T1_IMU_STATE: ("sensor_msgs/msg/Imu", ("orientation", "angular_velocity")),
    sdk.TOPIC_Q1_IMU_STATE: ("sensor_msgs/msg/Imu", ("orientation", "angular_velocity")),
    sdk.TOPIC_T1_NECK_LIGHT_STATE: ("aimdk_msgs/msg/NeckLightState", ("enable", "brightness")),
}


@dataclass
class Sensors:
    x: float = 0.
    y: float = 0.
    yaw: float = 0.
    speed: float = 0.
    omega: float = 0.
    tof_distance_m: float = 2.
    imu_tilt_deg: float = 0.
    bms_soc_pct: float = 100.
    touch_event: int = 0


class TransportAdapter(ABC):
    def __init__(self, model):
        self.model = sdk.RobotModel(model)
        self.sensors = Sensors()
        self.command_lock = RLock()
        self.halted = False
        self.on_tick = lambda: None
        self.last_motion_ms = 0

    def now_ms(self):
        return time.monotonic_ns() // 1_000_000

    def advance(self, ms):
        time.sleep(ms / 1000)

    def update(self, **fields):
        for key, value in fields.items():
            setattr(self.sensors, key, value)
        if self.sensors.speed != 0 or abs(self.sensors.omega) >= .05:
            self.last_motion_ms = self.now_ms()
        self.on_tick()

    @abstractmethod
    def fresh(self): ...

    @abstractmethod
    def publish_velocity(self, message): ...

    @abstractmethod
    def call_service(self, endpoint, payload): ...


class SimulatedTransportAdapter(TransportAdapter):
    def __init__(self, model=sdk.RobotModel.T1_PRO):
        super().__init__(model)
        self.events: list[sdk.TelemetryEvent] = []
        self.clock = 0
        self.action = None
        self.ready_ms = 0
        self.command = sdk.McLocomotionVelocity("")
        self.frame = b""

        self.input_source_registered = False
        self.damping_confirmed = None

    def fresh(self):
        return True

    def now_ms(self):
        return self.clock

    def advance(self, ms):
        while ms > 0:
            step = min(ms, 20)
            ms -= step
            self.clock += step
            s = self.sensors
            d = self.command.forward_velocity * step / 1000
            s.x += math.cos(s.yaw) * d
            s.y += math.sin(s.yaw) * d
            s.yaw += self.command.angular_velocity * step / 1000
            self.on_tick()

    def publish_velocity(self, message):
        self.command = message
        self.sensors.speed = abs(message.forward_velocity)
        self.sensors.omega = message.angular_velocity
        self.events.append(sdk.TelemetryEvent(self.clock, "topic", sdk.TOPIC_LOCOMOTION_VELOCITY,
                                              message.to_ros2_dict()))

    def call_service(self, endpoint, payload):
        self.events.append(sdk.TelemetryEvent(self.clock, "service", endpoint, deepcopy(payload)))
        if endpoint == sdk.SRV_SET_MC_INPUT_SOURCE:
            act = payload.get("action.value")
            if act == 1001:
                if self.input_source_registered:
                    raise RuntimeError("输入源已注册，禁止重复 ADD")
                self.input_source_registered = True
            elif act == 1002:
                if not self.input_source_registered:
                    raise RuntimeError("输入源尚未注册，无法 MODIFY")
            elif act == 1003:
                self.input_source_registered = False
            return {"accepted": True}
        if endpoint == sdk.SRV_SET_MC_ACTION:
            self.action = payload["command.action.value"]
            self.ready_ms = self.clock + 80
            return {"accepted": True, "confirmed": True}
        if endpoint == sdk.SRV_GET_MC_ACTION:
            return {"action": self.action, "status": "RUNNING" if self.clock >= self.ready_ms else "TRANSITIONING",
                    "switch_ready": self.clock >= self.ready_ms}
        if endpoint == sdk.SRV_CAPTURE_JPEG:
            return {"jpeg": self.frame}
        return {}


class RclpyTransportAdapter(TransportAdapter):
    def __init__(self, node, model, *, types=None, odom_topic="/lastcheck/odom", tof_topic="/lastcheck/tof"):
        super().__init__(model)
        profile = sdk.ROBOT_CAPABILITIES[self.model]
        if types is None:
            from rclpy.qos import qos_profile_sensor_data
            from rosidl_runtime_py.utilities import get_message, get_service

            def types(name):
                return get_service(name) if "/srv/" in name else get_message(name)
            qos = qos_profile_sensor_data
        else:
            qos = 5
        self.node = node
        self.stamps = {}
        self.clients = {}
        for endpoint, (name, _) in AIMDK_FIELD_MAPPINGS.items():
            if endpoint == sdk.SRV_SET_NECK_LIGHT and not profile.supports_neck_light:
                continue
            if "/srv/" in name:
                cls = types(name)
                self.clients[endpoint] = (cls, node.create_client(cls, endpoint))
        topic = sdk.TOPIC_LOCOMOTION_VELOCITY
        self.velocity_type = types(AIMDK_FIELD_MAPPINGS[topic][0])
        self.publisher = node.create_publisher(self.velocity_type, topic, 1)
        for key, handler in (
            (profile.imu_topic, self._imu),
            (sdk.TOPIC_TOUCH_STATE, lambda m: self.update(touch_event=m.event_type)),
            (sdk.TOPIC_BMS_STATE, lambda m: self._sample("bms", bms_soc_pct=m.remaining_capacity_percentage)),
        ):
            node.create_subscription(types(AIMDK_FIELD_MAPPINGS[key][0]), key, handler, qos)
        node.create_subscription(types("nav_msgs/msg/Odometry"), odom_topic, self._odom, qos)
        node.create_subscription(types("sensor_msgs/msg/Range"), tof_topic,
                                 lambda m: self._sample("tof", tof_distance_m=m.range), qos)
        node.create_timer(.02, lambda: self.on_tick())

    def _sample(self, key, **fields):
        self.stamps[key] = self.now_ms()
        self.update(**fields)

    def fresh(self):
        now = self.now_ms()
        return all(k in self.stamps and now - self.stamps[k] <= limit for k, limit in
                   (("odom", 150), ("imu", 150), ("tof", 300), ("bms", 5000)))

    def _imu(self, m):
        q, w = m.orientation, m.angular_velocity
        norm = math.hypot(q.x, q.y, q.z, q.w)
        tilt = 180.
        if .95 <= norm <= 1.05 and m.orientation_covariance[0] != -1:
            tilt = math.degrees(2 * math.asin(min(1., math.hypot(q.x, q.y)/norm)))
        self._sample("imu", imu_tilt_deg=tilt, omega=math.hypot(w.x, w.y, w.z))

    def _odom(self, m):
        p, q, v = m.pose.pose.position, m.pose.pose.orientation, m.twist.twist.linear
        yaw = math.atan2(2*(q.w*q.z + q.x*q.y), 1 - 2*(q.y*q.y + q.z*q.z))
        if not .95 <= math.hypot(q.x, q.y, q.z, q.w) <= 1.05:
            yaw = math.nan
        self._sample("odom", x=p.x, y=p.y, yaw=yaw, speed=math.hypot(v.x, v.y, v.z))

    def publish_velocity(self, message):
        if message.source != SOURCE:
            raise ValueError("输入源不匹配")
        msg = self.velocity_type()
        msg.header.stamp = self.node.get_clock().now().to_msg()
        values = message.to_ros2_dict()
        if self.model == sdk.RobotModel.Q1_EXPLORER:
            values["level"] = 0.
        forward = values["forward_velocity"]
        if forward and not .26 <= forward <= .55:
            raise ValueError("巡航速度越界")
        for key in AIMDK_FIELD_MAPPINGS[sdk.TOPIC_LOCOMOTION_VELOCITY][1]:
            setattr(msg, key, values[key])
        with self.command_lock:
            if self.halted and any((forward, msg.lateral_velocity, msg.angular_velocity, msg.level)):
                raise RuntimeError("急停已锁定")
            self.publisher.publish(msg)

    def call_service(self, endpoint, payload):
        if endpoint not in self.clients:
            raise ValueError("该机型不支持此服务")
        cls, client = self.clients[endpoint]
        request = cls.Request()
        if set(payload) != set(AIMDK_FIELD_MAPPINGS[endpoint][1]):
            raise ValueError("服务字段与接口定义不一致")
        if endpoint == sdk.SRV_SET_MC_INPUT_SOURCE and (
                payload["input_source.name"] != SOURCE or payload["input_source.priority"] != PRIORITY):
            raise ValueError("输入源或优先级不匹配")
        if endpoint == sdk.SRV_SET_MC_ACTION:
            allowed = (2, 1007, 1011) if self.model == sdk.RobotModel.Q1_EXPLORER else (2, 10, 20, 102, 300)
            if payload["source"] != SOURCE or payload["command.action.value"] not in allowed:
                raise ValueError("不允许的巡检动作")
        for path, value in payload.items():
            obj = request
            *parents, field = path.split(".")
            for key in parents:
                obj = getattr(obj, key)
            setattr(obj, field, value)
        damping = endpoint == sdk.SRV_SET_MC_ACTION and payload["command.action.value"] == 2
        with self.command_lock:
            if self.halted and not damping:
                raise RuntimeError("急停已锁定")
            future = client.call_async(request)
        # Damping may be requested from within a subscription callback; observe response asynchronously.
        if damping:
            self.damping_confirmed = None

            def _record_damping(done_future):
                try:
                    reply = done_future.result()
                    body = reply.response if hasattr(reply, "response") else reply.header
                    code_ok = body.header.code == 0
                    if hasattr(body, "state"):
                        state_ok = body.state.value in (body.state.SUCCESS, body.state.RUNNING)
                    else:
                        state_ok = body.status.value == body.status.SUCCESS
                    self.damping_confirmed = bool(code_ok and state_ok)
                except Exception:
                    self.damping_confirmed = False

            future.add_done_callback(_record_damping)
            return {"accepted": True, "confirmed": self.damping_confirmed}
        done = Event()
        future.add_done_callback(lambda _: done.set())
        if not done.wait(2):
            future.cancel()
            raise TimeoutError(endpoint)
        reply = future.result()
        if endpoint == sdk.SRV_GET_MC_ACTION:
            if reply.header.code != 0:
                raise RuntimeError(endpoint)
            info = reply.info
            ready = info.status.value == info.status.RUNNING
            switch_ready = bool(getattr(info, "switch_ready", ready))
            return {"action": info.current_action.value,
                    "status": "RUNNING" if ready else "TRANSITIONING",
                    "switch_ready": switch_ready}
        body = reply.response if hasattr(reply, "response") else reply.header
        if body.header.code != 0:
            raise RuntimeError(endpoint)
        if hasattr(body, "state"):
            state = body.state
            if state.value not in (state.SUCCESS, state.RUNNING):
                raise RuntimeError(endpoint)
        elif body.status.value != body.status.SUCCESS:
            raise RuntimeError(endpoint)
        if endpoint == sdk.SRV_CAPTURE_JPEG:
            if reply.jpeg.camera_id != payload["camera_id"]:
                raise RuntimeError("相机来源不符")
            return {"jpeg": bytes(reply.jpeg.image.data)}
        return {}
