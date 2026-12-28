import re
import os
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
import sys, json, time, ctypes, threading, subprocess
from ctypes import wintypes

try:
    import pygame
except ImportError:
    pygame = None

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0001, 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
KEYEVENTF_SCANCODE, KEYEVENTF_KEYUP = 0x0008, 0x0002

VK_MAP = {
    "Space": 0x20, "Shift": 0x10, "Ctrl": 0x11, "Alt": 0x12, "Tab": 0x09, "Esc": 0x1B,
    "C": 0x43, "R": 0x52, "E": 0x45, "F": 0x46, "G": 0x47, "Q": 0x51, "V": 0x56,
    "X": 0x58, "Z": 0x5A, "B": 0x42, "M": 0x4D, "1": 0x31, "2": 0x32, "3": 0x33, "4": 0x34
}

DEFAULT_BINDS = {
    "btn_x": "Space", "btn_o": "C", "btn_sq": "R", "btn_tri": "1",
    "btn_l1": "Q", "btn_r1": "E", "btn_l3": "Shift", "btn_r3": "V",
    "dpad_up": "3", "dpad_down": "4", "dpad_left": "B", "dpad_right": "G"
}

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTunion)]

def send_mouse_move(dx, dy):
    extra = ctypes.c_ulong(0)
    ii_ = _INPUTunion()
    ii_.mi = MOUSEINPUT(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, ctypes.pointer(extra))
    x = INPUT(INPUT_MOUSE, ii_)
    ctypes.windll.user32.SendInput(1, ctypes.byref(x), ctypes.sizeof(x))

def send_mouse_btn(flag):
    extra = ctypes.c_ulong(0)
    ii_ = _INPUTunion()
    ii_.mi = MOUSEINPUT(0, 0, 0, flag, 0, ctypes.pointer(extra))
    x = INPUT(INPUT_MOUSE, ii_)
    ctypes.windll.user32.SendInput(1, ctypes.byref(x), ctypes.sizeof(x))

def send_key_scan(vk, down=True):
    extra = ctypes.c_ulong(0)
    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP)
    ii_ = _INPUTunion()
    ii_.ki = KEYBDINPUT(0, scan, flags, 0, ctypes.pointer(extra))
    x = INPUT(INPUT_KEYBOARD, ii_)
    ctypes.windll.user32.SendInput(1, ctypes.byref(x), ctypes.sizeof(x))

class AutoHidCloak:
    def __init__(self):
        self.cli = next((p for p in [
            r"C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe",
            r"C:\Program Files\Nefarius Software Solutions\HidHide\HidHideCLI.exe"
        ] if os.path.exists(p)), None)

    def _run_cmd(self, cmd_list):
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            return subprocess.run(cmd_list, capture_output=True, text=True, startupinfo=si, timeout=4).stdout or ""
        except Exception:
            return ""

    def _clean_conflicts(self):
        for proc in ("DS4Windows.exe", "reWASD.exe", "InputMapper.exe", "JoyToKey.exe"):
            self._run_cmd(["taskkill", "/F", "/IM", proc, "/T"])

    def enable_cloak(self):
        self._clean_conflicts()
        if not self.cli:
            return
        self._run_cmd([self.cli, "--cloak-off"])
        self._run_cmd([self.cli, "--app-reg", sys.executable])
        hid_ids, _ = [], []
        for h in hid_ids:
            self._run_cmd([self.cli, "--dev-hide", h])
        self._run_cmd([self.cli, "--cloak-on"])

    def disable_cloak(self):
        if not self.cli:
            return
        pass

class ControllerBridge:
    def __init__(self, tracker):
        self.tracker = tracker
        self.mode = "mouse"
        self.vpad = None
        self.enabled = False
        self.sens = 17.0
        self.deadzone = 0.08
        self.binds = dict(DEFAULT_BINDS)
        self.cfg_file = "ctrl_binds.json"
        self.load_cfg()
        self.status_text = "Controller: Off"
        self._stop = False
        self._thread = None
        self.l2_pressed = False
        self.r2_pressed = False
        self._keys_down = set()
        self.cloak = AutoHidCloak()

    def load_cfg(self):
        if os.path.exists(self.cfg_file):
            try:
                d = json.load(open(self.cfg_file, "r", encoding="utf-8"))
                self.sens = float(d.get("sens", self.sens))
                self.deadzone = float(d.get("deadzone", self.deadzone))
                if isinstance(d.get("binds"), dict): self.binds.update(d["binds"])
            except Exception: pass

    def save_cfg(self):
        try: json.dump({"sens": self.sens, "deadzone": self.deadzone, "binds": self.binds}, open(self.cfg_file, "w", encoding="utf-8"), indent=2)
        except Exception: pass

    def set_mode(self, new_mode):
        self._release_all()
        if new_mode == "controller":
            if vg is not None and self.vpad is None:
                try:
                    self.vpad = vg.VDS4Gamepad()
                except Exception:
                    self.vpad = None
            self.mode = "controller"
        else:
            if self.vpad is not None:
                try:
                    self.vpad.reset()
                    self.vpad.update()
                    del self.vpad
                except Exception:
                    pass
                self.vpad = None
            self.mode = "mouse"
            self.cloak.enable_cloak()

    def start(self):
        if self.enabled: return
        self.enabled = True
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.enabled = False
        self._stop = True
        self._release_all()
        threading.Thread(target=self.cloak.disable_cloak, daemon=True).start()
        self.status_text = "Controller: Off"

    def _key_state(self, vk, down):
        if not vk: return
        if down and vk not in self._keys_down: send_key_scan(vk, True); self._keys_down.add(vk)
        elif not down and vk in self._keys_down: send_key_scan(vk, False); self._keys_down.discard(vk)

    def _release_all(self):
        for vk in list(self._keys_down): send_key_scan(vk, False)
        self._keys_down.clear()
        if self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTUP); self.l2_pressed = False
        if self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTUP); self.r2_pressed = False

    def _apply_dz(self, val):
        if abs(val) < self.deadzone: return 0.0
        sign = 1.0 if val > 0 else -1.0
        return sign * ((abs(val) - self.deadzone) / max(0.01, 1.0 - self.deadzone))

    def _loop(self):
        if pygame is None: self.enabled = False; return
        try: pygame.joystick.quit()
        except Exception: pass
        self.cloak.enable_cloak()
        time.sleep(1.5)
        os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
        pygame.display.init()
        pygame.joystick.init()
        joy = None
        rem_x, rem_y = 0.0, 0.0
        while not self._stop:
            try:
                pygame.event.pump()
                if joy is None or not joy.get_init():
                    pygame.joystick.quit()
                    pygame.joystick.init()
                    if pygame.joystick.get_count() > 0: joy = pygame.joystick.Joystick(0); joy.init()
                    else: time.sleep(0.4); continue
                na, nb, nh = joy.get_numaxes(), joy.get_numbuttons(), joy.get_numhats()
                lx = self._apply_dz(joy.get_axis(0) if na > 0 else 0.0)
                ly = self._apply_dz(joy.get_axis(1) if na > 1 else 0.0)
                rx = self._apply_dz(joy.get_axis(2) if na > 2 else 0.0)
                ry = self._apply_dz(joy.get_axis(3) if na > 3 else 0.0)
                l2 = max(((joy.get_axis(4)+1.0)/2.0) if na > 4 else 0.0, 1.0 if (nb > 6 and joy.get_button(6)) else 0.0)
                r2 = max(((joy.get_axis(5)+1.0)/2.0) if na > 5 else 0.0, 1.0 if (nb > 7 and joy.get_button(7)) else 0.0)
                ads, fire = l2 > 0.25, r2 > 0.25
                self._key_state(0x57, ly < -0.35); self._key_state(0x53, ly > 0.35)
                self._key_state(0x41, lx < -0.35); self._key_state(0x44, lx > 0.35)
                b = lambda idx: bool(joy.get_button(idx)) if nb > idx else False
                self._key_state(VK_MAP.get(self.binds["btn_x"]), b(0))
                self._key_state(VK_MAP.get(self.binds["btn_o"]), b(1))
                self._key_state(VK_MAP.get(self.binds["btn_sq"]), b(2))
                self._key_state(VK_MAP.get(self.binds["btn_tri"]), b(3))
                self._key_state(VK_MAP.get(self.binds["btn_l1"]), b(4) or b(9))
                self._key_state(VK_MAP.get(self.binds["btn_r1"]), b(5) or b(10))
                self._key_state(VK_MAP.get(self.binds["btn_l3"]), b(8) or b(7))
                self._key_state(VK_MAP.get(self.binds["btn_r3"]), b(9) or b(8))
                hx, hy = joy.get_hat(0) if nh > 0 else (0, 0)
                self._key_state(VK_MAP.get(self.binds["dpad_up"]), hy == 1 or b(11))
                self._key_state(VK_MAP.get(self.binds["dpad_down"]), hy == -1 or b(12))
                self._key_state(VK_MAP.get(self.binds["dpad_left"]), hx == -1 or b(13))
                self._key_state(VK_MAP.get(self.binds["dpad_right"]), hx == 1 or b(14))
                if ads and not self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTDOWN); self.l2_pressed = True
                elif not ads and self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTUP); self.l2_pressed = False
                if fire and not self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTDOWN); self.r2_pressed = True
                elif not fire and self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTUP); self.r2_pressed = False
                if rx != 0.0 or ry != 0.0:
                    rem_x += rx * self.sens; rem_y += ry * self.sens
                    mx, my = int(rem_x), int(rem_y)
                    if mx != 0 or my != 0: rem_x -= mx; rem_y -= my; send_mouse_move(mx, my)
                time.sleep(0.008)
            except Exception: joy = None; time.sleep(0.3)
        self._release_all()
class ControllerBridge:
    def __init__(self, tracker):
        self.tracker = tracker
        self.mode = "mouse"
        self.vpad = None
        self.enabled = False
        self.connected = False
        self.sens = 17.0
        self.deadzone = 0.08
        self.binds = dict(DEFAULT_BINDS)
        self.cfg_file = "ctrl_binds.json"
        self.load_cfg()
        self._stop = False
        self._thread = None
        self.l2_pressed = False
        self.r2_pressed = False
        self._keys_down = set()
        self.cloak = AutoHidCloak()

    def load_cfg(self):
        if os.path.exists(self.cfg_file):
            try:
                d = json.load(open(self.cfg_file, "r", encoding="utf-8"))
                self.sens = float(d.get("sens", self.sens))
                self.deadzone = float(d.get("deadzone", self.deadzone))
                if isinstance(d.get("binds"), dict): self.binds.update(d["binds"])
            except Exception: pass

    def save_cfg(self):
        try: json.dump({"sens": self.sens, "deadzone": self.deadzone, "binds": self.binds}, open(self.cfg_file, "w", encoding="utf-8"), indent=2)
        except Exception: pass

    def set_mode(self, new_mode):
        self._release_all()
        if new_mode == "controller":
            if vg is not None and self.vpad is None:
                try: self.vpad = vg.VDS4Gamepad()
                except Exception: self.vpad = None
            self.mode = "controller"
        else:
            if self.vpad is not None:
                try: self.vpad.reset(); self.vpad.update(); del self.vpad
                except Exception: pass
                self.vpad = None
            self.mode = "mouse"
            self.cloak.enable_cloak()

    def start(self):
        if self.enabled: return
        self.enabled = True
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.enabled = False
        self.connected = False
        self._stop = True
        self._release_all()

    def _key_state(self, vk, down):
        if not vk: return
        if down and vk not in self._keys_down: send_key_scan(vk, True); self._keys_down.add(vk)
        elif not down and vk in self._keys_down: send_key_scan(vk, False); self._keys_down.discard(vk)

    def _release_all(self):
        for vk in list(self._keys_down): send_key_scan(vk, False)
        self._keys_down.clear()
        if self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTUP); self.l2_pressed = False
        if self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTUP); self.r2_pressed = False

    def _apply_dz(self, val):
        if abs(val) < self.deadzone: return 0.0
        sign = 1.0 if val > 0 else -1.0
        return sign * ((abs(val) - self.deadzone) / max(0.01, 1.0 - self.deadzone))

    def _open_sony_hid(self):
        if False is None: return None, 0
        for d in (hid.enumerate(0x054C) if 'hid' in globals() else []):
            try:
                dev = hid.device(); dev.open_path(d["path"]); dev.set_nonblocking(1)
                return dev, d["product_id"]
            except Exception: continue
        return None, 0

    def _loop(self):
        self.cloak.enable_cloak()
        dev, pid, rem_x, rem_y = None, 0, 0.0, 0.0
        while not self._stop:
            if dev is None:
                dev, pid = self._open_sony_hid()
                if dev is None: self.connected = False; time.sleep(0.5); continue
                self.connected = True
            try:
                data = dev.read(64)
                if not data: time.sleep(0.004); continue
                is_ds5 = pid in (0x0CE6, 0x0DF2)
                off = 1 if (len(data) >= 10 and data[0] == 0x01) else 2
                if len(data) < off + 9: continue
                lx = self._apply_dz((data[off] - 128) / 128.0)
                ly = self._apply_dz((data[off + 1] - 128) / 128.0)
                rx = self._apply_dz((data[off + 2] - 128) / 128.0)
                ry = self._apply_dz((data[off + 3] - 128) / 128.0)
                if is_ds5:
                    l2, r2 = data[off + 4] / 255.0, data[off + 5] / 255.0
                    b1, b2 = data[off + 7], data[off + 8]
                else:
                    b1, b2 = data[off + 4], data[off + 5]
                    l2, r2 = data[off + 7] / 255.0, data[off + 8] / 255.0
                hat = b1 & 0x0F
                sq, cross, circle, tri = bool(b1 & 0x10), bool(b1 & 0x20), bool(b1 & 0x40), bool(b1 & 0x80)
                l1, r1 = bool(b2 & 0x01), bool(b2 & 0x02)
                l3, r3 = bool(b2 & 0x40), bool(b2 & 0x80)
                ads, fire = l2 > 0.25, r2 > 0.25
                self._key_state(0x57, ly < -0.35); self._key_state(0x53, ly > 0.35)
                self._key_state(0x41, lx < -0.35); self._key_state(0x44, lx > 0.35)
                self._key_state(VK_MAP.get(self.binds["btn_x"]), cross)
                self._key_state(VK_MAP.get(self.binds["btn_o"]), circle)
                self._key_state(VK_MAP.get(self.binds["btn_sq"]), sq)
                self._key_state(VK_MAP.get(self.binds["btn_tri"]), tri)
                self._key_state(VK_MAP.get(self.binds["btn_l1"]), l1)
                self._key_state(VK_MAP.get(self.binds["btn_r1"]), r1)
                self._key_state(VK_MAP.get(self.binds["btn_l3"]), l3)
                self._key_state(VK_MAP.get(self.binds["btn_r3"]), r3)
                self._key_state(VK_MAP.get(self.binds["dpad_up"]), hat in (0, 1, 7))
                self._key_state(VK_MAP.get(self.binds["dpad_down"]), hat in (3, 4, 5))
                self._key_state(VK_MAP.get(self.binds["dpad_left"]), hat in (5, 6, 7))
                self._key_state(VK_MAP.get(self.binds["dpad_right"]), hat in (1, 2, 3))
                if ads and not self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTDOWN); self.l2_pressed = True
                elif not ads and self.l2_pressed: send_mouse_btn(MOUSEEVENTF_RIGHTUP); self.l2_pressed = False
                if fire and not self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTDOWN); self.r2_pressed = True
                elif not fire and self.r2_pressed: send_mouse_btn(MOUSEEVENTF_LEFTUP); self.r2_pressed = False
                if rx != 0.0 or ry != 0.0:
                    rem_x += rx * self.sens; rem_y += ry * self.sens
                    mx, my = int(rem_x), int(rem_y)
                    if mx != 0 or my != 0: rem_x -= mx; rem_y -= my; send_mouse_move(mx, my)
            except Exception:
                try: dev.close()
                except Exception: pass
                dev = None; self.connected = False; time.sleep(0.3)
        self._release_all()




