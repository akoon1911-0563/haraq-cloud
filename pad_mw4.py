import os, ctypes
try:
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame
    pygame.init()
    pygame.joystick.init()
    HAS_PG = True
except Exception:
    HAS_PG = False

try:
    import vgamepad as vg
    VPAD = vg.VX360Gamepad()
except Exception:
    VPAD = None

def get_pad_triggers():
    if not HAS_PG:
        return False, False
    try:
        pygame.event.pump()
        if pygame.joystick.get_count() == 0:
            pygame.joystick.quit()
            pygame.joystick.init()
            return False, False
        joy = pygame.joystick.Joystick(0)
        if not joy.get_init():
            joy.init()
        axes = [joy.get_axis(i) for i in range(joy.get_numaxes())]
        l2 = (len(axes) > 4 and axes[4] > 0.25) or (len(axes) > 2 and axes[2] > 0.25) or (joy.get_numbuttons() > 6 and joy.get_button(6))
        r2 = (len(axes) > 5 and axes[5] > 0.25) or (joy.get_numbuttons() > 7 and joy.get_button(7))
        return bool(l2), bool(r2)
    except Exception:
        return False, False

import os, sys, json, ctypes, math
import tkinter as tk
from tracker import HighSpeedTracker

CONFIG_FILE = "burn_config_mw4_ps5.json"

class FOVOverlay:
    def __init__(self, parent):
        self.visible = False
        self.show_crosshair = True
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
        if self.visible or self.show_crosshair:
            self.win.deiconify()
            if self.visible:
                r = self.radius
                self.canvas.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, outline="#00f2fe", width=2)
            if self.show_crosshair:
                s = 7
                self.canvas.create_line(self.cx - s - 1, self.cy, self.cx + s + 1, self.cy, fill="#050505", width=4)
                self.canvas.create_line(self.cx, self.cy - s - 1, self.cx, self.cy + s + 1, fill="#050505", width=4)
                self.canvas.create_line(self.cx - s, self.cy, self.cx + s, self.cy, fill="white", width=2)
                self.canvas.create_line(self.cx, self.cy - s, self.cx, self.cy + s, fill="white", width=2)
        else:
            self.win.withdraw()

    def toggle(self, radius):
        self.visible = not self.visible
        self.update(radius)
        return self.visible


class BurnLiteApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MW4 PS5 — Ultra-Lite Tactical HUD")
        self.root.geometry("920x650")
        self.root.resizable(False, False)
        self.root.configure(bg="#06070a")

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

        self.angle_y = 0.0
        self.slider_updaters = []

        self._build_ui()
        self.sync(); self.tracker.cfg["target_game"] = "MW4"
        self.root.bind("<F6>", lambda e: self.start_trk())
        self.root.bind("<F10>", lambda e: self.stop_trk())
        self._poll_status()
        self._animate_3d()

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
        top = tk.Frame(self.root, bg="#0d1017", highlightbackground="#00f2fe", highlightthickness=1)
        top.place(x=16, y=12, width=888, height=52)

        tk.Label(top, text="◈ MW4 PS5", font=("Segoe UI", 16, "bold"), fg="#00f2fe", bg="#0d1017").pack(side="left", padx=14)
        self.pill = tk.Label(top, text="● متوقف", font=("Segoe UI", 10, "bold"), fg="#ff4d6d", bg="#1f0d14", padx=10, pady=3)
        self.pill.pack(side="left", padx=6)

        tk.Button(top, text="⚡ تشغيل التتبع (F6)", font=("Segoe UI", 10, "bold"), fg="#06070a", bg="#00f2fe", activebackground="#38bdf8", bd=0, padx=14, pady=5, cursor="hand2", command=self.start_trk).pack(side="right", padx=10)
        tk.Button(top, text="■ إيقاف (F10)", font=("Segoe UI", 10, "bold"), fg="#ff4d6d", bg="#1a1d29", activebackground="#262a3b", bd=0, padx=12, pady=5, cursor="hand2", command=self.stop_trk).pack(side="right", padx=4)

        left_p = tk.Frame(self.root, bg="#0d1017", highlightbackground="#1e293b", highlightthickness=1)
        left_p.place(x=16, y=74, width=460, height=512)

        tk.Label(left_p, text="لوحة التحكم والتتبع الذكي", font=("Segoe UI", 11, "bold"), fg="#f8fafc", bg="#0d1017").pack(anchor="e", padx=14, pady=(8, 4))

        self._add_click_slider(left_p, "قوة التتبع (%)", self.strength, 10, 100, 425)
        self._add_click_slider(left_p, "نطاق التتبع FOV (px)", self.fov, 60, 320, 425)
        self._add_click_slider(left_p, "أقل مساحة للعلامة (px)", self.min_area, 3, 35, 425)
        self._add_click_slider(left_p, "سرعة الفحص (FPS)", self.scan_rate, 60, 240, 425)

        opts = tk.Frame(left_p, bg="#131722", highlightbackground="#1e293b", highlightthickness=1)
        opts.pack(fill="x", padx=14, pady=6)

        tk.Checkbutton(opts, text="تفعيل القفل التلقائي عند التصويب (كليك يمين)", variable=self.auto_aim_enabled, command=self.sync, fg="#f8fafc", bg="#131722", selectcolor="#06070a", activebackground="#131722", activeforeground="#00f2fe", font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=8, pady=1)
        tk.Checkbutton(opts, text="ثبات السلاح التلقائي (Recoil)", variable=self.recoil_enabled, command=self.sync, fg="#38bdf8", bg="#131722", selectcolor="#06070a", activebackground="#131722", activeforeground="#38bdf8", font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=8, pady=1)
        tk.Checkbutton(opts, text="عرض إحداثيات الماوس والمسافة", variable=self.mouse_monitor_enabled, command=self.sync, fg="#ffffff", bg="#02212C", selectcolor="#06070a", activebackground="#131722", activeforeground="#ffffff", font=("Segoe UI", 9)).pack(anchor="e", padx=8, pady=1)

        self.fov_btn = tk.Button(opts, text="دائرة النطاق (FOV): مطفأ", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#1e2433", bd=0, pady=4, cursor="hand2", command=self.tog_fov)
        self.fov_btn.pack(fill="x", padx=8, pady=5)
        self.crosshair_enabled = tk.BooleanVar(value=True)
        self.cross_btn = tk.Checkbutton(
            opts, 
            text="علامة الزائد (+) في المنتصف", 
            variable=self.crosshair_enabled,
            command=self.tog_cross,
            bg="#131722", fg="white", selectcolor="#0d1017", activebackground="#131722", activeforeground="white",
            font=("Segoe UI", 9, "bold")
        )
        self.cross_btn.pack(anchor="w", padx=8, pady=(0, 5))
        hud = tk.Frame(left_p, bg="#131722", highlightbackground="#00f2fe", highlightthickness=1)
        hud.pack(fill="x", padx=14, pady=(4, 8))
        self.lbl_main = tk.Label(hud, text="في انتظار التشغيل...", font=("Segoe UI", 10, "bold"), fg="#fe0000", bg="#D8D8D8")
        self.lbl_main.pack(pady=(4, 1))
        self.lbl_sub = tk.Label(hud, text="اضغط تشغيل التتبع أو F6", font=("Segoe UI", 9), fg="#94a3b8", bg="#131722")
        self.lbl_sub.pack(pady=1)
        self.lbl_mouse = tk.Label(hud, text="موقع الماوس: — | المسافة: —", font=("Segoe UI", 9, "bold"), fg="#38bdf8", bg="#131722")
        self.lbl_mouse.pack(pady=(1, 5))

        right_p = tk.Frame(self.root, bg="#0d1017", highlightbackground="#1e293b", highlightthickness=1)
        right_p.place(x=490, y=74, width=414, height=512)

        self.zone_lbl = tk.Label(right_p, text=f"نقطة التصويب: {self.body_part.get()} ({self.custom_drop.get()} px)", font=("Segoe UI", 11, "bold"), fg="#00f2fe", bg="#0d1017")
        self.zone_lbl.pack(pady=(10, 4))

        self._add_click_slider(right_p, "تحريك نقطة التصويب (اضغط في أي مكان)", self.custom_drop, 0, 75, 375, on_change=self._on_drop)

        self.body_cv = tk.Canvas(right_p, width=375, height=395, bg="#080a0f", highlightbackground="#0019fe", highlightthickness=1, cursor="crosshair")
        self.body_cv.pack(pady=6)
        self.body_cv.bind("<Button-1>", self._pick_body)
        self.body_cv.bind("<B1-Motion>", self._pick_body)

        bot = tk.Frame(self.root, bg="#0d1017", highlightbackground="#ffffff", highlightthickness=1)
        bot.place(x=16, y=596, width=888, height=42)

        self.foot_lbl = tk.Label(bot, text="F6 تشغيل التتبع • F10 إيقاف فوري • MW4 PS5 HUMAN ENGINE", font=("Segoe UI", 9), fg="#94a3b8", bg="#0d1017")
        self.foot_lbl.pack(side="left", padx=14)

        tk.Button(bot, text="💾 حفظ الإعدادات", font=("Segoe UI", 9, "bold"), fg="#06070a", bg="#ffffff", bd=0, padx=12, pady=3, cursor="hand2", command=self.save_cfg).pack(side="right", padx=10, pady=6)
        tk.Button(bot, text="↺ إعادة الضبط", font=("Segoe UI", 9), fg="#ffffff", bg="#af0000", bd=0, padx=10, pady=3, cursor="hand2", command=self.reset_cfg).pack(side="right", padx=4, pady=6)
    def _add_click_slider(self, parent, title, var, mn, mx, width, on_change=None):
        f = tk.Frame(parent, bg="#0d1017")
        f.pack(fill="x", padx=14, pady=3)
        hdr = tk.Frame(f, bg="#0d1017")
        hdr.pack(fill="x")
        val_lbl = tk.Label(hdr, text=str(var.get()), font=("Segoe UI", 9, "bold"), fg="#00f2fe", bg="#0d1017")
        val_lbl.pack(side="left")
        tk.Label(hdr, text=title, font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#0d1017").pack(side="right")

        cv = tk.Canvas(f, width=width, height=20, bg="#0d1017", highlightthickness=0, cursor="hand2")
        cv.pack(fill="x", pady=(1, 0))

        def redraw(*_):
            cv.delete("all")
            w = width - 16
            v = max(mn, min(mx, var.get()))
            val_lbl.config(text=str(v))
            ratio = (v - mn) / float(mx - mn)
            px = 8 + ratio * w
            cv.create_line(8, 10, width - 8, 10, fill="#1e293b", width=5, capstyle="round")
            cv.create_line(8, 10, px, 10, fill="#00f2fe", width=5, capstyle="round")
            cv.create_oval(px - 6, 4, px + 6, 16, fill="#ffffff", outline="#00f2fe", width=2)

        def set_from_x(event):
            w = width - 16
            ratio = max(0.0, min(1.0, (event.x - 8) / float(w)))
            new_val = int(round(mn + ratio * (mx - mn)))
            var.set(new_val)
            redraw()
            if on_change:
                on_change(new_val)
            else:
                self.sync(); self.tracker.cfg["target_game"] = "MW4"

        cv.bind("<Button-1>", set_from_x)
        cv.bind("<B1-Motion>", set_from_x)
        self.slider_updaters.append(redraw)
        redraw()

    def _project_3d(self, x, y, z, ay):
        rx = x * math.cos(ay) - z * math.sin(ay)
        rz = x * math.sin(ay) + z * math.cos(ay)
        fov_scale = 280 / (rz + 310)
        sx = 187 + rx * fov_scale
        sy = 200 + y * fov_scale
        return sx, sy, rz

    def _draw_solid_limb(self, c, pts_top, pts_bot, ay, base_rgb):
        # رسم أسطح ثلاثية الأبعاد مظللة حسب زاوية الدوران (3D Solid Shading)
        steps = len(pts_top)
        faces = []
        for i in range(steps):
            ni = (i + 1) % steps
            p1, p2 = pts_top[i], pts_top[ni]
            p3, p4 = pts_bot[ni], pts_bot[i]
            avg_z = (p1[2] + p2[2] + p3[2] + p4[2]) / 4.0
            # حساب الإضاءة بناءً على العمق لإعطاء مظهر 3D مجسم حقيقي
            shade = max(0.35, min(1.25, 0.85 - (avg_z / 90.0)))
            r = min(255, int(base_rgb[0] * shade))
            g = min(255, int(base_rgb[1] * shade))
            b = min(255, int(base_rgb[2] * shade))
            col = f"#{r:02x}{g:02x}{b:02x}"
            faces.append((avg_z, [p1[0], p1[1], p2[0], p2[1], p3[0], p3[1], p4[0], p4[1]], col))
        faces.sort(key=lambda x: x[0], reverse=True)
        for _, poly, col in faces:
            c.create_polygon(poly, fill=col, outline="#0a192f", width=1)

    def _ring_pts(self, cx, y, cz, rx, rz, ay, steps=14):
        pts = []
        for i in range(steps):
            ang = (2 * math.pi * i) / steps
            pts.append(self._project_3d(cx + rx * math.cos(ang), y, cz + rz * math.sin(ang), ay))
        return pts

    def _draw_3d_scene(self):
        c = self.body_cv
        c.delete("all")
        ay = self.angle_y

        # 1. أرضية هولوجرام دائرية 3D
        for rad in (45, 80, 115):
            r_pts = self._ring_pts(0, 168, 0, rad, rad, ay, 24)
            for i in range(24):
                p1, p2 = r_pts[i], r_pts[(i + 1) % 24]
                c.create_line(p1[0], p1[1], p2[0], p2[1], fill="#132238", width=1)

        # ألوان الدرع والجسم البشري المجسم (RGB)
        armor_main = (28, 130, 195)
        armor_dark = (18, 82, 135)
        visor_glow = (0, 242, 254)

        # 2. الساقان المجسمتان (فخذ + ساق لكل رجل)
        for side in (-1, 1):
            hip = self._ring_pts(side * 16, 24, 0, 12, 13, ay, 10)
            knee = self._ring_pts(side * 18, 92, 3, 10, 11, ay, 10)
            ankle = self._ring_pts(side * 19, 164, -2, 8, 10, ay, 10)
            self._draw_solid_limb(c, hip, knee, ay, armor_main)
            self._draw_solid_limb(c, knee, ankle, ay, armor_dark)

        # 3. الجذع البشري المجسم (حوض -> خصر -> صدر -> أكتاف)
        pelvis = self._ring_pts(0, 24, 0, 28, 16, ay, 14)
        waist = self._ring_pts(0, -8, 0, 23, 14, ay, 14)
        chest = self._ring_pts(0, -45, 2, 34, 19, ay, 14)
        shoulders = self._ring_pts(0, -72, 0, 40, 18, ay, 14)
        self._draw_solid_limb(c, waist, pelvis, ay, armor_dark)
        self._draw_solid_limb(c, chest, waist, ay, armor_main)
        self._draw_solid_limb(c, shoulders, chest, ay, (45, 165, 230))

        # 4. الذراعان المجسمتان (كتف -> كوع -> ساعد)
        for side in (-1, 1):
            sh = self._ring_pts(side * 42, -68, 0, 11, 11, ay, 10)
            el = self._ring_pts(side * 52, -16, 5, 9, 9, ay, 10)
            wr = self._ring_pts(side * 56, 36, 10, 7, 8, ay, 10)
            self._draw_solid_limb(c, sh, el, ay, armor_main)
            self._draw_solid_limb(c, el, wr, ay, armor_dark)

        # 5. الرقبة والرأس المجسم (خوذة تكتيكية مع قناع أمامي)
        neck = self._ring_pts(0, -86, 0, 10, 11, ay, 12)
        chin = self._ring_pts(0, -98, 2, 14, 16, ay, 12)
        forehead = self._ring_pts(0, -124, 0, 16, 18, ay, 12)
        crown = self._ring_pts(0, -140, -1, 11, 13, ay, 12)
        self._draw_solid_limb(c, chin, neck, ay, armor_dark)
        self._draw_solid_limb(c, forehead, chin, ay, (55, 185, 245))
        self._draw_solid_limb(c, crown, forehead, ay, armor_main)
        # 6. علامة الهدف الماسية 3D أعلى الرأس
        d_pts = [(0,-176,0), (11,-163,0), (0,-150,0), (-11,-163,0), (0,-163,11), (0,-163,-11)]
        dp = [self._project_3d(x, y, z, -ay * 1.5) for (x, y, z) in d_pts]
        for i in range(1, 6):
            c.create_line(dp[0][0], dp[0][1], dp[i][0], dp[i][1], fill="#ff4d6d", width=1.8)
            c.create_line(dp[2][0], dp[2][1], dp[i][0], dp[i][1], fill="#ff4d6d", width=1.8)

        # 7. حلقة الليزر 3D لنقطة التصويب المختارة
        px = self.custom_drop.get()
        target_y_3d = -163 + (px / 75.0) * 320
        ring = self._ring_pts(0, target_y_3d, 0, 62, 62, ay, 24)
        for i in range(24):
            p1, p2 = ring[i], ring[(i + 1) % 24]
            c.create_line(p1[0], p1[1], p2[0], p2[1], fill="#c5c5c5", width=2.2)

        cy_screen = self._project_3d(0, target_y_3d, 0, ay)[1]
        c.create_line(45, cy_screen, 330, cy_screen, fill="#00c3fe", dash=(3, 4), width=1)
        c.create_oval(181, cy_screen - 6, 193, cy_screen + 6, fill="#ff4d6d", outline="#ffffff", width=1.5)

    def _animate_3d(self):
        self.angle_y += 0.04
        if self.angle_y > math.pi * 2:
            self.angle_y -= math.pi * 2
        self._draw_3d_scene()
        self.root.after(33, self._animate_3d)

    def _on_drop(self, val):
        px = int(val)
        z = self._zone_name(px)
        self.body_part.set(z)
        self.zone_lbl.config(text=f"نقطة التصويب: {z} ({px} px)")
        for fn in self.slider_updaters:
            fn()
        self._draw_3d_scene()
        self.sync(); self.tracker.cfg["target_game"] = "MW4"

    def _pick_body(self, event):
        y = max(35, min(355, event.y))
        px = int(round(((y - 35) / 320.0) * 75))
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
        self.fov_btn.config(
            text="دائرة النطاق (FOV): مفعّل" if on else "دائرة النطاق (FOV): مطفأ",
            bg="#00f2fe" if on else "#1e2433",
            fg="#06070a" if on else "#e2e8f0"
        )
    def tog_cross(self):
        self.overlay.show_crosshair = self.crosshair_enabled.get()
        self.overlay.update(self.fov.get())    

    def start_trk(self):
        self.sync(); self.tracker.cfg["target_game"] = "MW4"
        self.tracker.start()
        self.pill.config(text="● مفعل ويعمل الآن", fg="#06070a", bg="#00f2fe")

    def stop_trk(self):
        self.tracker.stop()
        self.pill.config(text="● متوقف", fg="#ff4d6d", bg="#1f0d14")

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
        self.foot_lbl.config(text="✔ تم حفظ الإعدادات بنجاح", fg="#00f2fe")
        self.root.after(1800, lambda: self.foot_lbl.config(text="F6 تشغيل التتبع • F10 إيقاف فوري • MW4 PS5 HUMAN ENGINE", fg="#94a3b8"))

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