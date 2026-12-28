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

user32 = ctypes.windll.user32

# نطاق اللون البنفسجي المشبع للمعين (محسّن للثبات في مختلف الإضاءات والمسافات)
LOWER_TARGET = np.array([129, 75, 85])
UPPER_TARGET = np.array([166, 255, 255])

BODY_DROP_PIXELS = {
    "على العلامة مباشرة": 0, "الرأس": 16, "الرقبة": 26,
    "الصدر": 40, "البطن": 58, "الأرجل": 82,
}

SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
CX, CY = SW // 2, SH // 2

h_history = deque(maxlen=6)

def calc_drop_from_diamond(base_drop, raw_h, h_points=(10.0, 14.0, 19.0, 25.0)):
    if base_drop <= 2.2:
        return 2.0

    raw_h = float(raw_h)
    if h_history and abs(raw_h - h_history[-1]) > 4.5:
        h_history.clear()

    h_history.append(raw_h)
    smooth_h = sum(h_history) / len(h_history)

    scale = float(np.interp(smooth_h, h_points, [0.55, 1.05, 1.85, 3.00]))
    return base_drop * scale

def move_mouse_direct(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix == 0 and iy == 0:
        return
    user32.mouse_event(0x0001, ix, iy, 0, 0)

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_mouse_position():
    pt = POINT()
    return (pt.x, pt.y) if user32.GetCursorPos(ctypes.byref(pt)) else None

def is_blocked_screen_zone(abs_x, abs_y):
    # حجب البوصلة العلوية وشريط الواجهة السفلي
    if abs_y < 115 or abs_y > (SH - 130):
        return True
    # حجب منطقة السلاح والمنظار ووميض الطلق في الأسفل
    if (CX - 300) <= abs_x <= (CX + 380) and (CY + 28) <= abs_y <= SH:
        return True
    return False

def load_flag_templates():
    import sys
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    tmpls = []
    for fname in ("flag_a.png", "flag_b.png", "flag_c.png"):
        fpath = os.path.join(base_dir, fname)
        if os.path.exists(fpath):
            img = cv2.imread(fpath, cv2.IMREAD_GRAYSCALE)
            if img is not None and img.size > 0:
                tmpls.append(img)
    return tmpls

FLAG_TEMPLATES = load_flag_templates()

def matches_flag_template(hsv, x, y, w, h, fov_w, fov_h):
    if not FLAG_TEMPLATES:
        return False
    pad = max(14, int(max(w, h) * 0.65))
    x1, x2 = max(0, x - pad), min(fov_w, x + w + pad)
    y1, y2 = max(0, y - pad), min(fov_h, y + h + pad)
    roi_v = hsv[y1:y2, x1:x2, 2]
    rh, rw = roi_v.shape[:2]
    for tmpl in FLAG_TEMPLATES:
        for scale in (0.22, 0.32, 0.45, 0.60, 0.78, 0.95, 1.15):
            tw = max(8, int(tmpl.shape[1] * scale))
            th = max(8, int(tmpl.shape[0] * scale))
            if tw >= rw or th >= rh:
                continue
            resized = cv2.resize(tmpl, (tw, th))
            score = float(cv2.matchTemplate(roi_v, resized, cv2.TM_CCOEFF_NORMED).max())
            if score >= 0.54:
                return True
    return False

def is_flag_or_circle(c, hsv, mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
    abs_cx = left_offset + x + (w * 0.5)
    abs_cy = top_offset + y + (h * 0.5)

    # 1. فحص قوالب الأعلام المحفوظة (A / B / C) بحساسية عالية
    if matches_flag_template(hsv, x, y, w, h, fov_w, fov_h):
        return True

    # 2. فحص النص الأبيض أو رقم المسافة أسفل العلم مباشرة
    if w >= 8 and h >= 8:
        tx1 = max(0, x - int(w * 0.35))
        tx2 = min(fov_w, x + w + int(w * 0.35))
        ty1 = min(fov_h, y + h + 1)
        ty2 = min(fov_h, y + h + max(10, int(h * 0.95)))
        if (ty2 - ty1) >= 4 and (tx2 - tx1) >= 6:
            below_text_hsv = hsv[ty1:ty2, tx1:tx2]
            white_text = (below_text_hsv[:, :, 1] < 45) & (below_text_hsv[:, :, 2] > 215)
            white_ratio = np.count_nonzero(white_text) / float((ty2 - ty1) * (tx2 - tx1))
            if white_ratio > 0.14:
                return True

    # تمرير معيّن الشخص الصغير والبعيد جداً إذا لم يكن تحته نص أبيض
    if w < 9 or h < 9:
        return False

    # 3. فحص وجود حرف أبيض (A / B / C) أو فراغ داخل منتصف الشكل
    cx1, cx2 = x + int(w * 0.25), x + int(w * 0.75)
    cy1, cy2 = y + int(h * 0.25), y + int(h * 0.75)
    if (cx2 - cx1) >= 3 and (cy2 - cy1) >= 3:
        center_hsv = hsv[cy1:cy2, cx1:cx2]
        inner_white = (center_hsv[:, :, 1] < 55) & (center_hsv[:, :, 2] > 200)
        if np.count_nonzero(inner_white) >= 2:
            return True

        center_mask = mask[cy1:cy2, cx1:cx2]
        if (np.count_nonzero(center_mask) / float(center_mask.size)) < 0.35:
            return True

    # 4. تجاهل أيقونة الجمجمة أعلى نقطة التصويب
    abs_bottom = top_offset + y + h
    if abs(abs_cx - CX) <= 22 and -10 <= (CY - abs_bottom) <= 55:
        ry1, ry2 = min(fov_h, y + h), min(fov_h, y + h + max(18, int(h * 1.4)))
        rx1, rx2 = max(0, x), min(fov_w, x + w)
        if (ry2 - ry1) >= 4 and (rx2 - rx1) >= 4:
            below_hsv = hsv[ry1:ry2, rx1:rx2]
            red_dot = ((below_hsv[:, :, 0] <= 12) | (below_hsv[:, :, 0] >= 168)) & (below_hsv[:, :, 1] > 140) & (below_hsv[:, :, 2] > 150)
            if np.count_nonzero(red_dot) >= 3:
                return True

    # 5. تجاهل الشكل الدائري أو الأيقونات الكبيرة
    extent = area / float(w * h)
    perim = cv2.arcLength(c, True)
    if perim > 0:
        circularity = (4.0 * math.pi * area) / (perim * perim)
        if circularity > 0.78 and extent > 0.65:
            return True

    # 6. حجم العلم يكون أكبر من معين اللاعب في المسافات المتوسطة والقريبة
    if w > 34 or h > 34 or area > 750:
        return True

    return False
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

MARKER_KERNEL = np.ones((3, 3), np.uint8)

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

        # تجاهل الجدران واللوحات الضخمة فقط دون تعطيل الأهداف القريبة منها
        if area > 4500 or w > 110 or h > 95:
            big_zones.append((x - 5, y - 5, x + w + 5, y + h + 5))
            continue
        if area < min_a or w < 2 or h < 2:
            continue

        aspect = w / float(h)
        if aspect < 0.42 or aspect > 2.25:
            continue

        hull_area = cv2.contourArea(cv2.convexHull(c))
        if hull_area <= 0 or (area / float(hull_area)) < 0.38:
            continue

        # فحص وتجاهل الأعلام والدوائر والجمجمة دون حجب المنطقة المحيطة ليمر التتبع بسلاسة
        if is_flag_or_circle(c, hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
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
            else:
                ry1, ry2 = max(0, int(y1 - 38)), min(fov_h, int(y1 + bh * 0.25))
                rx1, rx2 = max(0, int(x1)), min(fov_w, int(x2))
                if (ry2 - ry1) > 4 and (rx2 - rx1) > 4:
                    sub_mask = cv2.inRange(hsv[ry1:ry2, rx1:rx2], LOWER_TARGET, UPPER_TARGET)
                    if cv2.countNonZero(sub_mask) >= max(3, min_area):
                        tx = x1 + (bw * 0.5)
                        ty = y1 + (bh * 0.14)
                        if not is_blocked_screen_zone(left_offset + tx, top_offset + ty):
                            ai_verified.append((tx, ty, max(8.0, bh * 0.15)))

            return (ai_verified if ai_verified else color_markers), bool(ai_verified)

class HighSpeedTracker:
    def __init__(self):
        self.active = False
        self.thread = None
        self.lock = threading.Lock()
        self.cfg = {
            "fov": 220, "strength": 85, "scan_rate": 240, "min_area": 3,
            "target_mode": "قفل واحد مغلق", "body_part": "على العلامة مباشرة",
            "auto_aim": True, "mouse_monitor": True
        }
        self.status = ("متوقف", "محرك AI + تثبيت السلاح جاهز.", "موقع الماوس: — | المسافة: —")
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

    def _run(self):
        last_ui, locked_target, fire_ticks = 0.0, None, 0
        hit_streak = 0
        lost_frames = 0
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

                if ai_model is not None and (not markers or len(markers) > 1):
                    ai_markers, ai_active = find_ai_color_targets(frame, hsv, ai_model, cfg["min_area"], left, top, fov_w, fov_h)
                    if ai_markers:
                        markers = ai_markers

                right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0
                left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0

                if left_click and right_click:
                    fire_ticks = min(120, fire_ticks + 1)
                else:
                    fire_ticks = 0

                if not right_click:
                    h_history.clear()
                    locked_target, smooth_x, smooth_y = None, None, None
                    prev_dx, prev_dy, rem_x, rem_y = 0.0, 0.0, 0.0, 0.0
                    lost_frames = 0
                    hit_streak = 0

                if markers and right_click:
                    lost_frames = 0
                    hit_streak += 1
                    part = str(cfg["body_part"])
                    if "رأس" in part:
                        base_drop = 14
                    elif "رقب" in part:
                        base_drop = 22
                    elif "صدر" in part:
                        base_drop = 32
                    elif "بطن" in part:
                        base_drop = 45
                    elif "رجل" in part or "أرجل" in part:
                        base_drop = 62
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
                    if locked_target is not None:
                        best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]))
                        lock_limit = 160 if best_h <= 12 else (250 if best_h <= 22 else 380)
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) > lock_limit:
                            best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))
                    else:
                        best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))

                    locked_target = (best_ax, best_ay)

                    # تنعيم متوازن لثبات قوي على الهدف بدون ارتجاف
                    first_lock = (smooth_x is None)
                    smooth_x = best_ax if first_lock else (0.76 * best_ax) + (0.24 * smooth_x)
                    smooth_y = best_ay if first_lock else (0.76 * best_ay) + (0.24 * smooth_y)
                    dx, dy = smooth_x - CX, smooth_y - CY
                    dist = math.hypot(dx, dy)
                    if first_lock:
                        prev_dx, prev_dy = dx, dy
                    deriv_x, deriv_y = dx - prev_dx, dy - prev_dy
                    prev_dx, prev_dy = dx, dy

                    dz_x = 4.5 if left_click else 2.0
                    dz_y = 3.0 if left_click else 1.8

                    if cfg["auto_aim"]:
                        s = max(0.10, min(1.0, cfg["strength"] / 100.0))

                        if abs(dx) > dz_x:
                            eff_dx = dx - math.copysign(dz_x, dx)
                            kp_x = min(0.48 if left_click else 0.72, s * (0.58 if left_click else 0.85))
                            damp_x = 0.75 if left_click else 0.50
                            move_x = (eff_dx * kp_x) - (deriv_x * damp_x)
                        else:
                            move_x, rem_x = 0.0, 0.0

                        if abs(dy) > dz_y:
                            eff_dy = dy - math.copysign(dz_y, dy)
                            kp_y = min(0.62, s * 0.76)
                            damp_y = 0.60 if left_click else 0.44
                            move_y = (eff_dy * kp_y) - (deriv_y * damp_y)
                        else:
                            move_y, rem_y = 0.0, 0.0

                        rem_x += move_x
                        rem_y += move_y
                        if left_click and right_click:
                            ai_recoil_y = min(2.65, 1.05 + (fire_ticks * 0.018)) * s
                            rem_y += ai_recoil_y
                        step_x, step_y = int(rem_x), int(rem_y)
                        rem_x -= step_x
                        rem_y -= step_y

                        max_x = 14 if left_click else max(20, int(20 + (s * 30)))
                        max_y = max(18, int(18 + (s * 26)))
                        if hit_streak >= 1:
                            move_mouse_direct(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))

                    if t0 - last_ui >= 0.12:
                        mp = get_mouse_position()
                        mode_tag = "AI+ثبات قوي" if ai_active else "قفل+ثبات قوي"
                        mt = f"موقع الماوس: {mp} | المسافة: {int(dist)}px" if (mp and cfg["mouse_monitor"]) else "—"
                        with self.lock:
                            self.status = (f"[{mode_tag}] مثبت على الهدف ({len(markers)})", f"الهدف: ({int(best_ax)}, {int(best_ay)})", mt)
                        last_ui = t0
                else:
                    # الاحتفاظ بالهدف حتى 6 إطارات لتجنب فك القفل إذا اختفى اللون لحظياً قرب علم أو عائق
                    lost_frames += 1
                    if lost_frames > 6:
                        locked_target, smooth_x, smooth_y = None, None, None
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        hit_streak = 0

                    if t0 - last_ui >= 0.15:
                        mp = get_mouse_position()
                        mt = f"موقع الماوس: {mp}" if (mp and cfg["mouse_monitor"]) else "—"
                        with self.lock:
                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%)...", f"نطاق البحث: {r}px | جاهز للتثبيت", mt)
                        last_ui = t0

                sleep_t = (1.0 / max(10, min(360, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0.001:
                    time.sleep(sleep_t)