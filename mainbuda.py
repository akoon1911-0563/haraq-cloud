import os, sys, json, ctypes
import tkinter as tk
from PIL import Image, ImageTk
from tracker import HighSpeedTracker

CONFIG_FILE = "burn_config.json"

class FOVOverlay:
    def __init__(self, parent):
        self.visible = False
        self.radius = 180
        self.win = tk.Toplevel(parent)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", "black")
        self.win.attributes("-alpha", 0.38)
        self.win.config(bg="black")
        sw, sh = parent.winfo_screenwidth(), parent.winfo_screenheight()
        self.cx, self.cy = sw // 2, sh // 2
        self.win.geometry(f"{sw}x{sh}+0+0")
        self.canvas = tk.Canvas(self.win, width=sw, height=sh, bg="black", highlightthickness=0)
        self.canvas.pack()
        try:
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20)
        except Exception:
            pass
        self.win.withdraw()

    def update(self, radius):
        self.radius = int(radius)
        self.canvas.delete("all")
        if self.visible:
            self.win.deiconify()
            r = self.radius
            self.canvas.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, outline="#FFFFFF", width=2)
        else:
            self.win.withdraw()

    def toggle(self, radius):
        self.visible = not self.visible
        self.update(radius)
        return self.visible

class BurnLiteApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BURN — Ultra-Lite Tactical HUD")
        self.root.geometry("920x600")
        self.root.resizable(False, False)
        self.root.configure(bg="#090a0f")

        self.tracker = HighSpeedTracker()
        self.overlay = FOVOverlay(root)
        s = self._load()

        self.fov = tk.IntVar(value=s.get("fov", 180))
        self.strength = tk.IntVar(value=s.get("strength", 95))
        self.scan_rate = tk.IntVar(value=s.get("scan_rate", 240))
        self.min_area = tk.IntVar(value=s.get("min_area", 6))
        self.target_mode = tk.StringVar(value=s.get("target_mode", "قفل واحد مغلق"))
        self.body_part = tk.StringVar(value=s.get("body_part", "الصدر"))
        self.custom_drop = tk.IntVar(value=s.get("custom_drop", 32))
        self.auto_aim_enabled = tk.BooleanVar(value=s.get("auto_aim", True))
        self.mouse_monitor_enabled = tk.BooleanVar(value=s.get("mouse_monitor", True))
        self.recoil_enabled = tk.BooleanVar(value=s.get("recoil", True))

        self._build_ui()
        self.sync()
        self.root.bind("<F6>", lambda e: self.start_trk())
        self.root.bind("<F10>", lambda e: self.stop_trk())
        self._poll_status()

    def _load(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _zone_name(self, px):
        if px <= 4: return "على العلامة مباشرة"
        if px <= 16: return "الرأس"
        if px <= 24: return "الرقبة"
        if px <= 38: return "الصدر"
        if px <= 54: return "البطن"
        return "الأرجل"
    def _build_ui(self):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        for name in ["bg.jpg", "bg.png", "bg.jpeg"]:
            p = os.path.join(base_dir, name)
            if os.path.exists(p):
                try:
                    img = Image.open(p).resize((920, 600), Image.BILINEAR)
                    self.bg_photo = ImageTk.PhotoImage(img)
                    bg_lbl = tk.Label(self.root, image=self.bg_photo, bd=0)
                    bg_lbl.place(x=0, y=0, relwidth=1, relheight=1)
                except Exception:
                    pass
                break

        top = tk.Frame(self.root, bg="#12141d", highlightbackground="#3f3f46", highlightthickness=1)
        top.place(x=16, y=14, width=888, height=54)

        tk.Label(top, text="🔥 BURN", font=("Segoe UI", 16, "bold"), fg="#f97316", bg="#12141d").pack(side="left", padx=14)
        self.pill = tk.Label(top, text="● متوقف", font=("Segoe UI", 10, "bold"), fg="#fca5a5", bg="#271519", padx=10, pady=3)
        self.pill.pack(side="left", padx=6)

        tk.Button(top, text="⚡ تشغيل التتبع (F6)", font=("Segoe UI", 10, "bold"), fg="#090a0f", bg="#ffffff", bd=0, padx=14, pady=6, cursor="hand2", command=self.start_trk).pack(side="right", padx=10)
        tk.Button(top, text="■ إيقاف (F10)", font=("Segoe UI", 10, "bold"), fg="#fca5a5", bg="#262833", bd=0, padx=12, pady=6, cursor="hand2", command=self.stop_trk).pack(side="right", padx=4)

        left_p = tk.Frame(self.root, bg="#12141d", highlightbackground="#3f3f46", highlightthickness=1)
        left_p.place(x=16, y=80, width=460, height=455)

        tk.Label(left_p, text="إعدادات التتبع والأشرطة (BURN LITE)", font=("Segoe UI", 11, "bold"), fg="#ffffff", bg="#12141d").pack(anchor="e", padx=14, pady=(10, 6))

        self._add_slider(left_p, "القوة وسرعة الالتصاق (%)", self.strength, 10, 100)
        self._add_slider(left_p, "نطاق التتبع FOV (px)", self.fov, 60, 320)
        self._add_slider(left_p, "أقل مساحة للعلامة (px)", self.min_area, 3, 35)
        self._add_slider(left_p, "سرعة الفحص (FPS)", self.scan_rate, 60, 240)

        opts = tk.Frame(left_p, bg="#181b26")
        opts.pack(fill="x", padx=14, pady=8)

        tk.Checkbutton(opts, text="تفعيل القفل التلقائي عند التصويب (كليك يمين)", variable=self.auto_aim_enabled, command=self.sync, fg="#ffffff", bg="#181b26", selectcolor="#090a0f", activebackground="#181b26", activeforeground="#ffffff", font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=8, pady=2)
        tk.Checkbutton(opts, text="ثبات السلاح التلقائي (Recoil)", variable=self.recoil_enabled, command=self.sync, fg="#fdba74", bg="#181b26", selectcolor="#090a0f", activebackground="#181b26", activeforeground="#fdba74", font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=8, pady=2)
        tk.Checkbutton(opts, text="عرض إحداثيات الماوس والمسافة", variable=self.mouse_monitor_enabled, command=self.sync, fg="#e4e4e7", bg="#181b26", selectcolor="#090a0f", activebackground="#181b26", activeforeground="#ffffff", font=("Segoe UI", 9)).pack(anchor="e", padx=8, pady=2)

        self.fov_btn = tk.Button(opts, text="دائرة النطاق البيضاء (FOV): مطفأ", font=("Segoe UI", 9, "bold"), fg="#ffffff", bg="#272a38", bd=0, pady=5, cursor="hand2", command=self.tog_fov)
        self.fov_btn.pack(fill="x", padx=8, pady=6)

        hud = tk.Frame(left_p, bg="#181b26", highlightbackground="#52525b", highlightthickness=1)
        hud.pack(fill="x", padx=14, pady=(4, 10))
        self.lbl_main = tk.Label(hud, text="في انتظار التشغيل...", font=("Segoe UI", 10, "bold"), fg="#ffffff", bg="#181b26")
        self.lbl_main.pack(pady=(5, 1))
        self.lbl_sub = tk.Label(hud, text="اضغط تشغيل التتبع أو F6", font=("Segoe UI", 9), fg="#a1a1aa", bg="#181b26")
        self.lbl_sub.pack()
        self.lbl_mouse = tk.Label(hud, text="موقع الماوس: — | المسافة: —", font=("Segoe UI", 9, "bold"), fg="#fdba74", bg="#181b26")
        self.lbl_mouse.pack(pady=(1, 5))

        right_p = tk.Frame(self.root, bg="#12141d", highlightbackground="#3f3f46", highlightthickness=1)
        right_p.place(x=490, y=80, width=414, height=455)

        self.zone_lbl = tk.Label(right_p, text=f"نقطة التصويب: {self.body_part.get()} ({self.custom_drop.get()} px)", font=("Segoe UI", 11, "bold"), fg="#ffffff", bg="#12141d")
        self.zone_lbl.pack(pady=(10, 4))

        drop_sc = tk.Scale(right_p, from_=0, to=75, orient="horizontal", variable=self.custom_drop, command=self._on_drop, bg="#12141d", fg="#ffffff", troughcolor="#272a38", highlightthickness=0, bd=0, length=360)
        drop_sc.pack(pady=4)

        self.body_cv = tk.Canvas(right_p, width=360, height=345, bg="#0d0f16", highlightbackground="#27272a", highlightthickness=1, cursor="crosshair")
        self.body_cv.pack(pady=6)
        self.body_cv.bind("<Button-1>", self._pick_body)
        self.body_cv.bind("<B1-Motion>", self._pick_body)
        self._draw_body()

        bot = tk.Frame(self.root, bg="#12141d", highlightbackground="#3f3f46", highlightthickness=1)
        bot.place(x=16, y=546, width=888, height=40)

        self.foot_lbl = tk.Label(bot, text="F6 تشغيل التتبع • F10 إيقاف فوري • BURN ULTRA-LITE", font=("Segoe UI", 9), fg="#d4d4d8", bg="#12141d")
        self.foot_lbl.pack(side="left", padx=14)

        tk.Button(bot, text="💾 حفظ الإعدادات", font=("Segoe UI", 9, "bold"), fg="#090a0f", bg="#ffffff", bd=0, padx=12, pady=3, cursor="hand2", command=self.save_cfg).pack(side="right", padx=10, pady=5)
        tk.Button(bot, text="↺ إعادة الضبط", font=("Segoe UI", 9), fg="#ffffff", bg="#272a38", bd=0, padx=10, pady=3, cursor="hand2", command=self.reset_cfg).pack(side="right", padx=4, pady=5)
    def _add_slider(self, parent, title, var, mn, mx):
        f = tk.Frame(parent, bg="#12141d")
        f.pack(fill="x", padx=14, pady=2)
        tk.Label(f, text=title, font=("Segoe UI", 9, "bold"), fg="#e4e4e7", bg="#12141d").pack(anchor="e")
        tk.Scale(f, from_=mn, to=mx, orient="horizontal", variable=var, command=lambda v: self.sync(), bg="#12141d", fg="#ffffff", troughcolor="#272a38", highlightthickness=0, bd=0).pack(fill="x")

    def _draw_body(self):
        c = self.body_cv
        c.delete("all")
        c.create_polygon(180, 12, 188, 22, 180, 32, 172, 22, fill="#f97316", outline="#ffffff")
        c.create_oval(162, 40, 198, 82, fill="#1c110d", outline="#9a3412", width=2)
        c.create_oval(169, 55, 175, 60, fill="#fbbf24", outline="")
        c.create_oval(185, 55, 191, 60, fill="#fbbf24", outline="")
        c.create_polygon(140, 92, 220, 92, 210, 195, 150, 195, fill="#180e0a", outline="#9a3412", width=2)
        c.create_line(156, 110, 175, 130, 165, 155, 182, 180, fill="#f97316", width=1.5)
        c.create_line(204, 112, 186, 134, 195, 160, fill="#fb923c", width=1.5)
        c.create_polygon(140, 95, 122, 185, 135, 188, 148, 115, fill="#140b08", outline="#7c2d12", width=1.5)
        c.create_polygon(220, 95, 238, 185, 225, 188, 212, 115, fill="#140b08", outline="#7c2d12", width=1.5)
        c.create_polygon(152, 195, 178, 195, 174, 325, 155, 325, fill="#140b08", outline="#7c2d12", width=1.5)
        c.create_polygon(182, 195, 208, 195, 205, 325, 186, 325, fill="#140b08", outline="#7c2d12", width=1.5)

        px = self.custom_drop.get()
        y = 22 + (px / 75.0) * 300
        c.create_line(85, y, 275, y, fill="#ffffff", dash=(4, 3), width=1.5)
        c.create_oval(167, y - 13, 193, y + 13, outline="#ffffff", width=2)
        c.create_oval(176, y - 4, 184, y + 4, fill="#f97316", outline="#ffffff")

    def _on_drop(self, val):
        px = int(val)
        z = self._zone_name(px)
        self.body_part.set(z)
        self.zone_lbl.config(text=f"نقطة التصويب: {z} ({px} px)")
        self._draw_body()
        self.sync()

    def _pick_body(self, event):
        y = max(22, min(322, event.y))
        px = int(round(((y - 22) / 300.0) * 75))
        self.custom_drop.set(px)
        self._on_drop(px)

    def sync(self):
        self.tracker.sync_config(self)
        with self.tracker.lock:
            self.tracker.cfg["custom_drop"] = int(self.custom_drop.get())
            self.tracker.cfg["recoil"] = bool(self.recoil_enabled.get())
        if self.overlay.visible:
            self.overlay.update(self.fov.get())

    def tog_fov(self):
        on = self.overlay.toggle(self.fov.get())
        self.fov_btn.config(text="دائرة النطاق البيضاء (FOV): مفعّل" if on else "دائرة النطاق البيضاء (FOV): مطفأ", bg="#ffffff" if on else "#272a38", fg="#090a0f" if on else "#ffffff")

    def start_trk(self):
        self.sync()
        self.tracker.start()
        self.pill.config(text="● مفعل ويعمل الآن", fg="#090a0f", bg="#ffffff")

    def stop_trk(self):
        self.tracker.stop()
        self.pill.config(text="● متوقف", fg="#fca5a5", bg="#271519")

    def save_cfg(self):
        d = {
            "fov": int(self.fov.get()), "strength": int(self.strength.get()),
            "scan_rate": int(self.scan_rate.get()), "min_area": int(self.min_area.get()),
            "target_mode": self.target_mode.get(), "body_part": self.body_part.get(),
            "custom_drop": int(self.custom_drop.get()),
            "auto_aim": bool(self.auto_aim_enabled.get()), "mouse_monitor": bool(self.mouse_monitor_enabled.get()),
            "recoil": bool(self.recoil_enabled.get())
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        self.foot_lbl.config(text="✔ تم حفظ الإعدادات بنجاح", fg="#ffffff")
        self.root.after(1800, lambda: self.foot_lbl.config(text="F6 تشغيل التتبع • F10 إيقاف فوري • BURN ULTRA-LITE", fg="#d4d4d8"))

    def reset_cfg(self):
        self.strength.set(95); self.fov.set(180); self.min_area.set(6); self.scan_rate.set(240)
        self.recoil_enabled.set(True); self.custom_drop.set(32); self._on_drop(32); self.save_cfg()

    def _poll_status(self):
        if self.tracker.active and self.root.focus_displayof() is not None:
            with self.tracker.lock:
                t, sub, m = self.tracker.status
            self.lbl_main.config(text=t)
            self.lbl_sub.config(text=sub)
            self.lbl_mouse.config(text=m)
        self.root.after(450, self._poll_status)

if __name__ == "__main__":
    from auth import verify_license
    if not verify_license():
        sys.exit(0)
    root = tk.Tk()
    app = BurnLiteApp(root)
    root.mainloop()