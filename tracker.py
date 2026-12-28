import os, time, ctypes, math, threading, cv2, mss

from collections import deque

import numpy as np

try:

    import vgamepad as vg

    VPAD = None

except Exception:

    VPAD = None

class XINPUT_GAMEPAD(ctypes.Structure):

    _fields_ = [("wButtons", ctypes.c_ushort), ("bLeftTrigger", ctypes.c_ubyte), ("bRightTrigger", ctypes.c_ubyte),

                ("sThumbLX", ctypes.c_short), ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]

class XINPUT_STATE(ctypes.Structure):

    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", XINPUT_GAMEPAD)]

try:

    xinput = ctypes.windll.xinput1_4

except Exception:

    xinput = ctypes.windll.xinput9_1_0

def read_active_xinput():

    if xinput is None:

        return None

    st = XINPUT_STATE()

    best_st = None

    for i in range(4):

        if xinput.XInputGetState(i, ctypes.byref(st)) == 0:

            if best_st is None or st.Gamepad.bLeftTrigger > 0 or st.Gamepad.bRightTrigger > 0 or st.Gamepad.wButtons != 0 or abs(st.Gamepad.sThumbLX) > 3000 or abs(st.Gamepad.sThumbRX) > 3000:

                best_st = XINPUT_STATE()

                ctypes.memmove(ctypes.byref(best_st), ctypes.byref(st), ctypes.sizeof(st))

    return best_st.Gamepad if best_st else None

def sync_vpad_loop():

    while True:

        if VPAD is not None:

            gp = read_active_xinput()

            if gp is not None:

                lx = gp.sThumbLX / 32767.0 if abs(gp.sThumbLX) > 2500 else 0.0

                ly = gp.sThumbLY / 32767.0 if abs(gp.sThumbLY) > 2500 else 0.0

                VPAD.left_joystick_float(x_value_float=max(-1.0, min(1.0, lx)), y_value_float=max(-1.0, min(1.0, ly)))

                VPAD.left_trigger_float(value_float=1.0 if (gp.wButtons & 0x0100) else (gp.bLeftTrigger / 255.0))

                VPAD.right_trigger_float(value_float=1.0 if (gp.wButtons & 0x0200) else (gp.bRightTrigger / 255.0))

                for mask in [0x1000, 0x2000, 0x4000, 0x8000, 0x0010, 0x0020, 0x0040, 0x0080, 0x0100, 0x0200, 0x0001, 0x0002, 0x0004, 0x0008]:

                    VPAD.press_button(button=mask) if (gp.wButtons & mask) else VPAD.release_button(button=mask)

                VPAD.update()

        time.sleep(0.004)

#threading.Thread(target=sync_vpad_loop, daemon=True).start()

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

# عزل اللون البنفسجي/الماجنتا المشبع فقط

LOWER_TARGET = np.array([140, 88, 86])

UPPER_TARGET = np.array([160, 255, 255])

BODY_DROP_PIXELS = {

    "على العلامة مباشرة": 0, "الرأس": 16, "الرقبة": 26,

    "الصدر": 40, "البطن": 58, "الأرجل": 82,

}

SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

CX, CY = SW // 2, SH // 2

h_history = deque(maxlen=5)

def calc_drop_from_diamond(base_drop, raw_h, h_points=(7.0, 11.0, 15.0, 20.0)):

    if base_drop <= 0:

        return 0.0

    raw_h = float(raw_h)

    if h_history and abs(raw_h - h_history[-1]) > 4.5:

        h_history.clear()

    h_history.append(raw_h)

    smooth_h = max(3.5, min(22.0, sum(h_history) / len(h_history)))

    ratio = base_drop / 14.0

    drop = smooth_h * ratio

    if (h_history[-1] if h_history else 14.0) <= 10.5:

        drop = min(drop, smooth_h * 4.4)

    return drop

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

    if abs_y < 115 or abs_y > (SH - 130):

        return True

    if (CX - 280) <= abs_x <= SW and (CY + 35) <= abs_y <= SH:

        return True

    if abs_x < (CX - 240) and (CY - 60) <= abs_y <= SH:

        return True

    return False

def _build_ideal_diamond():

    img = np.zeros((20, 20), dtype=np.uint8)

    pts = np.array([[10, 0], [19, 10], [10, 19], [0, 10]], dtype=np.int32)

    cv2.fillPoly(img, [pts], 255)

    cnts, _ = cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    return cnts[0]

IDEAL_DIAMOND_CNT = _build_ideal_diamond()

def is_flag_or_noise(hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):
    if w > 30 or h > 30: return True
    if not (0.70 <= (w / max(1.0, float(h))) <= 1.45): return True
    pad = max(8, int(w * 1.2))
    y1, y2 = max(0, y - pad), min(fov_h, y + h + pad)
    x1, x2 = max(0, x - pad), min(fov_w, x + w + pad)
    ring_area = max(1, (y2 - y1) * (x2 - x1) - (w * h))
    ring_hits = int(cv2.countNonZero(raw_mask[y1:y2, x1:x2]) - cv2.countNonZero(raw_mask[y:y+h, x:x+w]))
    if (ring_hits / float(ring_area)) > 0.08: return True
    return False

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

def ai_verify_enemy_marker(frame_bgr, hsv, raw_mask, c, x, y, w, h, fov_w, fov_h):
    return True

def find_pure_diamond_markers(frame_bgr, hsv, min_area, left_offset, top_offset, fov_w, fov_h):
    pass
    if ((user32.GetAsyncKeyState(0x78) & 1) != 0) or ((user32.GetAsyncKeyState(0x77) & 1) != 0):
        os.makedirs(WALL_DIR, exist_ok=True)
        ch, cw = frame_bgr.shape[:2]
        crop = frame_bgr[max(0, ch//2-45):min(ch, ch//2+45), max(0, cw//2-45):min(cw, cw//2+45)]
        if crop.size > 0:
            cv2.imwrite(os.path.join(WALL_DIR, f'wall_{int(time.time()*1000)}.png'), crop)
            reload_blocked_walls()
            try: import winsound; winsound.Beep(1200, 150)
            except Exception: pass
    if ((user32.GetAsyncKeyState(0x78) & 1) != 0) or ((user32.GetAsyncKeyState(0x77) & 1) != 0):
        os.makedirs(WALL_DIR, exist_ok=True)
        ch, cw = frame_bgr.shape[:2]
        crop = frame_bgr[max(0, ch//2-45):min(ch, ch//2+45), max(0, cw//2-45):min(cw, cw//2+45)]
        if crop.size > 0:
            cv2.imwrite(os.path.join(WALL_DIR, f'wall_{int(time.time()*1000)}.png'), crop)
            reload_blocked_walls()
            try: import winsound; winsound.Beep(1200, 150)
            except Exception: pass
    pass
    if ((user32.GetAsyncKeyState(0x78) & 1) != 0) or ((user32.GetAsyncKeyState(0x77) & 1) != 0):
        os.makedirs(WALL_DIR, exist_ok=True)
        ch, cw = frame_bgr.shape[:2]
        crop = frame_bgr[max(0, ch//2-45):min(ch, ch//2+45), max(0, cw//2-45):min(cw, cw//2+45)]
        if crop.size > 0:
            cv2.imwrite(os.path.join(WALL_DIR, f'wall_{int(time.time()*1000)}.png'), crop)
            reload_blocked_walls()
            try: import winsound; winsound.Beep(1200, 150)
            except Exception: pass
    if ((user32.GetAsyncKeyState(0x78) & 1) != 0) or ((user32.GetAsyncKeyState(0x77) & 1) != 0):
        os.makedirs(WALL_DIR, exist_ok=True)
        ch, cw = frame_bgr.shape[:2]
        crop = frame_bgr[max(0, ch//2-45):min(ch, ch//2+45), max(0, cw//2-45):min(cw, cw//2+45)]
        if crop.size > 0:
            cv2.imwrite(os.path.join(WALL_DIR, f'wall_{int(time.time()*1000)}.png'), crop)
            reload_blocked_walls()
            try: import winsound; winsound.Beep(1200, 150)
            except Exception: pass

    if (user32.GetAsyncKeyState(0x78) & 1) != 0:
        os.makedirs(WALL_DIR, exist_ok=True)
        ch, cw = frame_bgr.shape[:2]
        crop = frame_bgr[max(0, ch//2-45):min(ch, ch//2+45), max(0, cw//2-45):min(cw, cw//2+45)]
        if crop.size > 0:
            cv2.imwrite(os.path.join(WALL_DIR, f'wall_{int(time.time()*1000)}.png'), crop)
            reload_blocked_walls()
            try: import winsound; winsound.Beep(1000, 120)
            except Exception: pass
            try: import winsound; winsound.Beep(1000, 120)
            except Exception: pass
    pass
    mask_hsv = cv2.inRange(hsv, LOWER_TARGET, UPPER_TARGET)

    lab_a = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)[:, :, 1]

    mask_lab = cv2.inRange(lab_a, 132, 255)

    b_ch, g_ch, r_ch = cv2.split(frame_bgr)
    bl_red1 = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([10, 255, 255]))
    bl_red2 = cv2.inRange(hsv, np.array([165, 0, 0]), np.array([179, 255, 255]))
    bl_yel_grn_blu_dp = cv2.inRange(hsv, np.array([10, 0, 0]), np.array([140, 255, 255]))
    bl_black = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([179, 255, 65]))
    color_blacklist = cv2.bitwise_or(cv2.bitwise_or(bl_red1, bl_red2), cv2.bitwise_or(bl_yel_grn_blu_dp, bl_black))
    pure_tracker_only = ((r_ch.astype(np.int16) >= 115) & (b_ch.astype(np.int16) >= 85) & (r_ch.astype(np.int16) >= (b_ch.astype(np.int16) - 12)) & (g_ch.astype(np.int16) <= 75)).astype(np.uint8) * 255
    b_f = b_ch.astype(np.float32); g_f = g_ch.astype(np.float32); r_f = r_ch.astype(np.float32)
    bl_yellow_all = cv2.inRange(hsv, np.array([15, 0, 0]), np.array([45, 255, 255]))
    bl_yellow_bgr = (g_f >= (b_f - 14.0)).astype(np.uint8) * 255
    color_blacklist = cv2.bitwise_or(color_blacklist, cv2.bitwise_or(bl_yellow_all, bl_yellow_bgr))
    bl_blue_all = cv2.inRange(hsv, np.array([85, 0, 0]), np.array([147, 255, 255]))
    bl_blue_bgr = ((b_f > (r_f + 2.0)) | ((b_f > (g_f + 18.0)) & (r_f < (b_f * 0.90)))).astype(np.uint8) * 255
    color_blacklist = cv2.bitwise_or(color_blacklist, cv2.bitwise_or(bl_blue_all, bl_blue_bgr))
    bl_hex7_exact = ((g_f >= (r_f - 10.0)) | (g_f >= (b_f - 10.0)) | (b_f > (r_f + 2.0))).astype(np.uint8) * 255
    color_blacklist = cv2.bitwise_or(color_blacklist, bl_hex7_exact)
    raw_mask = cv2.bitwise_and(cv2.bitwise_and(mask_hsv, mask_lab), cv2.bitwise_and(cv2.bitwise_not(color_blacklist), pure_tracker_only))
    wall_red1 = cv2.inRange(hsv, np.array([0, 75, 70]), np.array([26, 255, 255]))
    wall_red2 = cv2.inRange(hsv, np.array([130, 60, 70]), np.array([179, 255, 255]))
    wall_paint = cv2.bitwise_or(wall_red1, wall_red2)

    cnts, hierarchy = cv2.findContours(raw_mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)

    if not cnts or hierarchy is None:

        return []

    markers = []

    hier = hierarchy[0]

    min_a = max(3, min(min_area, 8))

    for i, c in enumerate(cnts):

        if hier[i][2] != -1 or hier[i][3] != -1:

            continue

        area = cv2.contourArea(c)

        x, y, w, h = cv2.boundingRect(c)
        if not ai_verify_enemy_marker(frame_bgr, hsv, raw_mask, c, x, y, w, h, fov_w, fov_h): continue
        if not ai_verify_enemy_marker(frame_bgr, hsv, raw_mask, c, x, y, w, h, fov_w, fov_h): continue

        if area < min_a or w < 4 or h < 4 or w > 20 or h > 20 or area > 280:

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

        if w > 36 or h > 36 or not (0.65 <= (w / max(1.0, float(h))) <= 1.55): continue
        if w >= 6 and cv2.matchShapes(c, IDEAL_DIAMOND_CNT, cv2.CONTOURS_MATCH_I1, 0.0) > 0.28:

            continue

        if (w > h * 1.18) or is_flag_or_noise(hsv, raw_mask, x, y, w, h, area, left_offset, top_offset, fov_w, fov_h):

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

            "fov": 220, "strength": 100, "scan_rate": 240, "min_area": 3,

            "target_mode": "قفل واحد مغلق", "body_part": "على العلامة مباشرة",

            "auto_aim": True, "mouse_monitor": True, "target_game": "ALL"

        }

        self.status = ("متوقف", "محرك العزل الهندسي + التتبع التنبؤي جاهز.", "موقع الماوس: — | المسافة: —")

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

            self.cfg["recoil"] = app.recoil_enabled.get()

    def start(self):

        if not self.active:

            self.active = True

            self.thread = threading.Thread(target=self._run, daemon=True)

            self.thread.start()

    def stop(self):

        self.active = False

    def _run(self):

        cam = None

        if HAS_DXCAM:

            try:

                cam = dxcam.create(output_color="BGR")

            except Exception:

                cam = None

        last_ui, locked_target, fire_ticks, lost_frames = 0.0, None, 0, 0

        hit_streak = 0

        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0

        prev_tx, prev_ty = None, None

        with mss.mss() as sct:

            while self.active:

                t0 = time.perf_counter()

                with self.lock:

                    cfg = self.cfg.copy()

                # قفل التتبع على اللعبة المحددة فقط (MW3 أو MW4)

                target_game = cfg.get("target_game", "ALL")

                if target_game != "ALL":

                    hwnd = user32.GetForegroundWindow()

                    length = user32.GetWindowTextLengthW(hwnd)

                    buff = ctypes.create_unicode_buffer(length + 1)

                    user32.GetWindowTextW(hwnd, buff, length + 1)

                    title = buff.value.lower()

                    if target_game == "MW3":

                        is_match = ("modern warfare iii" in title) or ("modern warfare 3" in title) or ("모던 워페어 iii" in title)

                    elif target_game == "MW4":

                        is_match = (("modern warfare iii" not in title) and ("modern warfare 3" not in title)) and (

                            ("modern warfare iv" in title) or ("modern warfare 4" in title) or ("call of duty" in title) or ("콜 오브 듀티" in title)

                        )

                    else:

                        is_match = True

                    if not is_match:

                        if t0 - last_ui >= 0.35:

                            with self.lock:

                                self.status = (f"في انتظار فتح {target_game}...", "النافذة الحالية ليست اللعبة المحددة", "—")

                            last_ui = t0

                        time.sleep(0.1)

                        continue

                res_scale = max(1.0, SH / 1080.0)
                r = int(cfg["fov"] * 1.08 * res_scale)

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

                eff_min_area = max(2, int(cfg["min_area"] * 0.7))
                markers = find_pure_diamond_markers(frame, hsv, eff_min_area, left, top, fov_w, fov_h)

                gp_now = read_active_xinput()

                pad_aim = bool(gp_now and (gp_now.bLeftTrigger > 40 or (gp_now.wButtons & 0x0100)))

                pad_fire = bool(gp_now and (gp_now.bRightTrigger > 40 or (gp_now.wButtons & 0x0200)))

                right_click = pad_aim or (user32.GetAsyncKeyState(0x02) & 0x8000) != 0

                left_click = pad_fire or (user32.GetAsyncKeyState(0x01) & 0x8000) != 0

                if left_click and right_click and cfg.get("recoil", True):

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

                if markers and right_click:

                    lost_frames = 0

                    hit_streak += 1

                    part = str(cfg["body_part"])

                    if "رأس" in part or "راس" in part:

                        base_drop = 19

                    elif "رقب" in part:

                        base_drop = 27

                    elif "صدر" in part:

                        base_drop = 40

                    elif "بطن" in part:

                        base_drop = 55

                    elif "رجل" in part or "أرجل" in part:

                        base_drop = 75

                    else:

                        base_drop = 0

                    candidates = [

                        (

                            left + mx,

                            top + my + calc_drop_from_diamond((40 if "بطن" in part and h <= 15 else base_drop), h),

                            h

                        )

                        for (mx, my, h, *_) in markers

                    ]

                    far_offset = 4 if "رأس" in part or "راس" in part else (6 if "رقب" in part else (8 if "صدر" in part else (10 if "بطن" in part else (14 if "رجل" in part or "أرجل" in part else 0))))

                    candidates = [(x, y - (far_offset if h <= 10 else 0), h) for (x, y, h) in candidates if (locked_target is not None or math.hypot(x - CX, y - CY) <= 120)]
                    if not candidates: continue

                    if locked_target is not None:

                        best_ax, best_ay, best_h = min(

                            candidates,

                            key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]),

                        )

                        lock_limit = 38 if best_h <= 12 else (110 if best_h <= 22 else 240)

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

                    alpha = 0.42 if left_click else 0.90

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

                        dz_x = 0.8 if left_click else 0.5

                        dz_y = 0.8 if left_click else 0.5

                        if abs(dx) > dz_x:

                            eff_dx = dx - math.copysign(dz_x, dx)

                            kp_x = (0.68 if left_click else 0.82) * raw_s * res_scale
                            if (h_history[-1] if h_history else 14.0) <= 10.5: kp_x *= 1.65

                            damp_x = 0.32 if left_click else 0.20

                            move_x = (eff_dx * kp_x) - (deriv_x * damp_x)

                        else:

                            move_x, rem_x = 0.0, 0.0

                        if abs(dy) > dz_y:

                            eff_dy = dy - math.copysign(dz_y, dy)

                            kp_y = (0.72 if left_click else 0.85) * raw_s * res_scale
                            if (h_history[-1] if h_history else 14.0) <= 10.5: kp_y *= 1.65

                            damp_y = 0.32 if left_click else 0.20

                            move_y = (eff_dy * kp_y) - (deriv_y * damp_y)

                        else:

                            move_y, rem_y = 0.0, 0.0

                        if (prev_dx * dx) < 0:

                            rem_x = 0.0

                        if (prev_dy * dy) < 0:

                            rem_y = 0.0

                        rem_x += move_x

                        rem_y += move_y

                        if left_click and right_click and cfg.get("recoil", True) and dy >= -4.5:

                            rem_y += min(3.40, 1.85 + (fire_ticks * 0.022)) * raw_s * res_scale

                        step_x, step_y = int(round(rem_x)), int(round(rem_y))

                        rem_x -= step_x

                        rem_y -= step_y

                        max_x = max(8, int((48 if left_click else 68) * raw_s))

                        max_y = max(8, int((46 if left_click else 64) * raw_s))

                        if hit_streak >= 1:

                            move_mouse_direct(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))

                    if t0 - last_ui >= 0.12:

                        mp = get_mouse_position()

                        mt = f"موقع الماوس: {mp} | المسافة: {int(dist)}px" if (mp and cfg["mouse_monitor"]) else "—"

                        with self.lock:

                            self.status = (f"[عزل+تنبؤ] مثبت على الشخص ({len(markers)})", f"الهدف: ({int(best_ax)}, {int(best_ay)})", mt)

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

                        mt = f"موقع الماوس: {mp}" if (mp and cfg["mouse_monitor"]) else "—"

                        with self.lock:

                            self.status = (f"مسح المعين (القوة {int(cfg['strength'])}%)...", f"نطاق البحث: {r}px | جاهز للتثبيت", mt)

                        last_ui = t0

                sleep_t = (1.0 / max(10, min(360, cfg["scan_rate"]))) - (time.perf_counter() - t0)

                if sleep_t > 0:

                    time.sleep(sleep_t)













































































