from dataclasses import dataclass

from .aimdk_schema import StrEnum


class InspectionVerdict(StrEnum):
    VERIFIED_SAFE = "VERIFIED_SAFE"
    ANOMALY_FLAGGED = "ANOMALY_FLAGGED"
    NEEDS_HUMAN_CHECK = "NEEDS_HUMAN_CHECK"


FORBIDDEN_PHYSICAL_ACTUATIONS = frozenset({
    "turn_gas_valve", "toggle_stove_knob", "unplug_power_cord",
    "close_window_motor", "flip_breaker",
})


@dataclass(frozen=True)
class Checkpoint:
    name: str
    height_m: float
    clearance_m: float
    required_morphology: str
    wbc_level: float
    neck_light_pct: int
    waypoint: tuple[float, float, float]


CHECKPOINTS = {
    "kitchen_stove": Checkpoint("厨房燃气灶旋钮", 0.96, 2.20, "biped", 0.35, 70, (2.4, -1.6, 0.0)),
    "balcony_window": Checkpoint("阳台推拉窗锁扣", 1.02, 2.20, "biped", 0.45, 35, (3.2, 2.2, 1.57)),
    "desk_power_strip": Checkpoint("书桌底多口插排电源灯", 0.44, 0.58, "quadruped", -0.80, 95, (-2.2, 1.4, 3.14)),
    "bathroom_floor_drain": Checkpoint("卫生间地漏区域", 0.44, 1.40, "quadruped", -0.65, 85, (-2.4, -1.8, -1.57)),
}
