import time, ctypes, math, threading, cv2, mss
import numpy as np

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()

user32 = ctypes.windll.user32
LOWER_TARGET = np.array([130, 125, 125])
UPPER_TARGET = np.array([174, 255, 255])

BODY_DROP_PIXELS = {
    "على العلامة مباشرة": 0, "الرأس": 12, "الرقبة": 20,
    "الصدر": 32, "البطن": 48, "الأرجل": 68,
}

SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
CX, CY = SW // 2, SH // 2

PUL = ctypes.POINTER(ctypes.c_ulong)
class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]

class Input_I(ctypes.Union):
    _fields_ = [("mi", MouseInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]

def move_mouse_sendinput(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix == 0 and iy == 0:
        return
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.mi = MouseInput(ix, iy, 0, 0x0001, 0, ctypes.pointer(extra))
    x = Input(ctypes.c_ulong(0), ii_)
    user32.SendInput(1, ctypes.pointer(x), ctypes.sizeof(x))

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_mouse_position():
    pt = POINT()
    return (pt.x, pt.y) if user32.GetCursorPos(ctypes.byref(pt)) else None

def find_human_markers(frame, hsv, min_area, top_offset, fov_w, fov_h):
    mask = cv2.inRange(hsv, LOWER_TARGET, UPPER_TARGET)
    cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return []

    raw, big_zones = [], []
    for i, c in enumerate(cnts):
        if hier[0][i][3] != -1:
            continue
        area = cv2.contourArea(c)
        x, y, w, h = cv2.boundingRect(c)
        if area > 180 or w > 22 or h > 22:
            big_zones.append((x - 25, y - 25, x + w + 25, y + h + 25))
            continue
        if area < max(6, min(min_area, 10)):
            continue
        abs_y = top_offset + y
        if abs_y > (CY - 6) or abs_y < 110 or w < 4 or h < 4:
            continue
        aspect = w / float(h)
        if aspect < 0.72 or aspect > 1.35:
            continue
        hull_area = cv2.contourArea(cv2.convexHull(c))
        if hull_area <= 0 or (area / float(hull_area)) < 0.80:
            continue

        M = cv2.moments(c)
        cx = (M["m10"] / M["m00"]) if M["m00"] > 0 else (x + w / 2.0)
        cy = (M["m01"] / M["m00"]) if M["m00"] > 0 else (y + h / 2.0)

        sy1, sy2 = max(0, int(cy - 30)), min(fov_h, int(cy + 30))
        sx1, sx2 = max(0, int(cx - 30)), min(fov_w, int(cx + 30))
        if (sy2 - sy1) > 10 and (sx2 - sx1) > 10:
            if (np.count_nonzero(mask[sy1:sy2, sx1:sx2]) / float((sy2 - sy1) * (sx2 - sx1))) > 0.14:
                continue

        by1, by2 = min(fov_h - 1, int(y + h + 2)), min(fov_h, int(y + h + 24))
        bx1, bx2 = max(0, int(cx - 7)), min(fov_w, int(cx + 7))
        if (by2 - by1) >= 6 and (bx2 - bx1) >= 6:
            if np.std(frame[by1:by2, bx1:bx2]) < 11.0:
                continue

        raw.append((cx, cy, h))

    return [
        (cx1, cy1, h1) for (cx1, cy1, h1) in raw
        if not any(bx1 <= cx1 <= bx2 and by1 <= cy1 <= by2 for (bx1, by1, bx2, by2) in big_zones)
    ]

class HighSpeedTracker:
    def __init__(self):
        self.active = False
        self.thread = None
        self.lock = threading.Lock()
        self.cfg = {
            "fov": 180, "strength": 95, "scan_rate": 240, "min_area": 6,
            "target_mode": "قفل واحد مغلق", "body_part": "على العلامة مباشرة",
            "auto_aim": True, "mouse_monitor": True
        }
        self.status = ("متوقف", "قفل الجلسة المغلق جاهز.", "موقع الماوس: — | المسافة: —")

    def sync_config(self, app):
        with self.lock:
            self.cfg["fov"] = min(app.fov.get(), 450)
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
        last_ui, locked_target, miss_frames = 0.0, None, 0
        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0
        session_locked = False
        session_finished = False  # يغلق السكربت تماماً بعد موت الهدف حتى تفك زر التصويب

        with mss.mss() as sct:
            while self.active:
                t0 = time.perf_counter()
                with self.lock:
                    cfg = self.cfg.copy()

                r = cfg["fov"]
                left, top = max(0, CX - r), max(0, CY - r)
                fov_w, fov_h = min(SW - left, r * 2), min(SH - top, r * 2)
                mon = {"left": left, "top": top, "width": fov_w, "height": fov_h}

                frame = np.ascontiguousarray(np.asarray(sct.grab(mon))[:, :, :3])
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

                markers = find_human_markers(frame, hsv, cfg["min_area"], top, fov_w, fov_h)
                right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0
                left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0
                aim_active = (right_click or left_click)

                if not aim_active:
                    locked_target, smooth_x, smooth_y = None, None, None
                    prev_dx, prev_dy, rem_x, rem_y = 0.0, 0.0, 0.0, 0.0
                    miss_frames, session_locked, session_finished = 0, False, False

                if markers and aim_active and not session_finished:
                    part = cfg["body_part"]
                    base_drop = BODY_DROP_PIXELS.get(part, 0)
                    candidates = [
                        (left + mx, top + my + (base_drop * max(0.40, min(1.25, h / 12.0)) if base_drop > 0 else 0.0))
                        for (mx, my, h) in markers
                    ]

                    target_found = False
                    if not session_locked:
                        best_ax, best_ay = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))
                        locked_target = (best_ax, best_ay)
                        session_locked = True
                        target_found = True
                    elif locked_target is not None:
                        best_ax, best_ay = min(candidates, key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]))
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) <= 18:
                            target_found = True

                    if target_found:
                        locked_target, miss_frames = (best_ax, best_ay), 0
                        smooth_x = best_ax if smooth_x is None else (0.72 * best_ax) + (0.28 * smooth_x)
                        smooth_y = best_ay if smooth_y is None else (0.72 * best_ay) + (0.28 * smooth_y)

                        dx, dy = smooth_x - CX, smooth_y - CY
                        dist = math.hypot(dx, dy)
                        deriv_x, deriv_y = dx - prev_dx, dy - prev_dy
                        prev_dx, prev_dy = dx, dy

                        dz_x = 3.5 if left_click else 2.2
                        dz_y = 7.0 if left_click else 4.2

                        if cfg["auto_aim"] and (abs(dx) > dz_x or abs(dy) > dz_y):
                            s = max(0.05, min(1.0, cfg["strength"] / 100.0))

                            if abs(dx) > dz_x:
                                brake_x = min(1.0, abs(dx) / 16.0)
                                kp_x = (s * 0.56) * (0.55 + 0.45 * brake_x)
                                damp_x = 0.25 if left_click else 0.16
                                move_x = (dx * kp_x) - (deriv_x * damp_x)
                                if left_click and move_x > 0:
                                    move_x *= 0.65
                            else:
                                move_x, rem_x = 0.0, 0.0

                            if abs(dy) > dz_y:
                                kp_y = (s * 0.30) * (0.50 + 0.50 * min(1.0, abs(dy) / 20.0))
                                move_y = (dy * kp_y) - (deriv_y * 0.16)
                                if move_y > 0:
                                    move_y = min(2.0 if left_click else 3.5, move_y)
                            else:
                                move_y, rem_y = 0.0, 0.0

                            rem_x += move_x
                            rem_y += move_y
                            step_x, step_y = int(rem_x), int(rem_y)
                            rem_x -= step_x
                            rem_y -= step_y

                            max_x = max(10, int(10 + (s * 35)))
                            max_y = 1 if left_click else 4
                            move_mouse_sendinput(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))
                        else:
                            rem_x, rem_y = 0.0, 0.0

                        if t0 - last_ui >= 0.12:
                            mp = get_mouse_position()
                            mt = f"موقع الماوس: {mp} | المسافة: {int(dist)}px" if (mp and cfg["mouse_monitor"]) else "—"
                            with self.lock:
                                self.status = (f"قفل مغلق ({len(markers)}) ➔ [{part}]", f"العلامة: ({int(best_ax)}, {int(best_ay)})", mt)
                            last_ui = t0
                    else:
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        miss_frames += 1
                        if miss_frames > 5:
                            session_finished = True; locked_target = None
                            locked_target = None
                else:
                    rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                    if session_locked and not session_finished:
                        miss_frames += 1
                        if miss_frames > 5:
                            session_finished = True; locked_target = None
                            locked_target = None
                    if t0 - last_ui >= 0.15:
                        mp = get_mouse_position()
                        mt = f"موقع الماوس: {mp}" if (mp and cfg["mouse_monitor"]) else "—"
                        with self.lock:
                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%)...", f"نطاق البحث: {r}px | قفل الجلسة المغلق", mt)
                        last_ui = t0

                sleep_t = (1.0 / max(10, min(240, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0.001:
                    time.sleep(sleep_t)

class HighSpeedTracker:
    def __init__(self):
        self.active = False
        self.thread = None
        self.lock = threading.Lock()
        self.cfg = {
            "fov": 180, "strength": 95, "scan_rate": 240, "min_area": 6,
            "target_mode": "قفل واحد مغلق", "body_part": "على العلامة مباشرة",
            "auto_aim": True, "mouse_monitor": True
        }
        self.status = ("متوقف", "قفل الجلسة المغلق جاهز.", "موقع الماوس: — | المسافة: —")

    def sync_config(self, app):
        with self.lock:
            self.cfg["fov"] = min(app.fov.get(), 450)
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
        last_ui, locked_target, miss_frames = 0.0, None, 0
        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0
        session_locked = False
        session_finished = False  # يغلق السكربت تماماً بعد موت الهدف حتى تفك زر التصويب

        with mss.mss() as sct:
            while self.active:
                t0 = time.perf_counter()
                with self.lock:
                    cfg = self.cfg.copy()

                r = cfg["fov"]
                left, top = max(0, CX - r), max(0, CY - r)
                fov_w, fov_h = min(SW - left, r * 2), min(SH - top, r * 2)
                mon = {"left": left, "top": top, "width": fov_w, "height": fov_h}

                frame = np.ascontiguousarray(np.asarray(sct.grab(mon))[:, :, :3])
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

                markers = find_human_markers(frame, hsv, cfg["min_area"], top, fov_w, fov_h)
                right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0
                left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0
                aim_active = (right_click or left_click)

                if not aim_active:
                    locked_target, smooth_x, smooth_y = None, None, None
                    prev_dx, prev_dy, rem_x, rem_y = 0.0, 0.0, 0.0, 0.0
                    miss_frames, session_locked, session_finished = 0, False, False

                if markers and aim_active and not session_finished:
                    part = cfg["body_part"]
                    base_drop = BODY_DROP_PIXELS.get(part, 0)
                    candidates = [
                        (left + mx, top + my + (base_drop * max(0.40, min(1.25, h / 12.0)) if base_drop > 0 else 0.0))
                        for (mx, my, h) in markers
                    ]

                    target_found = False
                    if not session_locked:
                        best_ax, best_ay = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))
                        locked_target = (best_ax, best_ay)
                        session_locked = True
                        target_found = True
                    elif locked_target is not None:
                        best_ax, best_ay = min(candidates, key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]))
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) <= 18:
                            target_found = True

                    if target_found:
                        locked_target, miss_frames = (best_ax, best_ay), 0
                        smooth_x = best_ax if smooth_x is None else (0.72 * best_ax) + (0.28 * smooth_x)
                        smooth_y = best_ay if smooth_y is None else (0.72 * best_ay) + (0.28 * smooth_y)

                        dx, dy = smooth_x - CX, smooth_y - CY
                        dist = math.hypot(dx, dy)
                        deriv_x, deriv_y = dx - prev_dx, dy - prev_dy
                        prev_dx, prev_dy = dx, dy

                        dz_x = 3.5 if left_click else 2.2
                        dz_y = 7.0 if left_click else 4.2

                        if cfg["auto_aim"] and (abs(dx) > dz_x or abs(dy) > dz_y):
                            s = max(0.05, min(1.0, cfg["strength"] / 100.0))

                            if abs(dx) > dz_x:
                                brake_x = min(1.0, abs(dx) / 16.0)
                                kp_x = (s * 0.56) * (0.55 + 0.45 * brake_x)
                                damp_x = 0.25 if left_click else 0.16
                                move_x = (dx * kp_x) - (deriv_x * damp_x)
                                if left_click and move_x > 0:
                                    move_x *= 0.65
                            else:
                                move_x, rem_x = 0.0, 0.0

                            if abs(dy) > dz_y:
                                kp_y = (s * 0.30) * (0.50 + 0.50 * min(1.0, abs(dy) / 20.0))
                                move_y = (dy * kp_y) - (deriv_y * 0.16)
                                if move_y > 0:
                                    move_y = min(2.0 if left_click else 3.5, move_y)
                            else:
                                move_y, rem_y = 0.0, 0.0

                            rem_x += move_x
                            rem_y += move_y
                            step_x, step_y = int(rem_x), int(rem_y)
                            rem_x -= step_x
                            rem_y -= step_y

                            max_x = max(10, int(10 + (s * 35)))
                            max_y = 1 if left_click else 4
                            move_mouse_sendinput(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))
                        else:
                            rem_x, rem_y = 0.0, 0.0

                        if t0 - last_ui >= 0.12:
                            mp = get_mouse_position()
                            mt = f"موقع الماوس: {mp} | المسافة: {int(dist)}px" if (mp and cfg["mouse_monitor"]) else "—"
                            with self.lock:
                                self.status = (f"قفل مغلق ({len(markers)}) ➔ [{part}]", f"العلامة: ({int(best_ax)}, {int(best_ay)})", mt)
                            last_ui = t0
                    else:
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        miss_frames += 1
                        if miss_frames > 5:
                            session_finished = True; locked_target = None
                            locked_target = None
                else:
                    rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                    if session_locked and not session_finished:
                        miss_frames += 1
                        if miss_frames > 5:
                            session_finished = True; locked_target = None
                            locked_target = None
                    if t0 - last_ui >= 0.15:
                        mp = get_mouse_position()
                        mt = f"موقع الماوس: {mp}" if (mp and cfg["mouse_monitor"]) else "—"
                        with self.lock:
                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%)...", f"نطاق البحث: {r}px | قفل الجلسة المغلق", mt)
                        last_ui = t0

                sleep_t = (1.0 / max(10, min(240, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0.001:
                    time.sleep(sleep_t)
