import os, json, base64, ctypes, threading
import tkinter as tk
import webview
from tracker import HighSpeedTracker

CONFIG_FILE = "nexus_config.json"

class DummyVar:
    def __init__(self, val): self._v = val
    def get(self): return self._v
    def set(self, val): self._v = val

class FOVOverlay:
    def __init__(self):
        self.visible, self.radius, self.root, self.canvas = False, 180, None, None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "black")
        self.root.attributes("-alpha", 0.35)
        self.root.config(bg="black")
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.cx, self.cy = sw // 2, sh // 2
        self.root.geometry(f"{sw}x{sh}+0+0")
        self.canvas = tk.Canvas(self.root, width=sw, height=sh, bg="black", highlightthickness=0)
        self.canvas.pack()
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20)
        except Exception:
            pass
        self.root.withdraw()
        self.root.mainloop()

    def update(self, radius):
        self.radius = radius
        if self.root and self.canvas:
            self.root.after(0, self._draw)

    def _draw(self):
        self.canvas.delete("all")
        if self.visible:
            self.root.deiconify()
            r = self.radius
            self.canvas.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, outline="#FFFFFF", width=2)
        else:
            self.root.withdraw()

    def toggle(self, radius):
        self.visible = not self.visible
        self.update(radius)
        return self.visible

class NexusAPI:
    def __init__(self):
        self.tracker = HighSpeedTracker()
        self.overlay = FOVOverlay()
        s = self._load()
        self.fov = DummyVar(s.get("fov", 180))
        self.strength = DummyVar(s.get("strength", 95))
        self.scan_rate = DummyVar(s.get("scan_rate", 240))
        self.min_area = DummyVar(s.get("min_area", 6))
        self.target_mode = DummyVar(s.get("target_mode", "MODERN 4"))
        self.body_part = DummyVar(s.get("body_part", "الرأس"))
        self.custom_drop = DummyVar(s.get("custom_drop", 12))
        self.auto_aim_enabled = DummyVar(s.get("auto_aim", True))
        self.mouse_monitor_enabled = DummyVar(s.get("mouse_monitor", True))
        self.sync()

    def _load(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def get_init_state(self):
        bg_b64 = ""
        for name in ["bg.jpg", "bg.png", "bg.jpeg"]:
            if os.path.exists(name):
                with open(name, "rb") as f:
                    ext = "png" if name.endswith("png") else "jpeg"
                    bg_b64 = f"data:image/{ext};base64," + base64.b64encode(f.read()).decode()
                break
        return {
            "fov": self.fov.get(), "strength": self.strength.get(),
            "scan_rate": self.scan_rate.get(), "min_area": self.min_area.get(),
            "custom_drop": self.custom_drop.get(), "body_part": self.body_part.get(),
            "auto_aim": self.auto_aim_enabled.get(), "mouse_monitor": self.mouse_monitor_enabled.get(),
            "bg": bg_b64
        }

    def update_param(self, key, val):
        m = {
            "fov": self.fov, "strength": self.strength, "scan_rate": self.scan_rate,
            "min_area": self.min_area, "custom_drop": self.custom_drop,
            "body_part": self.body_part, "auto_aim": self.auto_aim_enabled,
            "mouse_monitor": self.mouse_monitor_enabled
        }
        if key in m:
            m[key].set(val)
            self.sync()

    def sync(self):
        self.tracker.sync_config(self)
        with self.tracker.lock:
            self.tracker.cfg["custom_drop"] = int(self.custom_drop.get())
        if self.overlay.visible:
            self.overlay.update(int(self.fov.get()))

    def toggle_fov(self):
        return self.overlay.toggle(int(self.fov.get()))

    def start_tracker(self):
        self.sync()
        self.tracker.start()
        return True

    def stop_tracker(self):
        self.tracker.stop()
        return False

    def save_config(self):
        d = {
            "fov": int(self.fov.get()), "strength": int(self.strength.get()),
            "scan_rate": int(self.scan_rate.get()), "min_area": int(self.min_area.get()),
            "target_mode": self.target_mode.get(), "body_part": self.body_part.get(),
            "custom_drop": int(self.custom_drop.get()),
            "auto_aim": bool(self.auto_aim_enabled.get()), "mouse_monitor": bool(self.mouse_monitor_enabled.get())
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        return True

    def get_status(self):
        with self.tracker.lock:
            t, sub, m = self.tracker.status
        return {"main": t, "sub": sub, "mouse": m}

if __name__ == "__main__":
    api = NexusAPI()
    base_dir = os.path.dirname(os.path.abspath(__file__))
    html_path = os.path.join(base_dir, "ui.html")
    win = webview.create_window("NEXUS AI — Tactical Glass HUD", url=html_path, js_api=api, width=1080, height=720, resizable=False, background_color="#05070d")
    webview.start()