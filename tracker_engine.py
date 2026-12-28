import time
import math
import ctypes
import threading
from collections import deque
import numpy as np
import cv2
import mss

# تفعيل دقة البكسل الحقيقية لجميع الجودات (1080p / 2K / 4K) ومنع أي انزياح
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00000080)
    ctypes.windll.winmm.timeBeginPeriod(1)
except Exception:
    pass

try:
    import dxcam
    HAS_DXCAM = True
except Exception:
    HAS_DXCAM = False

user32 = ctypes.windll.user32

# عزل اللون البنفسجي/الماجنتا المشبع فقط (يُدمج مع قناة LAB A)
LOWER_TARGET = np.array([135, 85, 85], dtype=np.uint8)
UPPER_TARGET = np.array([165, 255, 255], dtype=np.uint8)
IDEAL_DIAMOND_CNT = np.array([[[5, 0]], [[10, 5]], [[5, 10]], [[0, 5]]], dtype=np.int32)

BODY_DROP_PIXELS = {
    "على العلامة مباشرة": 0,
    "الرأس": 10,
    "الرقبة": 16,
    "الصدر": 24,
    "البطن": 34,
    "الأرجل": 48,
}

SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
CX, CY = SW // 2, SH // 2
RES_SCALE = SH / 1440.0  # موازنة تلقائية لجميع دقات الشاشة (1080p / 2K / 4K)

h_history = deque(maxlen=5)

def calc_drop_from_diamond(base_drop, raw_h):
    if base_drop <= 0:
        return 0.0
    raw_h = float(raw_h) / max(0.5, RES_SCALE)
    if h_history and abs(raw_h - h_history[-1]) > 4.5:
        h_history.clear()
    h_history.append(raw_h)
    smooth_h = max(2.5, min(22.0, sum(h_history) / len(h_history)))
    ratio = base_drop / 14.0
    drop = smooth_h * ratio
    if smooth_h <= 10.5:
        drop = min(drop, smooth_h * 4.4)
    return drop * RES_SCALE

def move_mouse_direct(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix == 0 and iy == 0:
        return
    user32.mouse_event(0x0001, ix, iy, 0, 0)

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_mouse_position():
    pt = POINT()
    if user32.GetCursorPos(ctypes.byref(pt)):
        return (pt.x, pt.y)
    return None

def is_blocked_screen_zone(abs_x, abs_y):
    if abs_x <= SW * 0.22 and abs_y <= SH * 0.26:
        return True
    if abs_x >= SW * 0.78 and abs_y <= SH * 0.20:
        return True
    if abs_y >= SH * 0.86:
        return True
    return False
def is_flag_or_noise(hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
    abs_cx = left_offset + x + (w * 0.5)
    abs_bottom = top_offset + y + h

    if abs(abs_cx - CX) <= 28 * RES_SCALE and -14 <= (CY - abs_bottom) <= 70 * RES_SCALE:
        ry1, ry2 = min(fov_h, y + h), min(fov_h, y + h + max(18, int(h * 1.5)))
        rx1, rx2 = max(0, x - 4), min(fov_w, x + w + 4)
        if (ry2 - ry1) >= 4 and (rx2 - rx1) >= 4:
            below_hsv = hsv[ry1:ry2, rx1:rx2]
            red_dot = ((below_hsv[:, :, 0] <= 14) | (below_hsv[:, :, 0] >= 166)) & (below_hsv[:, :, 1] > 130) & (below_hsv[:, :, 2] > 140)
            if np.count_nonzero(red_dot) >= 2:
                return True

    if w >= 6 and h >= 6:
        cx1, cx2 = x + int(w * 0.30), x + int(w * 0.70)
        cy1, cy2 = y + int(h * 0.30), y + int(h * 0.70)
        if (cx2 - cx1) >= 2 and (cy2 - cy1) >= 2:
            center_mask = raw_mask[cy1:cy2, cx1:cx2]
            if (np.count_nonzero(center_mask) / float(center_mask.size)) < 0.65:
                return True
            center_hsv = hsv[cy1:cy2, cx1:cx2]
            inner_white = (center_hsv[:, :, 1] < 55) & (center_hsv[:, :, 2] > 205)
            if np.count_nonzero(inner_white) >= 1:
                return True

    tx1 = max(0, x - int(w * 0.8))
    tx2 = min(fov_w, x + w + int(w * 0.8))
    ty1 = min(fov_h, y + h + 1)
    ty2 = min(fov_h, y + h + max(12, int(h * 1.3)))
    if (ty2 - ty1) >= 4 and (tx2 - tx1) >= 6:
        below_hsv = hsv[ty1:ty2, tx1:tx2]
        white_below = (below_hsv[:, :, 1] < 45) & (below_hsv[:, :, 2] > 215)
        if (np.count_nonzero(white_below) / float((ty2 - ty1) * (tx2 - tx1))) > 0.15:
            return True

    pad = max(14, int(max(w, h) * 1.4))
    ex1, ex2 = max(0, x - pad), min(fov_w, x + w + pad)
    ey1, ey2 = max(0, y - pad), min(fov_h, y + h + pad)
    total_pink = np.count_nonzero(raw_mask[ey1:ey2, ex1:ex2])
    if (total_pink - area) > max(8, int(area * 0.45)):
        return True

    return False

def find_pure_diamond_markers(frame_bgr, hsv, min_area, left_offset, top_offset, fov_w, fov_h):
    mask_hsv = cv2.inRange(hsv, LOWER_TARGET, UPPER_TARGET)
    lab_a = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)[:, :, 1]
    mask_lab = cv2.inRange(lab_a, 145, 255)
    raw_mask = cv2.bitwise_and(mask_hsv, mask_lab)

    cnts, hierarchy = cv2.findContours(raw_mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts or hierarchy is None:
        return []

    markers = []
    hier = hierarchy[0]
    min_a = max(1, min(int(min_area), 40))
    max_dim = max(20, int(26 * RES_SCALE))

    for i, c in enumerate(cnts):
        if hier[i][2] != -1 or hier[i][3] != -1:
            continue
        area = cv2.contourArea(c)
        x, y, w, h = cv2.boundingRect(c)
        if area < min_a or w < 2 or h < 2 or w > max_dim or h > max_dim or area > 280:
            continue

        aspect = w / float(h)
        if aspect < 0.76 or aspect > 1.30:
            continue

        hull_area = cv2.contourArea(cv2.convexHull(c))
        if hull_area <= 0 or (area / float(hull_area)) < 0.84:
            continue

        extent = area / float(w * h)
        if extent < 0.42 or extent > 0.68:
            continue

        if w >= 7 and cv2.matchShapes(c, IDEAL_DIAMOND_CNT, cv2.CONTOURS_MATCH_I1, 0.0) > 0.30:
            continue

        if is_flag_or_noise(hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
            continue

        roi_mask = raw_mask[y:y + h, x:x + w]
        ys, xs = np.where(roi_mask > 0)
        if len(xs) > 0:
            cx = x + float(np.mean(xs))
            cy = y + float(np.min(ys)) + (h * 0.25)
        else:
            cx = x + w / 2.0
            cy = y + h * 0.35

        if not is_blocked_screen_zone(left_offset + cx, top_offset + cy):
            markers.append((cx, cy, h))

    return markers
class HighSpeedTracker:
    def __init__(self):
        self.active = False
        self.thread = None
        self.lock = threading.Lock()
        self.cfg = {
            "fov": 220,
            "strength": 95,
            "scan_rate": 240,
            "min_area": 6,
            "target_mode": "الأقرب للمنتصف",
            "body_part": "الصدر",
            "auto_aim": True,
            "mouse_monitor": False,
        }
        self.status = ("محرك العزل الهندسي + التتبع التنبؤي جاهز", "#00E5FF")

    def sync_config(self, app):
        with self.lock:
            self.cfg["fov"] = min(app.fov.get(), 300)
            self.cfg["strength"] = app.strength.get()
            self.cfg["scan_rate"] = app.scan_rate.get()
            self.cfg["min_area"] = app.min_area.get()
            self.cfg["target_mode"] = app.target_mode.get()
            self.cfg["body_part"] = app.body_part.get()
            self.cfg["auto_aim"] = app.auto_aim_enabled.get()
            self.cfg["mouse_monitor"] = app.mouse_monitor_enabled.get()

    def start(self):
        if not self.active:
            self.active = True
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def stop(self):
        self.active = False

    def _run(self):
        last_ui, locked_target, fire_ticks, lost_frames = 0.0, None, 0, 0
        hit_streak = 0
        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0
        prev_tx, prev_ty = None, None
        dxcam_fails = 0

        cam = None
        if HAS_DXCAM:
            try:
                cam = dxcam.create(output_color="BGR")
            except Exception:
                cam = None

        with mss.mss() as sct:
            while self.active:
                t0 = time.perf_counter()
                with self.lock:
                    cfg = self.cfg.copy()

                r = int(cfg["fov"] * RES_SCALE)
                left, top = max(0, CX - r), max(0, CY - r)
                right, bottom = min(SW, CX + r), min(SH, CY + r)
                fov_w, fov_h = right - left, bottom - top

                frame = None
                if cam is not None:
                    try:
                        frame = cam.grab(region=(left, top, right, bottom))
                        if frame is None:
                            dxcam_fails += 1
                            if dxcam_fails > 15:
                                cam = None
                        else:
                            dxcam_fails = 0
                    except Exception:
                        cam = None

                if frame is None:
                    mon = {"left": left, "top": top, "width": fov_w, "height": fov_h}
                    frame = np.ascontiguousarray(np.asarray(sct.grab(mon))[:, :, :3])

                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                markers = find_pure_diamond_markers(frame, hsv, cfg["min_area"], left, top, fov_w, fov_h)

                right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0
                left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0
                if left_click and right_click:
                    fire_ticks = min(150, fire_ticks + 1)
                else:
                    fire_ticks = 0

                if not right_click:
                    h_history.clear()
                    locked_target, smooth_x, smooth_y = None, None, None
                    prev_dx, prev_dy, rem_x, rem_y = 0.0, 0.0, 0.0, 0.0
                    prev_tx, prev_ty = None, None
                    lost_frames = 0
                    hit_streak = 0
                    time.sleep(0.002)
                    continue
                if markers and right_click:
                    lost_frames = 0
                    hit_streak += 1
                    part = str(cfg["body_part"])
                    if "رأس" in part or "راس" in part:
                        base_drop = 16
                    elif "رقب" in part:
                        base_drop = 26
                    elif "صدر" in part:
                        base_drop = 40
                    elif "بطن" in part:
                        base_drop = 58
                    elif "رجل" in part or "أرجل" in part:
                        base_drop = 82
                    else:
                        base_drop = 0

                    candidates = [
                        (left + mx, top + my + calc_drop_from_diamond(base_drop, h), h)
                        for (mx, my, h) in markers
                    ]
                    far_offset = (4 if "رأس" in part or "راس" in part else (6 if "رقب" in part else (9 if "صدر" in part else (12 if "بطن" in part else (15 if "رجل" in part or "أرجل" in part else 0))))) * RES_SCALE
                    candidates = [(x, y - (far_offset if h <= 9.5 * RES_SCALE else 0), h) for (x, y, h) in candidates]

                    if locked_target is not None:
                        best_ax, best_ay, best_h = min(
                            candidates,
                            key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]),
                        )
                        lock_limit = (195 if best_h <= 12 * RES_SCALE else (300 if best_h <= 22 * RES_SCALE else 450)) * RES_SCALE
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) > lock_limit:
                            best_ax, best_ay, best_h = min(
                                candidates,
                                key=lambda p: math.hypot(p[0] - CX, p[1] - CY),
                            )
                            prev_tx, prev_ty = None, None
                    else:
                        best_ax, best_ay, best_h = min(
                            candidates,
                            key=lambda p: math.hypot(p[0] - CX, p[1] - CY),
                        )

                    vel_x = (best_ax - prev_tx) if prev_tx is not None else 0.0
                    vel_y = (best_ay - prev_ty) if prev_ty is not None else 0.0
                    vel_x = max(-25.0, min(25.0, vel_x))
                    vel_y = max(-25.0, min(25.0, vel_y))
                    prev_tx, prev_ty = best_ax, best_ay

                    locked_target = (best_ax, best_ay)

                    first_lock = (smooth_x is None)
                    alpha = 0.45 if left_click else 0.90
                    smooth_x = best_ax if first_lock else (alpha * best_ax) + ((1.0 - alpha) * smooth_x)
                    smooth_y = best_ay if first_lock else (alpha * best_ay) + ((1.0 - alpha) * smooth_y)
                    dx, dy = smooth_x - CX, smooth_y - CY
                    dist = math.hypot(dx, dy)
                    if first_lock:
                        prev_dx, prev_dy = dx, dy
                    deriv_x, deriv_y = dx - prev_dx, dy - prev_dy
                    prev_dx, prev_dy = dx, dy

                    if cfg["auto_aim"]:
                        raw_s = max(0.01, min(1.25, (cfg["strength"] / 100.0) * 1.15))
                        # منطقة قفل تمنع الاهتزاز داخل الهدف مع بقاء كامل قوة السحب خارجه
                        dz_x = (3.8 if left_click else 0.9) * RES_SCALE
                        dz_y = (3.8 if left_click else 0.9) * RES_SCALE

                        if abs(dx) > dz_x:
                            eff_dx = dx - math.copysign(dz_x, dx)
                            kp_x = (0.46 if left_click else 0.68) * raw_s
                            damp_x = 0.65 if left_click else 0.26
                            move_x = (eff_dx * kp_x) - (deriv_x * damp_x)
                        else:
                            move_x, rem_x = 0.0, 0.0

                        if abs(dy) > dz_y:
                            eff_dy = dy - math.copysign(dz_y, dy)
                            kp_y = (0.48 if left_click else 0.68) * raw_s
                            damp_y = 0.65 if left_click else 0.26
                            move_y = (eff_dy * kp_y) - (deriv_y * damp_y)
                        else:
                            move_y, rem_y = 0.0, 0.0

                        if (prev_dx * dx) < 0:
                            rem_x = 0.0
                        if (prev_dy * dy) < 0:
                            rem_y = 0.0

                        rem_x += move_x
                        rem_y += move_y

                        if left_click and right_click and dy >= -1.0 and best_h > 9 * RES_SCALE:
                            recoil_comp = min(2.20, 1.05 + (fire_ticks * 0.015)) * raw_s * RES_SCALE
                            rem_y += recoil_comp

                        step_x, step_y = int(round(rem_x)), int(round(rem_y))
                        rem_x -= step_x
                        rem_y -= step_y

                        max_x = max(5, int((24 if left_click else 45) * raw_s * RES_SCALE))
                        max_y = max(5, int((24 if left_click else 42) * raw_s * RES_SCALE))
                        if hit_streak >= 1:
                            move_mouse_direct(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))



                    if t0 - last_ui >= 0.12:
                        mp = get_mouse_position()
                        mt = f"موقع الماوس: {mp} | المسافة: {int(dist)}px" if (mp and cfg["mouse_monitor"]) else f"الهدف: ({len(markers)})"
                        with self.lock:
                            self.status = (f"مثبت على الشخص [عزل+تنبؤ] ({mt})", "#00E676")
                        last_ui = t0
                else:
                    lost_frames += 1
                    if lost_frames > 15:
                        locked_target, smooth_x, smooth_y = None, None, None
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        prev_tx, prev_ty = None, None
                        hit_streak = 0

                    if t0 - last_ui >= 0.15:
                        mp = get_mouse_position()
                        mt = f"موقع الماوس: {mp}" if (mp and cfg["mouse_monitor"]) else "جاري المسح..."
                        with self.lock:
                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%) | {mt}", "#00E5FF")
                        last_ui = t0

                sleep_t = (1.0 / max(10, min(360, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0:
                    time.sleep(sleep_t)

    def update_config(self, **kw):
        with self.lock:
            if "strength" in kw: self.cfg["strength"] = kw["strength"]
            if "fov" in kw: self.cfg["fov"] = min(kw["fov"], 300)
            if "min_area" in kw: self.cfg["min_area"] = kw["min_area"]
            if "fps" in kw: self.cfg["scan_rate"] = kw["fps"]
            if "body_part" in kw: self.cfg["body_part"] = kw["body_part"]
            if "aim_hold" in kw: self.cfg["auto_aim"] = kw["aim_hold"]

    @property
    def detected_count(self):
        return 1 if "مثبت" in self.status[0] else 0
