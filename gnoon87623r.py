import os, time, ctypes, math, threading, cv2, mss
from collections import deque
import numpy as np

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

try:
    from ultralytics import YOLO
    HAS_YOLO = True
except Exception:
    HAS_YOLO = False

try:
    import vgamepad as vg
    gamepad = vg.VX360Gamepad()
    HAS_VGAMEPAD = True
except Exception:
    gamepad = None
    HAS_VGAMEPAD = False

user32 = ctypes.windll.user32

class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]

class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", XINPUT_GAMEPAD)]

try:
    xinput = ctypes.windll.xinput1_4
except Exception:
    try:
        xinput = ctypes.windll.xinput9_1_0
    except Exception:
        xinput = None

def get_unified_inputs():
    """يفحص جميع منافذ الكنترولر (Xbox / PS4 / PS5) بالإضافة إلى الماوس تلقائياً"""
    aim_pad, fire_pad = False, False
    if xinput is not None:
        state = XINPUT_STATE()
        for idx in range(4):
            if xinput.XInputGetState(idx, ctypes.byref(state)) == 0:
                if state.Gamepad.bLeftTrigger > 30:
                    aim_pad = True
                if state.Gamepad.bRightTrigger > 30:
                    fire_pad = True

    aim_mouse = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0
    fire_mouse = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0

    if aim_pad or fire_pad:
        return aim_pad, fire_pad, "CONTROLLER"
    if aim_mouse or fire_mouse:
        return aim_mouse, fire_mouse, "MOUSE"
    return False, False, "NONE"

def move_mouse_direct(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix != 0 or iy != 0:
        user32.mouse_event(0x0001, ix, iy, 0, 0)

_last_stick = (0, 0)

def reset_right_stick():
    global _last_stick
    if HAS_VGAMEPAD and gamepad is not None and _last_stick != (0, 0):
        gamepad.right_joystick(x_value=0, y_value=0)
        gamepad.update()
        _last_stick = (0, 0)

def move_right_stick(dx, dy):
    global _last_stick
    if not HAS_VGAMEPAD or gamepad is None:
        move_mouse_direct(dx, dy)
        return

    if abs(dx) < 0.55 and abs(dy) < 0.55:
        reset_right_stick()
        return

    def balance_axis(val):
        mag = abs(val)
        if mag < 0.55:
            return 0
        sign = 1 if val > 0 else -1
        deadzone_break = 3400
        response = deadzone_break + int((mag ** 0.72) * 1450)
        return sign * min(32767, response)

    rx = balance_axis(dx)
    ry = balance_axis(-dy)
    if (rx, ry) != _last_stick:
        gamepad.right_joystick(x_value=rx, y_value=ry)
        gamepad.update()
        _last_stick = (rx, ry)

LOWER_TARGET = np.array([138, 110, 120])
UPPER_TARGET = np.array([160, 255, 255])

BODY_DROP_PIXELS = {
    "على العلامة مباشرة": 0, "الرأس": 16, "الرقبة": 26,
    "الصدر": 40, "البطن": 58, "الأرجل": 82,
}

SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
CX, CY = SW // 2, SH // 2

h_history = deque(maxlen=5)

def calc_drop_from_diamond(base_drop, raw_h, h_points=(10.0, 14.0, 19.0, 25.0)):
    if base_drop <= 2.2:
        return 2.0
    raw_h = float(raw_h)
    if h_history and abs(raw_h - h_history[-1]) > 4.0:
        h_history.clear()
    h_history.append(raw_h)
    smooth_h = sum(h_history) / len(h_history)
    scale = float(np.interp(smooth_h, h_points, [0.55, 1.05, 1.85, 3.00]))
    return base_drop * scale

def is_blocked_screen_zone(abs_x, abs_y):
    if abs_y < 115 or abs_y > (SH - 130):
        return True
    if (CX - 280) <= abs_x <= SW and (CY + 35) <= abs_y <= SH:
        return True
    if abs_x < (CX - 240) and (CY - 60) <= abs_y <= SH:
        return True
    return False
def create_diamond_templates():
    tmpls = []
    for size in (8, 10, 12, 14, 16, 18, 20):
        img = np.zeros((size, size), dtype=np.uint8)
        mid = size // 2
        pts = np.array([[mid, 0], [size - 1, mid], [mid, size - 1], [0, mid]], dtype=np.int32)
        cv2.fillPoly(img, [pts], 255)
        tmpls.append(img)
    return tmpls

DIAMOND_TEMPLATES = create_diamond_templates()

def is_flag_quad_layer(hsv, raw_mask, x, y, w, h, fov_w, fov_h):
    tx1 = max(0, x - int(w * 0.9))
    tx2 = min(fov_w, x + w + int(w * 0.9))
    ty1 = min(fov_h, y + h)
    ty2 = min(fov_h, y + h + max(14, int(h * 1.4)))
    if (ty2 - ty1) >= 4 and (tx2 - tx1) >= 6:
        below_hsv = hsv[ty1:ty2, tx1:tx2]
        white_below = (below_hsv[:, :, 1] < 55) & (below_hsv[:, :, 2] > 195)
        if (np.count_nonzero(white_below) / float((ty2 - ty1) * (tx2 - tx1))) > 0.08:
            return True

    ay1 = max(0, y - max(12, int(h * 1.1)))
    ay2 = max(0, y)
    if (ay2 - ay1) >= 4 and (tx2 - tx1) >= 6:
        above_hsv = hsv[ay1:ay2, tx1:tx2]
        white_above = (above_hsv[:, :, 1] < 55) & (above_hsv[:, :, 2] > 195)
        if (np.count_nonzero(white_above) / float((ay2 - ay1) * (tx2 - tx1))) > 0.09:
            return True

    bx1, bx2 = max(0, x - 3), min(fov_w, x + w + 3)
    by1, by2 = max(0, y - 3), min(fov_h, y + h + 3)
    border_hsv = hsv[by1:by2, bx1:bx2]
    border_white = (border_hsv[:, :, 1] < 45) & (border_hsv[:, :, 2] > 215)
    if np.count_nonzero(border_white) >= max(4, int((w + h) * 0.35)):
        return True

    if w >= 6 and h >= 6:
        cx1, cx2 = x + int(w * 0.28), x + int(w * 0.72)
        cy1, cy2 = y + int(h * 0.28), y + int(h * 0.72)
        if (cx2 - cx1) >= 2 and (cy2 - cy1) >= 2:
            center_mask = raw_mask[cy1:cy2, cx1:cx2]
            if (np.count_nonzero(center_mask) / float(center_mask.size)) < 0.78:
                return True
            center_hsv = hsv[cy1:cy2, cx1:cx2]
            inner_white = (center_hsv[:, :, 1] < 70) & (center_hsv[:, :, 2] > 180)
            if np.count_nonzero(inner_white) >= 1:
                return True

    return False

def is_strictly_rejected(c, hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
    abs_cx = left_offset + x + (w * 0.5)
    abs_bottom = top_offset + y + h

    if abs(abs_cx - CX) <= 28 and -14 <= (CY - abs_bottom) <= 70:
        ry1, ry2 = min(fov_h, y + h), min(fov_h, y + h + max(18, int(h * 1.5)))
        rx1, rx2 = max(0, x - 4), min(fov_w, x + w + 4)
        if (ry2 - ry1) >= 4 and (rx2 - rx1) >= 4:
            below_hsv = hsv[ry1:ry2, rx1:rx2]
            red_dot = ((below_hsv[:, :, 0] <= 14) | (below_hsv[:, :, 0] >= 166)) & (below_hsv[:, :, 1] > 130) & (below_hsv[:, :, 2] > 140)
            if np.count_nonzero(red_dot) >= 2:
                return True

    if w > 19 or h > 19 or area > 270:
        return True

    if is_flag_quad_layer(hsv, raw_mask, x, y, w, h, fov_w, fov_h):
        return True

    env_pad = max(16, int(max(w, h) * 1.5))
    ex1, ex2 = max(0, x - env_pad), min(fov_w, x + w + env_pad)
    ey1, ey2 = max(0, y - env_pad), min(fov_h, y + h + env_pad)
    env_hsv = hsv[ey1:ey2, ex1:ex2]
    env_area = float((ex2 - ex1) * (ey2 - ey1))
    if env_area > 0:
        foliage = (env_hsv[:, :, 0] >= 22) & (env_hsv[:, :, 0] <= 98) & (env_hsv[:, :, 1] > 55)
        if (np.count_nonzero(foliage) / env_area) > 0.16:
            return True
        total_pink = np.count_nonzero(raw_mask[ey1:ey2, ex1:ex2])
        if (total_pink - area) > max(3, int(area * 0.22)):
            return True

    if 4 <= w <= 15 and 4 <= h <= 15:
        return False

    aspect = w / float(h)
    if aspect < 0.80 or aspect > 1.25:
        return True

    extent = area / float(w * h)
    if extent < 0.44 or extent > 0.66:
        return True

    perim = cv2.arcLength(c, True)
    if perim > 0:
        circularity = (4.0 * math.pi * area) / (perim * perim)
        if circularity > 0.84 or circularity < 0.65:
            return True

    return False

def matches_diamond_shape(raw_mask, x, y, w, h):
    if 4 <= w <= 6 and 4 <= h <= 6:
        return abs(w - h) <= 1

    if w < 4 or h < 4 or w > 19 or h > 19:
        return False

    roi = raw_mask[y:y + h, x:x + w]
    best_score = 0.0
    for tmpl in DIAMOND_TEMPLATES:
        resized_roi = cv2.resize(roi, (tmpl.shape[1], tmpl.shape[0]), interpolation=cv2.INTER_NEAREST)
        score = float(cv2.matchTemplate(resized_roi, tmpl, cv2.TM_CCOEFF_NORMED).max())
        if score > best_score:
            best_score = score

    return best_score >= 0.54

def load_ai_model():
    if not HAS_YOLO:
        return None
    import sys
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for name in ["best.onnx", "best.pt", "yolov8n.onnx", "yolov8n.pt"]:
        for path in [name, os.path.join(base_dir, name)]:
            if os.path.exists(path):
                try:
                    return YOLO(path, task="detect")
                except Exception:
                    pass
    return None

MARKER_KERNEL = np.ones((2, 2), np.uint8)

def find_color_markers(hsv, min_area, left_offset, top_offset, fov_w, fov_h):
    raw_mask = cv2.inRange(hsv, LOWER_TARGET, UPPER_TARGET)
    merged_mask = cv2.dilate(raw_mask, MARKER_KERNEL, iterations=1)
    cnts, _ = cv2.findContours(merged_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return []

    raw, big_zones = [], []
    min_a = max(2, min(min_area, 8))
    for c in cnts:
        area = cv2.contourArea(c)
        x, y, w, h = cv2.boundingRect(c)

        if area > 4500 or w > 110 or h > 95:
            big_zones.append((x - 10, y - 10, x + w + 10, y + h + 10))
            continue
        if area < min_a or w < 3 or h < 3:
            continue

        if is_strictly_rejected(c, hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
            continue

        if not matches_diamond_shape(raw_mask, x, y, w, h):
            continue

        roi_mask = raw_mask[y:y + h, x:x + w]
        ys, xs = np.where(roi_mask > 0)
        if len(xs) > 0:
            cx = x + float(np.mean(xs))
            cy = y + float(np.min(ys)) + (h * 0.25)
        else:
            cx = x + w / 2.0
            cy = y + h * 0.35

        if is_blocked_screen_zone(left_offset + cx, top_offset + cy):
            continue

        sy1, sy2 = max(0, int(cy - 28)), min(fov_h, int(cy + 28))
        sx1, sx2 = max(0, int(cx - 28)), min(fov_w, int(cx + 28))
        if (sy2 - sy1) > 8 and (sx2 - sx1) > 8:
            density = np.count_nonzero(raw_mask[sy1:sy2, sx1:sx2]) / float((sy2 - sy1) * (sx2 - sx1))
            if density > 0.38:
                continue

        raw.append((cx, cy, h))

    return [
        (cx1, cy1, h1) for (cx1, cy1, h1) in raw
        if not any(bx1 <= cx1 <= bx2 and by1 <= cy1 <= by2 for (bx1, by1, bx2, by2) in big_zones)
    ]

def find_ai_color_targets(frame, hsv, ai_model, min_area, left_offset, top_offset, fov_w, fov_h):
    color_markers = find_color_markers(hsv, min_area, left_offset, top_offset, fov_w, fov_h)
    if ai_model is None:
        return color_markers, False

    try:
        results = ai_model.predict(frame, classes=[0], conf=0.38, imgsz=320, verbose=False)
    except Exception:
        return color_markers, False

    ai_verified = []
    for r in results:
        if r.boxes is None:
            continue
        for box in r.boxes.xyxy.cpu().numpy():
            x1, y1, x2, y2 = box
            bw, bh = (x2 - x1), (y2 - y1)
            if bw < 10 or bh < 18:
                continue
            if bw > (fov_w * 0.85) and bh > (fov_h * 0.90):
                continue

            body_cx = left_offset + x1 + (bw * 0.5)
            body_cy = top_offset + y1 + (bh * 0.25)
            if is_blocked_screen_zone(body_cx, body_cy):
                continue

            matched_color = None
            for (mx, my, mh) in color_markers:
                if (x1 - 28) <= mx <= (x2 + 28) and (y1 - 48) <= my <= (y1 + bh * 0.45):
                    matched_color = (mx, my, mh)
                    break

            if matched_color is not None:
                ai_verified.append(matched_color)

    return (ai_verified if ai_verified else color_markers), bool(ai_verified)
class HighSpeedTracker:
    def __init__(self):
        self.active = False
        self.thread = None
        self.lock = threading.Lock()
        self.cfg = {
            "fov": 220, "strength": 100, "scan_rate": 240, "min_area": 3,
            "target_mode": "قفل واحد مغلق", "body_part": "على العلامة مباشرة",
            "auto_aim": True, "mouse_monitor": True
        }
        pad_state = "متصل (PS/Xbox/PC)" if HAS_VGAMEPAD else "وضع الماوس (PC)"
        self.status = ("متوقف", f"النظام الشامل جاهز | {pad_state}", "يدعم: PC + سوني + Xbox تلقائياً")

    def sync_config(self, app):
        with self.lock:
            self.cfg["fov"] = min(app.fov.get(), 320)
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
        reset_right_stick()

    def _run(self):
        last_ui, locked_target, fire_ticks, lost_frames = 0.0, None, 0, 0
        hit_streak = 0
        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0
        ai_model = load_ai_model()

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

                r = cfg["fov"]
                left, top = max(0, CX - r), max(0, CY - r)
                right, bottom = min(SW, CX + r), min(SH, CY + r)
                fov_w, fov_h = right - left, bottom - top

                frame = None
                if cam is not None:
                    try:
                        frame = cam.grab(region=(left, top, right, bottom))
                    except Exception:
                        frame = None

                if frame is None:
                    mon = {"left": left, "top": top, "width": fov_w, "height": fov_h}
                    frame = np.ascontiguousarray(np.asarray(sct.grab(mon))[:, :, :3])

                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                markers = find_color_markers(hsv, cfg["min_area"], left, top, fov_w, fov_h)
                ai_active = False

                if ai_model is not None and not markers:
                    ai_markers, ai_active = find_ai_color_targets(frame, hsv, ai_model, cfg["min_area"], left, top, fov_w, fov_h)
                    if ai_markers:
                        markers = ai_markers

                aim_btn, fire_btn, input_dev = get_unified_inputs()
                if fire_btn and aim_btn:
                    fire_ticks = min(140, fire_ticks + 1)
                else:
                    fire_ticks = 0

                if not aim_btn:
                    reset_right_stick()
                    h_history.clear()
                    locked_target, smooth_x, smooth_y = None, None, None
                    prev_dx, prev_dy, rem_x, rem_y = 0.0, 0.0, 0.0, 0.0
                    lost_frames = 0
                    hit_streak = 0

                if markers and aim_btn:
                    lost_frames = 0
                    hit_streak += 1
                    part = str(cfg["body_part"])
                if 'رأس' in part or 'راس' in part:
                    base_drop = 19
                elif 'رقب' in part:
                    base_drop = 27
                elif 'صدر' in part:
                    base_drop = 40
                elif 'بطن' in part:
                    base_drop = 55
                elif 'رجل' in part or 'أرجل' in part:
                    base_drop = 75
                else:
                    base_drop = 0
                candidates = [
                    (
                        left + mx,
                        top + my + calc_drop_from_diamond(base_drop, h),
                        h
                    )
                    for (mx, my, h, *_) in markers
                ]
                far_offset = 4 if 'رأس' in part or 'راس' in part else (6 if 'رقب' in part else (8 if 'صدر' in part else (10 if 'بطن' in part else (14 if 'رجل' in part or 'أرجل' in part else 0))))
                candidates = [(x, y - (far_offset + 5 if h <= 8 else (far_offset if h <= 12 else 0)), h) for (x, y, h) in candidates]

                if locked_target is not None:
                        best_ax, best_ay, best_h = min(
                            candidates,
                            key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]),
                        )
                        lock_limit = 165 if best_h <= 12 else (260 if best_h <= 22 else 400)
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) > lock_limit:
                            best_ax, best_ay, best_h = min(
                                candidates,
                                key=lambda p: math.hypot(p[0] - CX, p[1] - CY),
                            )
                else:
                        best_ax, best_ay, best_h = min(
                            candidates,
                            key=lambda p: math.hypot(p[0] - CX, p[1] - CY),
                        )

                        locked_target = (best_ax, best_ay)

                first_lock = (smooth_x is None)
                alpha = 0.78 if fire_btn else 0.88
                smooth_x = best_ax if first_lock else (alpha * best_ax) + ((1.0 - alpha) * smooth_x)
                smooth_y = best_ay if first_lock else (alpha * best_ay) + ((1.0 - alpha) * smooth_y)

                dx, dy = smooth_x - CX, smooth_y - CY
                dist = math.hypot(dx, dy)
                if first_lock:
                    prev_dx, prev_dy = dx, dy
                deriv_x, deriv_y = dx - prev_dx, dy - prev_dy
                prev_dx, prev_dy = dx, dy

                if cfg["auto_aim"]:
                    raw_s = max(0.01, min(1.0, cfg["strength"] / 100.0))

                    if input_dev == "CONTROLLER" and HAS_VGAMEPAD:
                        kp = (0.36 if fire_btn else 0.44) * raw_s
                        kd = (0.28 if fire_btn else 0.14) * raw_s
                        ctrl_x = (dx * kp) - (deriv_x * kd)
                        ctrl_y = (dy * kp) - (deriv_y * kd)
                        if fire_btn and aim_btn:
                            ctrl_y += min(2.4, 0.85 + (fire_ticks * 0.015)) * raw_s
                        max_vel = (16.0 if fire_btn else 26.0) * raw_s
                        ctrl_x = max(-max_vel, min(max_vel, ctrl_x))
                        ctrl_y = max(-max_vel, min(max_vel, ctrl_y))
                        if hit_streak >= 1:
                            move_right_stick(ctrl_x, ctrl_y)
                        else:
                            reset_right_stick()
                    else:
                        power = (raw_s ** 1.25) * 1.48
                        dz_x = (2.8 if fire_btn else 0.9) * max(0.35, 1.15 - raw_s)
                        dz_y = (2.4 if fire_btn else 0.9) * max(0.35, 1.15 - raw_s)
                        move_x = ((dx - math.copysign(dz_x, dx)) * min(0.98, power * (0.76 if fire_btn else 0.94)) - (deriv_x * (0.58 if fire_btn else 0.16))) if abs(dx) > dz_x else 0.0
                        move_y = ((dy - math.copysign(dz_y, dy)) * min(0.98, power * (0.80 if fire_btn else 0.92)) - (deriv_y * (0.52 if fire_btn else 0.16))) if abs(dy) > dz_y else 0.0
                        if abs(dx) <= dz_x:
                            rem_x = 0.0
                        if abs(dy) <= dz_y:
                            rem_y = 0.0
                        rem_x += move_x
                        rem_y += move_y
                        if fire_btn and aim_btn:
                            rem_y += min(3.10, 1.15 + (fire_ticks * 0.022)) * raw_s
                        step_x, step_y = int(round(rem_x)), int(round(rem_y))
                        rem_x -= step_x
                        rem_y -= step_y
                        max_x = max(8, int((32 if fire_btn else 85) * raw_s))
                        max_y = max(8, int((36 if fire_btn else 75) * raw_s))
                        if hit_streak >= 1:
                            move_mouse_direct(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))

                if t0 - last_ui >= 0.12:
                    dev_ar = "كنترولر" if input_dev == "CONTROLLER" else "ماوس PC"
                    mode_tag = f"AI+{dev_ar}" if ai_active else f"قفل+{dev_ar}"
                    mt = f"الجهاز: {dev_ar} | المسافة: {int(dist)}px" if cfg["mouse_monitor"] else "—"
                    with self.lock:
                        self.status = (f"[{mode_tag}] مثبت على الشخص ({len(markers)})", f"الهدف: ({int(best_ax)}, {int(best_ay)})", mt)
                        last_ui = t0
                else:
                    reset_right_stick()
                    lost_frames += 1
                    if lost_frames > 12:
                        locked_target, smooth_x, smooth_y = None, None, None
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        hit_streak = 0

                    if t0 - last_ui >= 0.15:
                        mt = "جاهز (PC / PS / Xbox)" if cfg["mouse_monitor"] else "—"
                        with self.lock:
                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%)...", f"نطاق البحث: {r}px | جاهز للتثبيت", mt)
                        last_ui = t0
                        sleep_t = (1.0 / max(10, min(360, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0.001:
                    time.sleep(sleep_t)