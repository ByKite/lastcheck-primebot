"""Exact ROS2 message/service schemas mirroring QyroTech/qyro-t1-sdk & qyro-q1-sdk.

All topic/service names, enum integers, camera IDs, and reserved-field notes are
verified against official `aimdk_msgs` definitions and `docs/zh/接口说明.md`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any

try:
    from enum import StrEnum
except ImportError:  # Python 3.10 compatibility

    class StrEnum(str, Enum):  # type: ignore[no-redef]
        pass


class RobotModel(StrEnum):
    T1_PRO = "T1_PRO"
    Q1_EXPLORER = "Q1_EXPLORER"


# Official ROS2 Topics & Services
TOPIC_LOCOMOTION_VELOCITY = "/aima/mc/locomotion/velocity"
TOPIC_CUSTOM_UPPER_JOINT = "/aima/mc/custom/joint/command"
TOPIC_ASR_RESULT = "/aima/agent/asr_result"
TOPIC_TOUCH_STATE = "/aima/hal/touch/state"
TOPIC_BMS_STATE = "/aima/hal/bms/state"
TOPIC_T1_IMU_STATE = "/aima/hal/imu/torso/state"
TOPIC_Q1_IMU_STATE = "/aima/hal/imu/state"
TOPIC_T1_NECK_LIGHT_STATE = "/aima/hal/neck_light/state"

SRV_SET_MC_INPUT_SOURCE = "/aimdk_5Fmsgs/srv/SetMcInputSource"
SRV_GET_CURRENT_INPUT_SOURCE = "/aimdk_5Fmsgs/srv/GetCurrentInputSource"
SRV_SET_MC_ACTION = "/aimdk_5Fmsgs/srv/SetMcAction"
SRV_GET_MC_ACTION = "/aimdk_5Fmsgs/srv/GetMcAction"
SRV_CAPTURE_JPEG = "/aima/hal/camera/CaptureJpegImage"
SRV_PLAY_TTS = "/aimdk_5Fmsgs/srv/PlayTts"
SRV_PLAY_EMOTION = "/aimdk_5Fmsgs/srv/PlayEmotion"
SRV_LED_STRIP = "/aimdk_5Fmsgs/srv/LedStripCommand"
SRV_SET_NECK_LIGHT = "/aimdk_5Fmsgs/srv/SetNeckLight"  # T1 only
SRV_SET_SERVO = "/aimdk_5Fmsgs/srv/SetServo"  # T1 only
SRV_SET_EXT_12V_POWER = "/aimdk_5Fmsgs/srv/SetExt12vPower"

# Reserved built-in input sources that custom SDK sources MUST NOT reuse
BUILTIN_INPUT_SOURCES = frozenset(
    {"rc", "pnc", "interaction", "vr", "app_proxy", "coreon_fusion"}
)


class McAction(IntEnum):
    """Exact values from aimdk_msgs/mc/action/McAction.msg."""

    # Emergency / Safe
    PASSIVE_DEFAULT = 1
    DAMPING_DEFAULT = 2
    QUAD_LIE_DOWN = 3

    # Morphology switching (T1)
    QUADRUPED_TO_BIPED = 10
    BIPED_TO_QUADRUPED = 20

    # Quadruped actions (T1)
    QUADRUPED_STAND_DEFAULT = 101
    QUADRUPED_LOCOMOTION_DEFAULT = 102
    QUADRUPED_LOCOMOTION_TERRAIN = 103
    QUADRUPED_LOCOMOTION_BIONIC = 104

    # Biped actions (T1)
    BIPED_STAND_DEFAULT = 201
    BIPED_LOCOMOTION_DEFAULT = 202
    BIPED_LOCOMOTION_ROTATE_LOCAL = 204
    BIPED_LOCOMOTION_WBC = 300
    BIPED_RECORD_UPPER = 302
    BIPED_GIMBAL = 303
    BIPED_CUSTOM_UPPER = 1014

    # Q1 actions
    STORE_DEFAULT = 1001
    BIPED_WALK_RUN = 1002
    BIPED_WHOLE_BODY_CTRL = 1005
    STAND_UP = 1007
    BIPED_QUIET_WALK = 1011  # Indoor quiet gait on Q1


class McActionStatus(StrEnum):
    IDLE = "IDLE"
    TRANSITIONING = "TRANSITIONING"
    RUNNING = "RUNNING"
    FAULT = "FAULT"


class McInputAction(StrEnum):
    ADD = "ADD"
    MODIFY = "MODIFY"
    DELETE = "DELETE"
    DISABLE = "DISABLE"
    ENABLE = "ENABLE"


class LedStripMode(IntEnum):
    """Exact values from aimdk_msgs/hal/srv/LedStripCommand.srv."""

    LED_WHITE_ON = 17
    LED_WHITE_BREATH = 20
    LED_CUSTOM_BREATH = 254
    LED_CUSTOM_BLINK = 255


class TouchEvent(IntEnum):
    """Exact values from aimdk_msgs/hal/msg/TouchState.msg."""

    TOUCH_EVENT_NONE = 0
    TOUCH_EVENT_SINGLE_CLICK = 1
    TOUCH_EVENT_DOUBLE_CLICK = 2
    TOUCH_EVENT_TRIPLE_CLICK = 3
    TOUCH_EVENT_SLIDE_LEFT = 8
    TOUCH_EVENT_SLIDE_RIGHT = 9


@dataclass(frozen=True)
class RobotCapabilityProfile:
    model: RobotModel
    standing_height_m: float
    quadruped_height_m: float | None
    weight_kg: float
    max_payload_kg: float
    camera_ids: tuple[str, ...]
    imu_topic: str
    supports_quadruped_morph: bool
    supports_wbc_level: bool  # T1 WBC supports level (-1.0..1.0); Q1 level is reserved
    supports_pitch_velocity: bool  # Reserved/inactive on both T1 & Q1
    supports_neck_light: bool
    supports_servo: bool
    supports_quiet_walk: bool
    min_linear_speed_mps: float = 0.21  # Strictly above official 0.2 m/s deadband
    max_safe_cinema_speed_mps: float = 0.65
    min_angular_speed_rps: float = 0.21  # Strictly above official 0.2 rad/s deadband
    max_safe_angular_speed_rps: float = 0.85


ROBOT_CAPABILITIES: dict[RobotModel, RobotCapabilityProfile] = {
    RobotModel.T1_PRO: RobotCapabilityProfile(
        model=RobotModel.T1_PRO,
        standing_height_m=1.00,
        quadruped_height_m=0.46,
        weight_kg=16.3,
        max_payload_kg=3.0,
        camera_ids=("head_stereo_left", "head_stereo_right"),
        imu_topic=TOPIC_T1_IMU_STATE,
        supports_quadruped_morph=True,
        supports_wbc_level=True,
        supports_pitch_velocity=False,
        supports_neck_light=True,
        supports_servo=True,
        supports_quiet_walk=False,
    ),
    RobotModel.Q1_EXPLORER: RobotCapabilityProfile(
        model=RobotModel.Q1_EXPLORER,
        standing_height_m=0.88,
        quadruped_height_m=None,
        weight_kg=15.0,
        max_payload_kg=1.5,
        camera_ids=("head_monocular_centra",),  # Exact official SDK spelling
        imu_topic=TOPIC_Q1_IMU_STATE,
        supports_quadruped_morph=False,
        supports_wbc_level=False,
        supports_pitch_velocity=False,
        supports_neck_light=False,
        supports_servo=False,
        supports_quiet_walk=True,
    ),
}


@dataclass
class McLocomotionVelocity:
    """Exact fields of aimdk_msgs/msg/McLocomotionVelocity."""

    source: str
    forward_velocity: float = 0.0
    lateral_velocity: float = 0.0
    angular_velocity: float = 0.0
    pitch_velocity: float = 0.0  # Reserved in official SDK; always held at 0.0
    level: float = 0.0  # -1.0..1.0 height modulation (effective on T1 WBC only)
    timestamp_ms: int = 0

    def to_ros2_dict(self) -> dict[str, Any]:
        return {
            "header": {"stamp_ms": self.timestamp_ms},
            "source": self.source,
            "forward_velocity": round(self.forward_velocity, 4),
            "lateral_velocity": round(self.lateral_velocity, 4),
            "angular_velocity": round(self.angular_velocity, 4),
            "pitch_velocity": 0.0,
            "level": round(self.level, 3),
        }


@dataclass
class LedStripRequest:
    mode: LedStripMode
    r: int = 0
    g: int = 0
    b: int = 0
    period: int = 0  # ms; 0 = solid on

    def to_ros2_dict(self) -> dict[str, Any]:
        return {
            "mode": int(self.mode),
            "r": self.r,
            "g": self.g,
            "b": self.b,
            "period": self.period,
        }


@dataclass
class TelemetryEvent:
    timestamp_ms: int
    kind: str  # "service" | "topic" | "safety" | "mcp"
    endpoint: str
    payload: dict[str, Any] = field(default_factory=dict)
