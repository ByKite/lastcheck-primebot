"""离线相机：先绘制物体，再对整帧施加拍摄扰动和 JPEG 压缩。"""

from functools import lru_cache
from math import cos, radians, sin

import cv2
import numpy as np

from .checkpoints import CHECKPOINTS

SIZE = (1920, 1080)
SCENARIOS = ("safe", "anomaly", "occluded", "dark", "blur", "oblique")


@lru_cache(maxsize=4)
def _background(point):
    wood = point == "desk_power_strip"
    y, x = np.ogrid[:1080, :1920]
    rng = np.random.default_rng(list(CHECKPOINTS).index(point))
    tone = 15 * np.cos(x / 620) + 6 * np.sin(y / 133)
    if wood:
        tone += 9 * np.sin(y * .41 + 3 * np.sin(x / 175) + np.sin(y / 15))
    tone += rng.normal(0, 4, SIZE[::-1])
    base = (84, 139, 187) if wood else (161, 158, 150)
    img = (tone[:, :, None] + base).astype(np.uint8)
    for row in range(0, 1080, 245):
        for col in range(0, 1920, 720 if wood else 320):
            cv2.rectangle(img, (col, row), (col + (720 if wood else 320), row + 245), (95, 97, 90), 4)
            cv2.line(img, (col, row + 4), (col + 312, row + 4), (203, 202, 198), 2)
    # Irregular mineral inclusions and knots give the camera stable landmarks.
    for i in range(1200):
        a, b = rng.integers(SIZE).tolist()
        r = int(rng.integers(2, 9))
        shade = int(rng.integers(55, 210))
        cv2.ellipse(img, (a, b), (r * (3 if wood else 1), r), i % 23, 0, 315, (shade,) * 3, 2)
    return img


def _draw(img, point, hazard, angle, flame):
    black, steel, white = (26, 27, 24), (132, 137, 141), (226, 228, 224)

    def box(x, y, w, h, color):
        cv2.rectangle(img, (x, y), (x + w, y + h), color, -1)

    def disk(x, y, r, color):
        cv2.circle(img, (x, y), r, color, -1, cv2.LINE_AA)

    if point == "kitchen_stove":
        box(494, 218, 932, 637, black)
        box(505, 231, 910, 610, steel)
        for r, color in [(158, black), (150, white), (119, steel), (109, black), (90, (58, 60, 65))]:
            disk(960, 540, r, color)
        for deg in range(-130, 131, 10):
            a = radians(deg)
            p, q = [(960 + round(sin(a)*r), 540 - round(cos(a)*r)) for r in (124, 147)]
            cv2.line(img, p, q, black, 7 if not deg else 3)
        a = radians(angle if hazard else 0)
        cv2.line(img, (960, 540), (960 + round(99*sin(a)), 540 - round(99*cos(a))), white, 19)
        if hazard and flame:
            for x in range(815, 1111, 28):
                cv2.ellipse(img, (x, 365), (8, 18), 10, 0, 360, (224, 149, 65), -1)
    elif point == "balcony_window":
        box(519, 0, 881, 1080, (193, 165, 127))
        for x in (519, 1307):
            box(x, 0, 90, 1080, white)
            box(x, 0, 8, 1080, steel)
        box(838, 0, 244, 1080, black)
        box(842 - 58*hazard, 0, 114, 1080, white)
        box(964, 0, 114, 1080, white)
        box(980, 428, 72, 224, steel)
        for y in (452, 629):
            disk(1016, y, 8, black)
        cv2.line(img, (1016, 540), (1016, 397) if hazard else (864, 540), black, 38)
        disk(1016, 540, 24, steel)
    elif point == "desk_power_strip":
        box(385, 401, 1150, 290, black)
        box(390, 389, 1140, 288, white)
        for x in (530, 737, 1183, 1390):
            disk(x, 540, 85, steel)
            disk(x, 540, 80, white)
            for dx, dy in [(-28, 16), (28, 16), (0, -32)]:
                box(x + dx - 6, 540 + dy - 16, 12, 32, black)
        box(897, 444, 126, 192, black)
        box(906, 454, 108, 170, steel)
        disk(960, 540, 31, black)
        disk(960, 540, 24, (19, 26, 251) if hazard else (42, 43, 63))
        disk(953, 531, 6, white)
    else:
        box(797, 377, 326, 326, black)
        box(806, 386, 308, 308, steel)
        for y in range(414, 682, 28):
            for x in (832, 978):
                box(x, y, 110, 12, black)
        if hazard:
            film = img.copy()
            cv2.ellipse(film, (1010, 555), (188, 111), -19, 0, 360, (198, 172, 133), -1)
            cv2.addWeighted(film, .49, img, .51, 0, dst=img)
            for r in (95, 124, 171):
                cv2.ellipse(img, (1010, 555), (r, r//2), -19, 7, 112, (255,)*3, 8)
            for x in (868, 1131, 1160):
                disk(x, 512, 11, (255,)*3)


def generate_jpeg(checkpoint_id: str, scenario="safe", *, seed=0, jitter=True,
                  brightness=0, angle=47, flame=False) -> bytes:
    if scenario not in SCENARIOS or checkpoint_id not in CHECKPOINTS:
        raise ValueError("未知点位或拍摄场景")
    rng = np.random.default_rng(seed)
    img = _background(checkpoint_id).copy()
    _draw(img, checkpoint_id, scenario == "anomaly", angle, flame)
    if scenario == "occluded":
        cv2.rectangle(img, (597, 232), (1422, 901), (49, 65, 85), -1)
    if jitter:
        # 10 px/cm at the reference plane; perturb depth, roll and perspective.
        roll = rng.choice([-1, 1]) * rng.uniform(3, 5)
        mat = cv2.getRotationMatrix2D((960, 540), roll, rng.uniform(.96, 1.04))
        mat[:, 2] += rng.choice([-1, 1], 2) * rng.uniform(40, 60, 2)
        mat = np.vstack([mat, [*rng.uniform(-7e-6, 7e-6, 2), 1]])
        img = cv2.warpPerspective(img, mat, SIZE, borderMode=cv2.BORDER_REFLECT)
        noise = rng.normal(0, 2, SIZE[::-1]).astype(np.int16)
        img = np.clip(img.astype(np.int16) + noise[:, :, None] + brightness, 0, 255).astype(np.uint8)
    elif brightness:
        img = cv2.add(img, (brightness,)*3)
    if scenario == "dark":
        img = cv2.convertScaleAbs(img, alpha=.055)
    elif scenario == "blur":
        img = cv2.GaussianBlur(img, (47, 47), 11)
    elif scenario == "oblique":
        img = cv2.warpAffine(img, np.float32([[1, 0, 0], [0, .43, 302]]), SIZE)
    ok, encoded = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 91])
    if not ok:
        raise ValueError("JPEG 编码失败")
    return encoded.tobytes()
