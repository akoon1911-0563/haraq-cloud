import os
import sys
import json
import ctypes
import subprocess
import tkinter as tk
from tkinter import ttk
from tracker_engine import HighSpeedTracker, BODY_DROP_PIXELS

_MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AL_QOWA_CONTROL_SINGLE")
if ctypes.windll.kernel32.GetLastError() == 183:
    sys.exit(0)

MAX_STRENGTH = 100
MAX_FOV = 300
MAX_MIN_AREA = 40
MAX_FPS = 240
CFG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_control.json")

def launch_ds4_background():
    paths = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "DS4Windows", "DS4Windows.exe"),
        r"C:\HARAQ_Studio\HARAQ_Control\DS4Windows\DS4Windows.exe",
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                subprocess.Popen([p, "-m"], cwd=os.path.dirname(p))
            except Exception:
                pass
            break

class QowaControlUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("القوة - كنترول | AL-QOWA CONTROL")
        self.root.overrideredirect(True)
        self.root.configure(bg="#090A0F")

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"520x640+{(sw - 520)//2}+{(sh - 640)//2}")

        self._drag_x = 0
        self._drag_y = 0

        self.strength = tk.IntVar(value=95)
        self.fov = tk.IntVar(value=220)
        self.min_area = tk.IntVar(value=3)
        self.scan_rate = tk.IntVar(value=240)
        self.body_part = tk.StringVar(value="الصدر")
        self.target_mode = tk.StringVar(value="الأقرب للمنتصف")
        self.auto_aim_enabled = tk.BooleanVar(value=True)
        self.mouse_monitor_enabled = tk.BooleanVar(value=False)

        launch_ds4_background()
        self.tracker = HighSpeedTracker()
        self.active = False

        self._load_config()
        self._build_ui()
        self.tracker.sync_config(self)

        self.root.bind("<F8>", lambda e: self.toggle_tracking())
        self._poll_status()
    def _start_drag(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event):
        x = self.root.winfo_x() + (event.x - self._drag_x)
        y = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")

    def _build_ui(self):
        border = tk.Frame(self.root, bg="#FF2A4B", padx=1, pady=1)
        border.pack(fill="both", expand=True)

        main = tk.Frame(border, bg="#0B0D13")
        main.pack(fill="both", expand=True)

        title_bar = tk.Frame(main, bg="#12151E", height=54)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)
        title_bar.bind("<Button-1>", self._start_drag)
        title_bar.bind("<B1-Motion>", self._do_drag)

        lbl_title = tk.Label(
            title_bar, text="◈  القـوة  |  AL-QOWA CONTROL",
            font=("Segoe UI", 14, "bold"), fg="#FF2A4B", bg="#12151E"
        )
        lbl_title.pack(side="right", padx=18)
        lbl_title.bind("<Button-1>", self._start_drag)
        lbl_title.bind("<B1-Motion>", self._do_drag)

        tk.Button(
            title_bar, text="✕", font=("Segoe UI", 11, "bold"),
            fg="#E8EAED", bg="#12151E", activebackground="#FF2A4B", activeforeground="#FFFFFF",
            bd=0, width=4, cursor="hand2", command=self._on_close
        ).pack(side="left", fill="y")

        tk.Button(
            title_bar, text="—", font=("Segoe UI", 11, "bold"),
            fg="#9AA0A6", bg="#12151E", activebackground="#1E2230", activeforeground="#FFFFFF",
            bd=0, width=4, cursor="hand2", command=self._minimize_win
        ).pack(side="left", fill="y")

        status_card = tk.Frame(main, bg="#12151E", height=44)
        status_card.pack(fill="x", padx=16, pady=(14, 8))
        status_card.pack_propagate(False)

        self.lbl_badge = tk.Label(
            status_card, text="● متوقف", font=("Segoe UI", 10, "bold"),
            fg="#9AA0A6", bg="#1A1E2B", padx=12, pady=3
        )
        self.lbl_badge.pack(side="right", padx=12)

        self.lbl_info = tk.Label(
            status_card, text="وضع الكنترول (L2/R2) جاهز — اضغط F8",
            font=("Segoe UI", 10, "bold"), fg="#00E5FF", bg="#12151E"
        )
        self.lbl_info.pack(side="left", padx=12)

        sliders_card = tk.Frame(main, bg="#12151E")
        sliders_card.pack(fill="x", padx=16, pady=6)

        self._add_slider(sliders_card, "قوة التتبع (%)", self.strength, 5, MAX_STRENGTH)
        self._add_slider(sliders_card, "نطاق التتبع FOV (px)", self.fov, 40, MAX_FOV)
        self._add_slider(sliders_card, "أقل مساحة للعلامة (px)", self.min_area, 1, MAX_MIN_AREA)
        self._add_slider(sliders_card, "سرعة الفحص (FPS)", self.scan_rate, 60, MAX_FPS)

        opts_card = tk.Frame(main, bg="#12151E")
        opts_card.pack(fill="x", padx=16, pady=6)

        row_body = tk.Frame(opts_card, bg="#12151E")
        row_body.pack(fill="x", padx=16, pady=(12, 8))

        tk.Label(
            row_body, text="نقطة التصويب المستهدفة:", font=("Segoe UI", 10, "bold"),
            fg="#E8EAED", bg="#12151E"
        ).pack(side="right")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#1A1E2B", background="#FF2A4B", foreground="#FFFFFF")

        combo = ttk.Combobox(
            row_body, textvariable=self.body_part, values=list(BODY_DROP_PIXELS.keys()),
            state="readonly", width=18, font=("Segoe UI", 10, "bold"), justify="right"
        )
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", lambda e: self.tracker.sync_config(self))

        chk_cfg = {
            "bg": "#12151E", "fg": "#E8EAED", "selectcolor": "#1A1E2B",
            "activebackground": "#12151E", "activeforeground": "#FF2A4B",
            "font": ("Segoe UI", 10, "bold"), "anchor": "e"
        }
        tk.Checkbutton(
            opts_card, text="تفعيل القفل التلقائي عند التصويب (زر L2)",
            variable=self.auto_aim_enabled, command=lambda: self.tracker.sync_config(self), **chk_cfg
        ).pack(fill="x", padx=16, pady=4)

        tk.Checkbutton(
            opts_card, text="عرض المسافة وإحداثيات التتبع في الحالة",
            variable=self.mouse_monitor_enabled, command=lambda: self.tracker.sync_config(self), **chk_cfg
        ).pack(fill="x", padx=16, pady=(2, 12))

        btns = tk.Frame(main, bg="#0B0D13")
        btns.pack(fill="x", padx=16, pady=(10, 14))

        self.btn_toggle = tk.Button(
            btns, text="▶  تشغيل التتبع (F8)", font=("Segoe UI", 13, "bold"),
            fg="#FFFFFF", bg="#FF2A4B", activebackground="#D91E3C", activeforeground="#FFFFFF",
            relief="flat", cursor="hand2", height=2, command=self.toggle_tracking
        )
        self.btn_toggle.pack(fill="x", pady=(0, 8))

        tk.Button(
            btns, text="💾  حفظ إعدادات الكنترول", font=("Segoe UI", 10, "bold"),
            fg="#E8EAED", bg="#1A1E2B", activebackground="#24293A", activeforeground="#FFFFFF",
            relief="flat", cursor="hand2", height=1, command=self._save_config
        ).pack(fill="x")

    def _add_slider(self, parent, title, var, frm, to):
        box = tk.Frame(parent, bg="#12151E")
        box.pack(fill="x", padx=16, pady=7)

        top = tk.Frame(box, bg="#12151E")
        top.pack(fill="x")

        tk.Label(top, text=title, font=("Segoe UI", 10, "bold"), fg="#E8EAED", bg="#12151E").pack(side="right")
        val_lbl = tk.Label(top, text=str(var.get()), font=("Segoe UI", 10, "bold"), fg="#FF2A4B", bg="#12151E")
        val_lbl.pack(side="left")

        def on_slide(v):
            val_lbl.config(text=str(int(float(v))))
            self.tracker.sync_config(self)

        tk.Scale(
            box, from_=frm, to=to, orient="horizontal", variable=var,
            showvalue=False, bg="#12151E", fg="#FF2A4B", troughcolor="#1C202E",
            highlightthickness=0, activebackground="#FF2A4B", sliderrelief="flat",
            command=on_slide
        ).pack(fill="x", pady=(3, 0))

    def toggle_tracking(self):
        self.active = not self.active
        if self.active:
            self.tracker.sync_config(self)
            self.tracker.start()
            self.btn_toggle.config(text="■  إيقاف التتبع (F8)", bg="#00C853", activebackground="#00A844")
            self.lbl_badge.config(text="● نشط الآن", fg="#00E676")
        else:
            self.tracker.stop()
            self.btn_toggle.config(text="▶  تشغيل التتبع (F8)", bg="#FF2A4B", activebackground="#D91E3C")
            self.lbl_badge.config(text="● متوقف", fg="#9AA0A6")

    def _poll_status(self):
        with self.tracker.lock:
            st_text, st_color = self.tracker.status
        self.lbl_info.config(text=st_text, fg=st_color)
        self.root.after(120, self._poll_status)

    def _save_config(self):
        data = {
            "strength": self.strength.get(),
            "fov": self.fov.get(),
            "min_area": self.min_area.get(),
            "scan_rate": self.scan_rate.get(),
            "body_part": self.body_part.get(),
            "auto_aim": self.auto_aim_enabled.get(),
            "mouse_monitor": self.mouse_monitor_enabled.get(),
        }
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            with self.tracker.lock:
                self.tracker.status = ("✔ تم حفظ إعدادات الكنترول", "#00E676")
        except Exception:
            pass

    def _load_config(self):
        if not os.path.exists(CFG_FILE):
            return
        try:
            with open(CFG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.strength.set(min(MAX_STRENGTH, int(data.get("strength", 95))))
            self.fov.set(min(MAX_FOV, int(data.get("fov", 220))))
            self.min_area.set(min(MAX_MIN_AREA, int(data.get("min_area", 3))))
            self.scan_rate.set(min(MAX_FPS, int(data.get("scan_rate", 240))))
            if data.get("body_part") in BODY_DROP_PIXELS:
                self.body_part.set(data["body_part"])
            self.auto_aim_enabled.set(bool(data.get("auto_aim", True)))
            self.mouse_monitor_enabled.set(bool(data.get("mouse_monitor", False)))
        except Exception:
            pass

    def _minimize_win(self):
        self.root.overrideredirect(False)
        self.root.iconify()
        self.root.bind("<Map>", self._restore_frameless)

    def _restore_frameless(self, event=None):
        self.root.unbind("<Map>")
        self.root.overrideredirect(True)

    def _on_close(self):
        self.tracker.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = QowaControlUI(root)
    root.mainloop()
