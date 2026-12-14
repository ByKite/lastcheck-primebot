"""Compare a centered subject with its approved, model-specific 1080p reference."""

from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from .checkpoints import InspectionVerdict as Verdict
from .scenes import SIZE, generate_jpeg

__all__ = ["DiffResult", "compare_jpegs", "generate_jpeg"]

ROI = (710, 340, 500, 400)
RISKS = {
    "kitchen_stove": ("KNOB_MOVED", "旋钮指向或火焰区域有变化"),
    "balcony_window": ("WINDOW_OPEN", "窗缝或锁扣位置有变化"),
    "desk_power_strip": ("POWER_LED_ON", "检测到新增红色发光区域"),
    "bathroom_floor_drain": ("WATER_GLARE", "地漏周围出现疑似积水反光"),
}


@dataclass(frozen=True)
class DiffResult:
    verdict: Verdict
    confidence: float
    alignment_inliers: int
    roi_delta_score: float
    bbox_xywh: tuple[int, int, int, int] | None
    reason_code: str
    reason_zh: str
    mean_luma: float
    baseline_jpeg_bytes: int
    current_jpeg_bytes: int
    processing_ms: float


def _align(reference, frame):
    orb = cv2.ORB_create(nfeatures=2300, fastThreshold=12)
    mask = np.full((540, 960), 255, np.uint8)
    # Exclude the moving subject from the camera pose estimate.
    mask[130:410, 300:660] = 0
    (a, da), (b, db) = [
        orb.detectAndCompute(cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA), mask)
        for im in (reference, frame)
    ]
    if da is None or db is None or len(da) < 2:
        return None, 0
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(db, da, k=2)
    good = [m for m, n in pairs if m.distance < .77 * n.distance]
    if len(good) < 16:
        return None, 0
    src = np.float32([b[m.queryIdx].pt for m in good])*2
    dst = np.float32([a[m.trainIdx].pt for m in good])*2
    matrix, keep = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if matrix is None:
        return None, 0
    count = int(keep.sum())
    hull = cv2.convexHull(dst[keep.ravel() == 1])
    corners = np.float32([[[0, 0], [1920, 0], [1920, 1080], [0, 1080]]])
    displacement = cv2.perspectiveTransform(corners, matrix) - corners
    if (count < max(16, .4 * len(good)) or cv2.contourArea(hull) < 300_000
            or not np.isfinite(displacement).all() or np.abs(displacement).max() > 250):
        return None, count
    # Refine the half-scale keypoints before inspecting narrow edges.
    src = src[keep.ravel() == 1]
    guess = cv2.perspectiveTransform(src[:, None], matrix)[:, 0].copy()
    dst, valid, _ = cv2.calcOpticalFlowPyrLK(frame, reference, src, guess, maxLevel=1,
                                            flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    valid = valid.ravel().astype(bool)
    if valid.sum() < 16:
        return None, count
    matrix, keep = cv2.findHomography(src[valid], dst[valid], cv2.RANSAC, 1.5)
    count = int(keep.sum()) if matrix is not None else 0
    if count < max(16, len(src) * .5):
        return None, count
    return matrix, count


def _edges(gray):
    smoothed = cv2.GaussianBlur(gray, (5, 5), 1.2)
    dx = cv2.Sobel(smoothed, cv2.CV_32F, 1, 0)
    dy = cv2.Sobel(smoothed, cv2.CV_32F, 0, 1)
    strength, phase = cv2.cartToPolar(dx, dy)
    return strength > 105, phase


def _light_mask(img, red):
    h, s, v = cv2.split(cv2.cvtColor(img, cv2.COLOR_BGR2HSV))
    if red:
        return ((h < 12) | (h > 169)) & (s > 110) & (v > 140)
    return (s < 42) & (v > 218)


def compare_jpegs(checkpoint_id: str, baseline: bytes, current: bytes) -> DiffResult:
    started = perf_counter()
    risk = RISKS[checkpoint_id]
    inliers = 0
    luma = delta = 0.0
    x, y, w, h = ROI

    def result(code, reason, verdict=Verdict.NEEDS_HUMAN_CHECK, confidence=0., bbox=None):
        return DiffResult(verdict, round(float(confidence), 4), inliers, round(float(delta), 6),
                          bbox, code, reason, round(luma, 2), len(baseline), len(current),
                          round((perf_counter() - started)*1000, 3))

    frames = []
    for data in (baseline, current):
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            return result("INVALID_JPEG", "基准或当前照片缺失、截断")
        try:
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            img = None
        if img is None or img.shape[:2] != SIZE[::-1]:
            return result("INVALID_JPEG", "需要可解码的 1920×1080 JPEG")
        frames.append(img)
    ref, cur = [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in frames]
    luma = cv2.mean(cur)[0]
    if min(luma, cv2.mean(ref)[0]) < 32 or max(luma, cv2.mean(ref)[0]) > 233:
        return result("POOR_LIGHT", "曝光不足或过曝，无法确认")
    matrix, inliers = _align(ref, cur)
    if matrix is None:
        return result("ALIGNMENT_FAILED", "视角偏差过大或可用纹理不足")
    offset = np.float64([[1, 0, 64-x], [0, 1, 64-y], [0, 0, 1]])
    aligned = cv2.warpPerspective(frames[1], offset @ matrix, (w+128, h+128))
    gray = cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)
    # Estimate ambient drift on the border, never on the subject itself.
    residual = gray.astype(np.int16) - ref[y-64:y+h+64, x-64:x+w+64]
    border = np.concatenate((residual[:48], residual[-48:]))
    drift = float(np.median(border))
    a, b = ref[y:y+h, x:x+w], gray[64:-64, 64:-64]
    ea, pa = _edges(a)
    eb, pb = _edges(b)
    if (abs(drift) > 40 or min(a.std(), b.std()) < 13 or min(ea.sum(), eb.sum()) < 650
            or eb.sum() < .32 * ea.sum()):
        return result("LOW_VISIBILITY", "目标被遮挡、失焦或细节不足")
    diff = cv2.GaussianBlur(residual[64:-64, 64:-64].astype(np.float32) - drift, (7, 7), 1.5)
    changed = np.abs(diff) > 46
    # Compare gradient orientation, allowing a two-pixel registration error.
    lost = ea & ((cv2.dilate(eb.astype(np.uint8), np.ones((5, 5), np.uint8)) == 0)
                 | (eb & (np.cos(pa - pb) < .5)))
    delta = changed.mean()
    lost_ratio = lost.sum() / ea.sum()
    if delta > .35 or lost_ratio > .76:
        return result("OCCLUSION", "目标结构大面积缺失，需现场核查")

    evidence = changed
    if checkpoint_id in ("desk_power_strip", "bathroom_floor_drain"):
        red = checkpoint_id == "desk_power_strip"
        new = _light_mask(aligned[64:-64, 64:-64], red)
        old = _light_mask(frames[0][y:y+h, x:x+w], red)
        # A powered red diode can have nearly the same luma as its unlit lens.
        evidence = new & ~old if red else new & ~old & changed
        delta = (changed | evidence).mean()
        if red and old.sum() >= 180:
            return result("INVALID_BASELINE", "安全基准已出现红灯，请重新采集")
        strength = evidence.sum() / (180 if red else 450)
    else:
        strength = min(changed.sum() / 1150, lost.sum() / 350)
    support = inliers / (inliers + 10)
    if strength >= 1:
        bx, by, bw, bh = cv2.boundingRect(evidence.astype(np.uint8))
        return result(*risk, Verdict.ANOMALY_FLAGGED, support * strength / (strength + .25),
                      (x+bx, y+by, bw, bh))
    uncertainty = max(delta/.003, lost_ratio/.075, strength/.25)
    if uncertainty >= 1:
        return result("AMBIGUOUS_CHANGE", "局部结构变化，无法确认安全")
    return result("BASELINE_MATCH", "可见区域与安全基准一致", Verdict.VERIFIED_SAFE,
                  support * (1 - uncertainty))
