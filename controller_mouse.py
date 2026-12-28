import os, time, ctypes, math, threading, cv2, mss
from collections import deque
import numpy as np
import pygame

# ==========================================================
# 1. تهيئة النظام والأولوية العالية
# ==========================================================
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

# ==========================================================
# 2. محرك تحويل الكنترولر إلى ماوس وكيبورد بسرعة عالية
# ==========================================================
KEY_W, KEY_A, KEY_S, KEY_D = 0x57, 0x41, 0x53, 0x44
KEY_SPACE, KEY_SHIFT, KEY_CTRL = 0x20, 0x10, 0x11
KEY_E, KEY_Q, KEY_R, KEY_C = 0x45, 0x51, 0x52, 0x43

MOUSE_MOVE = 0x0001
MOUSE_LEFT_DOWN, MOUSE_LEFT_UP = 0x0002, 0x0004
MOUSE_RIGHT_DOWN, MOUSE_RIGHT_UP = 0x0008, 0x0010

def set_key(hex_key, pressed, state_dict):
    if pressed and not state_dict.get(hex_key, False):
        user32.keybd_event(hex_key, 0, 0, 0)
        state_dict[hex_key] = True
    elif not pressed and state_dict.get(hex_key, False):
        user32.keybd_event(hex_key, 0, 2, 0)
        state_dict[hex_key] = False

def controller_worker():
    pygame.init()
    pygame.joystick.init()

    while pygame.joystick.get_count() == 0:
        print("[الكنترولر] بانتظار توصيل يد التحكم...")
        time.sleep(2)
        pygame.joystick.quit()
        pygame.joystick.init()

    joy = pygame.joystick.Joystick(0)
    joy.init()
    print(f"[الكنترولر] تم التفعيل بنجاح: {joy.get_name()}")

    # === سرعة اللفة (ارفع الرقم لزيادة السرعة أكثر) ===
    mouse_speed = 32.0
    deadzone = 0.12

    key_states = {}
    left_down = False
    right_down = False

    while True:
        pygame.event.pump()

        # العصا اليمنى -> حركة الماوس (اللفة السريعة)
        rx = joy.get_axis(2)
        ry = joy.get_axis(3)
        if abs(rx) > deadzone or abs(ry) > deadzone:
            dx = (rx * abs(rx)) * mouse_speed if abs(rx) > deadzone else 0
            dy = (ry * abs(ry)) * mouse_speed if abs(ry) > deadzone else 0
            user32.mouse_event(MOUSE_MOVE, int(dx), int(dy), 0, 0)

        # العصا اليسرى -> الحركة (W, A, S, D)
        lx = joy.get_axis(0)
        ly = joy.get_axis(1)
        set_key(KEY_W, ly < -0.4, key_states)
        set_key(KEY_S, ly > 0.4, key_states)
        set_key(KEY_A, lx < -0.4, key_states)
        set_key(KEY_D, lx > 0.4, key_states)
        # الأزرار الأساسية
        set_key(KEY_SPACE, joy.get_button(0), key_states) # X -> قفز
        set_key(KEY_C, joy.get_button(1), key_states)     # دائرة -> انحناء
        set_key(KEY_R, joy.get_button(2), key_states)     # مربع -> تعبئة
        set_key(KEY_E, joy.get_button(3), key_states)     # مثلث -> تفاعل

        l1_pressed = joy.get_button(9) if joy.get_numbuttons() > 9 else joy.get_button(4)
        set_key(KEY_Q, l1_pressed, key_states)            # L1 -> Q

        l3_pressed = joy.get_button(7) if joy.get_numbuttons() > 10 else joy.get_button(10)
        set_key(KEY_SHIFT, l3_pressed, key_states)        # L3 -> ركض

        # R1 أو R2 -> كليك يسار (الرمي وإطلاق النار)
        r1_pressed = joy.get_button(10) if joy.get_numbuttons() > 10 else joy.get_button(5)
        r2_pressed = joy.get_axis(5) > 0.2
        if (r1_pressed or r2_pressed) and not left_down:
            user32.mouse_event(MOUSE_LEFT_DOWN, 0, 0, 0, 0)
            left_down = True
        elif not (r1_pressed or r2_pressed) and left_down:
            user32.mouse_event(MOUSE_LEFT_UP, 0, 0, 0, 0)
            left_down = False

        # L2 -> كليك يمين (التصويب وتفعيل تتبع اللون)
        l2_pressed = joy.get_axis(4) > 0.2
        if l2_pressed and not right_down:
            user32.mouse_event(MOUSE_RIGHT_DOWN, 0, 0, 0, 0)
            right_down = True
        elif not l2_pressed and right_down:
            user32.mouse_event(MOUSE_RIGHT_UP, 0, 0, 0, 0)
            right_down = False

        time.sleep(0.004)

# ==========================================================
# 3. محرك تتبع اللون والعزل الهندسي
# ==========================================================
LOWER_TARGET = np.array([138, 105, 115])
UPPER_TARGET = np.array([161, 255, 255])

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

def move_mouse_direct(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix == 0 and iy == 0:
        return
    user32.mouse_event(0x0001, ix, iy, 0, 0)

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

def find_pure_diamond_markers(frame_bgr, hsv, min_area, left_offset, top_offset, fov_w, fov_h):
    mask_hsv = cv2.inRange(hsv, LOWER_TARGET, UPPER_TARGET)
    lab_a = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)[:, :, 1]
    mask_lab = cv2.inRange(lab_a, 162, 255)
    raw_mask = cv2.bitwise_and(mask_hsv, mask_lab)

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
        self.active = True
        # === إعدادات التتبع (عدّلها حسب رغبتك) ===
        self.cfg = {
            "fov": 220,          # نطاق البحث حول المنتصف
            "strength": 100,     # قوة التتبع (1 إلى 100)
            "scan_rate": 240,    # سرعة الفحص في الثانية
            "min_area": 3,
            "body_part": "الصدر", # الخيارات: "على العلامة مباشرة" / "الرأس" / "الرقبة" / "الصدر" / "البطن"
            "auto_aim": True
        }

    def run(self):
        locked_target, fire_ticks, lost_frames, hit_streak = None, 0, 0, 0
        smooth_x, smooth_y, prev_dx, prev_dy, rem_x, rem_y = None, None, 0.0, 0.0, 0.0, 0.0
        prev_tx, prev_ty = None, None

        cam = None
        if HAS_DXCAM:
            try:
                cam = dxcam.create(output_color="BGR")
            except Exception:
                cam = None

        print("[التتبع] المحرك يعمل الآن... اضغط L2 للتصويب والتثبيت.")

        with mss.mss() as sct:
            while self.active:
                t0 = time.perf_counter()
                cfg = self.cfg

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
                    lost_frames, hit_streak = 0, 0
                elif markers:
                    hit_streak += 1
                    lost_frames = 0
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
                        (left + mx, top + my + calc_drop_from_diamond(base_drop, h), h)
                        for (mx, my, h, *_) in markers
                    ]
                    far_offset = 4 if 'رأس' in part or 'راس' in part else (6 if 'رقب' in part else (8 if 'صدر' in part else (10 if 'بطن' in part else (14 if 'رجل' in part or 'أرجل' in part else 0))))
                    candidates = [(x, y - (far_offset + 5 if h <= 8 else (far_offset if h <= 12 else 0)), h) for (x, y, h) in candidates]

                    if locked_target is not None:
                        best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - locked_target[0], p[1] - locked_target[1]))
                        lock_limit = 195 if best_h <= 12 else (300 if best_h <= 22 else 450)
                        if math.hypot(best_ax - locked_target[0], best_ay - locked_target[1]) > lock_limit:
                            best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))
                            prev_tx, prev_ty = None, None
                    else:
                        best_ax, best_ay, best_h = min(candidates, key=lambda p: math.hypot(p[0] - CX, p[1] - CY))

                    vel_x = max(-25.0, min(25.0, (best_ax - prev_tx) if prev_tx is not None else 0.0))
                    vel_y = max(-25.0, min(25.0, (best_ay - prev_ty) if prev_ty is not None else 0.0))
                    prev_tx, prev_ty = best_ax, best_ay
                    locked_target = (best_ax, best_ay)

                    first_lock = (smooth_x is None)
                    alpha = 0.62 if left_click else 0.90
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
                        dz_x = 2.2 if left_click else 0.8
                        dz_y = 2.0 if left_click else 0.8
                        close_factor = 1.0 if dist < 14.0 else 0.35

                        if abs(dx) > dz_x:
                            eff_dx = dx - math.copysign(dz_x, dx)
                            kp_x = (0.64 if left_click else 0.92) * raw_s
                            damp_x = (0.48 if left_click else 0.22) * close_factor
                            move_x = (eff_dx * kp_x) - (deriv_x * damp_x) + (vel_x * 0.35 * raw_s)
                        else:
                            move_x = (vel_x * 0.25 * raw_s)
                            rem_x = 0.0

                        if abs(dy) > dz_y:
                            eff_dy = dy - math.copysign(dz_y, dy)
                            kp_y = (0.65 if left_click else 0.92) * raw_s
                            damp_y = (0.46 if left_click else 0.22) * close_factor
                            move_y = (eff_dy * kp_y) - (deriv_y * damp_y) + (vel_y * 0.30 * raw_s)
                        else:
                            move_y = (vel_y * 0.20 * raw_s)
                            rem_y = 0.0

                        rem_x += move_x
                        rem_y += move_y

                        if left_click and right_click:
                            recoil_comp = min(2.65, 1.05 + (fire_ticks * 0.018)) * raw_s
                            rem_y += recoil_comp

                        step_x, step_y = int(round(rem_x)), int(round(rem_y))
                        rem_x -= step_x
                        rem_y -= step_y

                        max_x = max(6, int((36 if left_click else 80) * raw_s))
                        max_y = max(6, int((34 if left_click else 72) * raw_s))
                        if hit_streak >= 1:
                            move_mouse_direct(max(-max_x, min(max_x, step_x)), max(-max_y, min(max_y, step_y)))
                else:
                    lost_frames += 1
                    if lost_frames > 15:
                        locked_target, smooth_x, smooth_y = None, None, None
                        rem_x, rem_y, prev_dx, prev_dy = 0.0, 0.0, 0.0, 0.0
                        prev_tx, prev_ty = None, None
                        hit_streak = 0

                sleep_t = (1.0 / max(10, min(360, cfg["scan_rate"]))) - (time.perf_counter() - t0)
                if sleep_t > 0:
                    time.sleep(sleep_t)

if __name__ == "__main__":
    threading.Thread(target=controller_worker, daemon=True).start()
    tracker = HighSpeedTracker()
    tracker.run()