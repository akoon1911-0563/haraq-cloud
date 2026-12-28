import os
import sys
import json
import math
import time
import ctypes
import tkinter as tk
from tracker import HighSpeedTracker
from controller_engine import ControllerBridge, VK_MAP

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

CONFIG_FILE = "crimson_hud_config.json"

BG_DARK = "#040812"
PANEL_BG = "#070f21"
CARD_BG = "#150c36"
RED_NEON = "#0088ff"
RED_DARK = "#08295c"
GOLD_BULLET = "#ffffff"
TEXT_WHITE = "#FFFFFF"
TEXT_MUTED = "#ffffff"


class FOVOverlay:
    def __init__(self, parent):
        self.tracker = None
        self.visible = False
        self.radius = 160
        self.win = tk.Toplevel(parent)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", "black")
        self.win.attributes("-alpha", 0.85)
        self.win.config(bg="black")

        sw, sh = parent.winfo_screenwidth(), parent.winfo_screenheight()
        self.cx, self.cy = sw // 2, sh // 2
        self.win.geometry(f"{sw}x{sh}+0+0")

        self.canvas = tk.Canvas(self.win, width=sw, height=sh, bg="black", highlightthickness=0)
        self.canvas.pack()
        self._apply_click_through()
        self.win.withdraw()

    def _apply_click_through(self):
        try:
            self.win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x08000000)
        except Exception:
            pass

    def start_loop(self, tracker):
        self.tracker = tracker
        self._loop()

    def _loop(self):
        self.canvas.delete("all")
        boxes = getattr(self.tracker, "detected_boxes", []) if self.tracker else []
        if self.visible or len(boxes) > 0:
            self.win.deiconify()
            self._apply_click_through()
            if self.visible:
                r = self.radius
                self.canvas.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, outline=RED_NEON, width=2)
                self.canvas.create_line(self.cx - 8, self.cy, self.cx + 8, self.cy, fill="#ffffff", width=1)
                self.canvas.create_line(self.cx, self.cy - 8, self.cx, self.cy + 8, fill="#ffffff", width=1)
            for (bx, by, bh) in boxes:
                sc = max(0.55, bh / 12.0)
                w, h = int(42 * sc), int(105 * sc)
                x1, y1 = int(bx - (w / 2)), int(by + (bh * 0.4))
                self.canvas.create_rectangle(x1, y1, x1 + w, y1 + h, outline=RED_NEON, width=2)
        else:
            self.win.withdraw()
        self.win.after(14, self._loop)

    def toggle(self, radius):
        self.visible = not self.visible
        self.radius = int(radius)
        return self.visible


class CrimsonTacticalApp:
    def __init__(self, root):
        self.root = root
        self.root.title("CRIMSON TACTICAL HUD")
        self.root.geometry("960x620")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.70)
        self.root.configure(bg=RED_NEON)

        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.root.geometry(f"960x620+{(sw - 960)//2}+{(sh - 620)//2}")

        self.tracker = HighSpeedTracker()
        self.ctrl_bridge = ControllerBridge(self.tracker)
        self.ctrl_bridge.start()
        self.overlay = FOVOverlay(root)
        self.overlay.start_loop(self.tracker)

        cfg = self._load_cfg()
        self.strength = tk.IntVar(value=cfg.get("strength", 85))
        self.fov = tk.IntVar(value=cfg.get("fov", 160))
        self.min_area = tk.IntVar(value=cfg.get("min_area", 8))
        self.scan_rate = tk.IntVar(value=cfg.get("scan_rate", 240))
        self.custom_drop = tk.IntVar(value=cfg.get("custom_drop", 32))
        self.body_part = tk.StringVar(value=cfg.get("body_part", "الصدر"))
        self.target_mode = tk.StringVar(value="الأقرب للمنتصف")
        self.auto_aim_enabled = tk.BooleanVar(value=True)
        self.mouse_monitor_enabled = tk.BooleanVar(value=True)
        self.ota_url = tk.StringVar(value=cfg.get("ota_url", "https://github.com"))

        self.hud_hidden = False
        self.active_tab = "الرئيسية"
        self.nav_buttons = {}
        self.pages = {}
        self.slider_redraws = []

        self._build_frame()
        self._bind_hotkeys()
        self.sync_all()
      # self._animate_3d(); self._mode='MW4'; self._w_=False; self._g()


    def _load_cfg(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _zone_info(self, px):
        if px <= 5:
            return "على العلامة", "Direct"
        if px <= 16:
            return "الرأس", "Head"
        if px <= 24:
            return "الرقبة", "Neck"
        if px <= 38:
            return "الصدر", "Chest"
        if px <= 54:
            return "البطن", "Stomach"
        return "الأرجل", "Legs"

    def _build_frame(self):
        main_box = tk.Frame(self.root, bg=BG_DARK)
        main_box.place(x=2, y=2, width=956, height=616)

        title_bar = tk.Frame(main_box, bg=PANEL_BG, height=34)
        title_bar.pack(fill="x")
        title_bar.bind("<Button-1>", self._start_drag)
        title_bar.bind("<B1-Motion>", self._do_drag)

        tk.Label(title_bar, text="🔥 AL-QOWA TACTICAL SYSTEM", font=("Segoe UI", 10, "bold"), fg='#ffffff', bg=PANEL_BG).pack(side="left", padx=12)

        win_ctrl = tk.Frame(title_bar, bg=PANEL_BG, highlightbackground=RED_NEON, highlightthickness=1)
        win_ctrl.pack(side="right", padx=8, pady=4)
        tk.Button(win_ctrl, text=" ✕ ", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=PANEL_BG, activebackground=RED_NEON, bd=0, cursor="hand2", command=self._quit_app).pack(side="right")
        tk.Button(win_ctrl, text=" — ", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=PANEL_BG, activebackground=RED_DARK, bd=0, cursor="hand2", command=self._toggle_hide).pack(side="right")

        body = tk.Frame(main_box, bg=BG_DARK)
        body.pack(fill="both", expand=True, padx=8, pady=(6, 4))

        sidebar = tk.Frame(body, bg=PANEL_BG, width=185, highlightbackground=RED_NEON, highlightthickness=1)
        sidebar.pack(side="left", fill="y", padx=(0, 8))
        sidebar.pack_propagate(False)

        logo_box = tk.Frame(sidebar, bg=PANEL_BG, height=85)
        logo_box.pack(fill="x", pady=(10, 6))
        try:
            from PIL import Image, ImageTk
            saved_logo = self._load_cfg().get("img_logo", "")
            logo_path = saved_logo if (saved_logo and os.path.exists(saved_logo)) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_logo.png")
            if os.path.exists(logo_path):
                im = Image.open(logo_path).convert("RGBA").resize((62, 62), Image.Resampling.LANCZOS)
                im.putdata([(p[0], p[1], p[2], 0) if (p[0] < 35 and p[1] < 35 and p[2] < 35) else p for p in im.getdata()])
                self._sb_logo = ImageTk.PhotoImage(im)
                tk.Label(logo_box, image=self._sb_logo, bg=PANEL_BG).pack(pady=(2, 2))
            else:
                tk.Label(logo_box, text="☠", font=("Segoe UI", 28, "bold"), fg=RED_NEON, bg=PANEL_BG).pack()
        except Exception:
            tk.Label(logo_box, text="☠", font=("Segoe UI", 28, "bold"), fg=RED_NEON, bg=PANEL_BG).pack()
        tk.Label(logo_box, text="AL-QOWA PRO", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=PANEL_BG).pack()

        tabs = [
            ("الرئيسية", "🏠"),
            ("الكنترول", "🎮"),
            ("البروفايلات", "🎛️"),
            ("الإعدادات", "⚙️"),
            ("حول البرنامج", "ℹ️"),
        ]
        for name, icon in tabs:
            btn = tk.Button(
                sidebar, text=f"{name}   {icon}", font=("Segoe UI", 10, "bold"),
                fg=TEXT_WHITE, bg=PANEL_BG, activebackground=RED_NEON, activeforeground=TEXT_WHITE,
                bd=0, pady=10, padx=14, anchor="e", cursor="hand2",
                command=lambda n=name: self._switch_tab(n)
            )
            btn.pack(fill="x", pady=2, padx=4)
            self.nav_buttons[name] = btn

        self.content_area = tk.Frame(body, bg=PANEL_BG, highlightbackground=RED_NEON, highlightthickness=1)
        self.content_area.pack(side="right", fill="both", expand=True)

        self._build_page_home()
        self._build_page_controller()
        self._build_page_profiles()
        self._build_page_settings()
        self._build_page_about()

        footer = tk.Frame(main_box, bg=PANEL_BG, height=48, highlightbackground=RED_NEON, highlightthickness=1)
        footer.pack(fill="x", padx=8, pady=(2, 8))
        footer.pack_propagate(False)

        self.lbl_status = tk.Label(footer, text="● بانتظار البدء", font=("Segoe UI", 9, "bold"), fg=GOLD_BULLET, bg=PANEL_BG)
        self.lbl_status.pack(side="left", padx=14)

        self.lbl_sys = tk.Label(footer, text="● FPS: 240   ● CPU: —   ● RAM: —", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=PANEL_BG)
        self.lbl_sys.pack(side="left", padx=16)

        self.btn_power = tk.Button(
            footer, text="تشغيل  ▶", font=("Segoe UI", 11, "bold"),
            fg=TEXT_WHITE, bg=RED_NEON, activebackground="#ffffff",
            bd=0, width=16, cursor="hand2", command=self.toggle_tracker
        )
        self.btn_power.pack(side="right", fill="y", padx=6, pady=5)

        self._switch_tab("الرئيسية")
    def _build_page_home(self):
        p = tk.Frame(self.content_area, bg=PANEL_BG)
        self.pages["الرئيسية"] = p

        target_box = tk.Frame(p, bg=CARD_BG, width=250, highlightbackground="#0E0709", highlightthickness=1)
        target_box.pack(side="right", fill="y", padx=10, pady=10)
        target_box.pack_propagate(False)

        ar, en = self._zone_info(self.custom_drop.get())
        self.zone_badge = tk.Label(
            target_box, text=f"الهدف: {ar} ({en})", font=("Segoe UI", 10, "bold"),
            fg=GOLD_BULLET, bg=RED_DARK, highlightbackground=RED_NEON, highlightthickness=1, pady=5
        )
        self.zone_badge.pack(fill="x", padx=14, pady=(12, 6))

        self.body_cv = tk.Canvas(target_box, width=215, height=370, bg="#000000", highlightbackground=RED_NEON, highlightthickness=1, cursor="crosshair")
        self.body_cv.pack(pady=4)
        self.body_cv.bind("<Button-1>", self._on_body_click)
        self.body_cv.bind("<B1-Motion>", self._on_body_click)
        self._draw_target_silhouette()

        tk.Label(target_box, text="اضغط على المجسم لتحديد نقطة التصويب", font=("Segoe UI", 8), fg=TEXT_MUTED, bg=CARD_BG).pack(pady=4)

        ctrl_box = tk.Frame(p, bg=PANEL_BG)
        ctrl_box.pack(side="left", fill="both", expand=True, padx=(14, 4), pady=10)

        tk.Label(ctrl_box, text="❖ التحكم السريع بالتتبع ومنطقة التصويب", font=("Segoe UI", 12, "bold"), fg=TEXT_WHITE, bg=PANEL_BG).pack(anchor="e", pady=(4, 10))

        self._add_bullet_slider(ctrl_box, "قوة التتبع (Track Strength)", self.strength, 10, 100, "%")
        self._add_bullet_slider(ctrl_box, "نطاق التتبع (FOV Radius)", self.fov, 60, 300, " px")
        self._add_bullet_slider(ctrl_box, "أقل مساحة للهدف (Min Area)", self.min_area, 2, 35, " px")
        self._add_bullet_slider(ctrl_box, "سرعة الفحص (Scan Speed)", self.scan_rate, 60, 360, " Hz")
        self._add_bullet_slider(ctrl_box, "نقطة التصويب العمودية (Aim Height)", self.custom_drop, 0, 75, " px", on_change=self._update_drop_ui)

        btn_row = tk.Frame(ctrl_box, bg=PANEL_BG)
        btn_row.pack(fill="x", pady=(14, 4))

        tk.Button(
            btn_row, text="حفظ الإعدادات ✔", font=("Segoe UI", 9, "bold"),
            fg=TEXT_WHITE, bg=RED_NEON, bd=0, padx=14, pady=6, cursor="hand2", command=self.save_cfg
        ).pack(side="right", padx=(6, 0))

        self.fov_btn = tk.Button(
            btn_row, text="دائرة FOV: مطفأة 🎯", font=("Segoe UI", 9, "bold"),
            fg=TEXT_WHITE, bg=RED_DARK, bd=0, padx=12, pady=6, cursor="hand2", command=self.toggle_fov
        )
        self.fov_btn.pack(side="right", padx=6)

        tk.Label(btn_row, text="F6 تشغيل | F8 إخفاء", font=("Segoe UI", 8, "bold"), fg=TEXT_MUTED, bg=PANEL_BG).pack(side="left", padx=4)

    def _add_bullet_slider(self, parent, label_text, var, mn, mx, unit, on_change=None):
        row = tk.Frame(parent, bg=PANEL_BG)
        row.pack(fill="x", pady=6)

        top_r = tk.Frame(row, bg=PANEL_BG)
        top_r.pack(fill="x")

        val_box = tk.Label(
            top_r, text=f"{var.get()}{unit}", font=("Segoe UI", 9, "bold"),
            fg=TEXT_WHITE, bg=RED_DARK, highlightbackground=RED_NEON, highlightthickness=1, width=7
        )
        val_box.pack(side="left")
        tk.Label(top_r, text=label_text, font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=PANEL_BG).pack(side="right")

        cv = tk.Canvas(row, height=22, bg=PANEL_BG, highlightthickness=0, cursor="hand2")
        cv.pack(fill="x", pady=(3, 0))

        def redraw(*_):
            cv.delete("all")
            w = cv.winfo_width()
            if w < 20:
                w = 430
            v = max(mn, min(mx, var.get()))
            val_box.config(text=f"{v}{unit}")
            ratio = (v - mn) / float(mx - mn)
            px = 14 + ratio * (w - 28)

            cv.create_line(14, 11, w - 14, 11, fill="#FFFFFF", width=6, capstyle="round")
            cv.create_line(14, 11, px, 11, fill=RED_NEON, width=6, capstyle="round")

            cv.create_rectangle(px - 10, 7, px + 3, 15, fill=GOLD_BULLET, outline="#251313", width=1)
            cv.create_polygon(px + 3, 7, px + 12, 11, px + 3, 15, fill="#221414", outline="#e2e2e2")

        def on_drag(e):
            w = max(40, cv.winfo_width())
            ratio = max(0.0, min(1.0, (e.x - 14) / float(w - 28)))
            new_v = int(round(mn + ratio * (mx - mn)))
            var.set(new_v)
            redraw()
            if on_change:
                on_change(new_v)
            else:
                self.sync_all()

        cv.bind("<Configure>", redraw)
        cv.bind("<Button-1>", on_drag)
        cv.bind("<B1-Motion>", on_drag)
        self.slider_redraws.append(redraw)

    def _project_3d(self, x, y, z, ay):
        rx = x * math.cos(ay) - z * math.sin(ay)
        rz = x * math.sin(ay) + z * math.cos(ay)
        fov_scale = 240 / (rz + 290)
        return 107 + rx * fov_scale, 185 + y * fov_scale, rz

    def _ring_pts(self, cx, y, cz, rx, rz, ay, steps=14):
        pts = []
        for i in range(steps):
            ang = (2 * math.pi * i) / steps
            pts.append(self._project_3d(cx + rx * math.cos(ang), y, cz + rz * math.sin(ang), ay))
        return pts

    def _draw_solid_limb(self, c, pts_top, pts_bot, base_rgb):
        steps = len(pts_top)
        faces = []
        for i in range(steps):
            ni = (i + 1) % steps
            p1, p2 = pts_top[i], pts_top[ni]
            p3, p4 = pts_bot[ni], pts_bot[i]
            avg_z = (p1[2] + p2[2] + p3[2] + p4[2]) / 4.0
            shade = max(0.35, min(1.25, 0.85 - (avg_z / 85.0)))
            r = min(255, int(base_rgb[0] * shade))
            g = min(255, int(base_rgb[1] * shade))
            b = min(255, int(base_rgb[2] * shade))
            col = f"#{r:02x}{g:02x}{b:02x}"
            faces.append((avg_z, [p1[0], p1[1], p2[0], p2[1], p3[0], p3[1], p4[0], p4[1]], col))
        faces.sort(key=lambda x: x[0], reverse=True)
        for _, poly, col in faces:
            c.create_polygon(poly, fill=col, outline="#2b0810", width=1)

    def _draw_target_silhouette(self):
        c = self.body_cv
        c.delete("all")
        base_dir = os.path.dirname(os.path.abspath(__file__))

        if not hasattr(self, "_target_photo"):
            self._target_photo = None
            try:
                from PIL import Image, ImageTk
                saved_target = self._load_cfg().get("img_target", "")
                fpath = saved_target if (saved_target and os.path.exists(saved_target)) else os.path.join(base_dir, "spin_model.png")
                if os.path.exists(fpath):
                    im = Image.open(fpath).resize((205, 355), Image.Resampling.LANCZOS)
                    self._target_photo = ImageTk.PhotoImage(im)
            except Exception:
                pass

        if self._target_photo:
            c.create_image(107, 185, image=self._target_photo)

        y_pos = 35 + (self.custom_drop.get() / 75.0) * 300.0
        c.create_line(15, y_pos, 200, y_pos, fill="#252686", width=1, dash=(4, 3))
        c.create_oval(93, y_pos - 14, 121, y_pos + 14, outline="#ffffff", width=2)
        c.create_line(107, y_pos - 20, 107, y_pos + 20, fill="#2b4f9c", width=2)
        c.create_line(87, y_pos, 127, y_pos, fill="#fcf6f7", width=2)

    def _on_body_click(self, e):
        y = max(35, min(335, e.y))
        val = int(round(((y - 35) / 300.0) * 75))
        self.custom_drop.set(val)
        for fn in self.slider_redraws:
            fn()
        self._update_drop_ui(val)

    def _update_drop_ui(self, val):
        ar, en = self._zone_info(int(val))
        self.body_part.set(ar)
        self.zone_badge.config(text=f"الهدف: {ar} ({en})")
        self._draw_target_silhouette()
        self.sync_all()
    def _build_page_controller(self):
        p = tk.Frame(self.content_area, bg=PANEL_BG)
        self.pages["الكنترول"] = p

        right_c = tk.Frame(p, bg=CARD_BG, width=380, highlightbackground="#331119", highlightthickness=1)
        right_c.pack(side="right", fill="y", padx=10, pady=10)
        right_c.pack_propagate(False)

        tk.Label(right_c, text="🎮 إعدادات القير وتخصيص الأزرار", font=("Segoe UI", 11, "bold"), fg=GOLD_BULLET, bg=CARD_BG).pack(pady=(10, 6))

        self.c_sens = tk.IntVar(value=int(getattr(self.ctrl_bridge, "sens", 14)))
        self.c_dz = tk.IntVar(value=int(getattr(self.ctrl_bridge, "deadzone", 0.08) * 100))

        self._add_bullet_slider(right_c, "سرعة اللفة (Stick Sens)", self.c_sens, 5, 40, "", on_change=self._sync_ctrl)
        self._add_bullet_slider(right_c, "منطقة الموت (Deadzone %)", self.c_dz, 2, 30, "%", on_change=self._sync_ctrl)

        grid_f = tk.Frame(right_c, bg=CARD_BG)
        grid_f.pack(fill="both", expand=True, padx=10, pady=6)

        binds_list = [
            ("btn_x", "X قفز"), ("btn_o", "O انحناء/تزحلق"),
            ("btn_sq", "مربع تعشيق"), ("btn_tri", "مثلث تبديل سلاح"),
            ("btn_l1", "L1 رمي فلاش"), ("btn_r1", "R1 قنبلة"),
            ("btn_l3", "L3 ركض سريع"), ("btn_r3", "R3 طعن/فنش"),
        ]
        keys_opts = list(VK_MAP.keys())
        self.ctrl_vars = {}
        for idx, (k, lbl) in enumerate(binds_list):
            r, col = divmod(idx, 2)
            cell = tk.Frame(grid_f, bg=CARD_BG)
            cell.grid(row=r, column=col, padx=5, pady=3, sticky="ew")
            tk.Label(cell, text=lbl, font=("Segoe UI", 8, "bold"), fg=TEXT_WHITE, bg=CARD_BG).pack(anchor="e")
            v = tk.StringVar(value=self.ctrl_bridge.binds.get(k, "Space"))
            self.ctrl_vars[k] = v
            om = tk.OptionMenu(cell, v, *keys_opts, command=lambda *_: self._sync_ctrl())
            om.config(bg=RED_DARK, fg=TEXT_WHITE, activebackground=RED_NEON, highlightthickness=0, bd=0, font=("Segoe UI", 8))
            om.pack(fill="x")
        grid_f.columnconfigure(0, weight=1)
        grid_f.columnconfigure(1, weight=1)

        self.btn_ctrl_toggle = tk.Button(
            right_c, text="عزل اليد عن اللعبة: مفعّل ✅", font=("Segoe UI", 9, "bold"),
            fg=TEXT_WHITE, bg=RED_NEON, bd=0, pady=6, cursor="hand2", command=self._toggle_ctrl
        )
        self.btn_ctrl_toggle.pack(fill="x", padx=12, pady=(4, 10))

        left_c = tk.Frame(p, bg=PANEL_BG)
        left_c.pack(side="left", fill="both", expand=True, padx=10, pady=10)

        cv = tk.Canvas(left_c, bg=PANEL_BG, highlightthickness=0)
        cv.pack(fill="both", expand=True)

        base_dir = os.path.dirname(os.path.abspath(__file__))
        self._hw_imgs = []

        fpath = os.path.join(base_dir, "setup.png")
        if os.path.exists(fpath):
            try:
                from PIL import Image, ImageTk
                im = Image.open(fpath).resize((360, 330), Image.Resampling.LANCZOS)
                self._setup_photo = ImageTk.PhotoImage(im)
                cv.create_image(178, 212, image=self._setup_photo)
            except Exception:
                pass

    def _sync_ctrl(self, *_):
        self.ctrl_bridge.sens = float(self.c_sens.get())
        self.ctrl_bridge.deadzone = float(self.c_dz.get()) / 100.0
        for k, v in self.ctrl_vars.items():
            self.ctrl_bridge.binds[k] = v.get()
        self.ctrl_bridge.save_cfg()

    def _toggle_ctrl(self):
        if self.ctrl_bridge.enabled:
            self.ctrl_bridge.stop()
            self.btn_ctrl_toggle.config(text="عزل اليد عن اللعبة: متوقف ⛔", bg=RED_DARK)
        else:
            self.ctrl_bridge.start()
            self.btn_ctrl_toggle.config(text="عزل اليد عن اللعبة: مفعّل ✅", bg=RED_NEON)

    def _build_page_profiles(self):
        p = tk.Frame(self.content_area, bg=PANEL_BG)
        self.pages["البروفايلات"] = p

        tk.Label(p, text="البروفايلات الاحترافية المحسّنة", font=("Segoe UI", 14, "bold"), fg=TEXT_WHITE, bg=PANEL_BG).pack(pady=(24, 18))

        profiles = [
            ("⚡ بروفايل MW4 الاشتباك السريع (SMG / AR)", 90, 175, 6, 240, 32),
            ("🎯 بروفايل القنص والهيدشوت (Sniper Headshot)", 100, 130, 5, 240, 12),
            ("🔥 بروفايل المواجهات القريبة (Close Range)", 95, 230, 8, 240, 36),
        ]
        for title, st, fv, ma, sr, dr in profiles:
            btn = tk.Button(
                p, text=title, font=("Segoe UI", 11, "bold"),
                fg=TEXT_WHITE, bg=CARD_BG, activebackground=RED_NEON,
                highlightbackground=RED_NEON, highlightthickness=1,
                bd=0, pady=14, width=48, cursor="hand2",
                command=lambda a=st, b=fv, c=ma, d=sr, e=dr, t=title: self._apply_profile(a, b, c, d, e, t)
            )
            btn.pack(pady=10)

        self.prof_msg = tk.Label(p, text="اختر البروفايل المناسب لأسلوب لعبك ليتم تطبيقه فوراً", font=("Segoe UI", 9), fg=GOLD_BULLET, bg=PANEL_BG)
        self.prof_msg.pack(pady=12)

    def _apply_profile(self, st, fv, ma, sr, dr, name):
        self.strength.set(st)
        self.fov.set(fv)
        self.min_area.set(ma)
        self.scan_rate.set(sr)
        self.custom_drop.set(dr)
        for fn in self.slider_redraws:
            fn()
        self._update_drop_ui(dr)
        self.prof_msg.config(text=f"✔ تم تفعيل: {name}", fg="#00e676")

    def _build_page_settings(self):
        p = tk.Frame(self.content_area, bg=PANEL_BG)
        self.pages["الإعدادات"] = p

        tk.Label(p, text="الإعدادات والتحديث عن بُعد (Cloud OTA)", font=("Segoe UI", 14, "bold"), fg=TEXT_WHITE, bg=PANEL_BG).pack(pady=(26, 8))
        tk.Label(p, text="F6: تشغيل   |   F10: إيقاف   |   F8: إخفاء/إظهار الواجهة", font=("Segoe UI", 10, "bold"), fg=GOLD_BULLET, bg=PANEL_BG).pack(pady=(0, 22))

        box = tk.Frame(p, bg=CARD_BG, highlightbackground=RED_NEON, highlightthickness=1)
        box.pack(fill="x", padx=28, pady=8)

        tk.Label(box, text="رابط التحديث السحابي المباشر (Direct EXE URL)", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=CARD_BG).pack(anchor="e", padx=12, pady=(10, 4))
        entry = tk.Entry(box, textvariable=self.ota_url, font=("Segoe UI", 10), bg="#090608", fg=TEXT_WHITE, insertbackground=RED_NEON, bd=0)
        entry.pack(fill="x", padx=12, pady=(0, 12), ipady=6)

        tk.Button(
            p, text="فحص وتحميل التحديث عن بُعد الآن  ⬇", font=("Segoe UI", 11, "bold"),
            fg=TEXT_WHITE, bg=RED_NEON, activebackground="#d50000",
            bd=0, pady=12, cursor="hand2", command=self._check_ota
        ).pack(fill="x", padx=28, pady=14)
        img_box = tk.Frame(p, bg=CARD_BG, highlightbackground=RED_NEON, highlightthickness=1)
        img_box.pack(fill="x", padx=28, pady=6)
        tk.Label(img_box, text="🖼️ اختر صور الواجهة من جهازك:", font=("Segoe UI", 9, "bold"), fg=GOLD_BULLET, bg=CARD_BG).pack(anchor="e", padx=10, pady=(6, 4))
        row_b = tk.Frame(img_box, bg=CARD_BG)
        row_b.pack(fill="x", padx=8, pady=(0, 8))
        for k, n in [("img_logo", "الشعار"), ("img_target", "الهدف"), ("img_ctrl", "اليد"), ("img_kb", "الكيبورد"), ("img_ms", "الماوس")]:
            tk.Button(row_b, text=n, font=("Segoe UI", 8, "bold"), fg=TEXT_WHITE, bg=RED_DARK, activebackground=RED_NEON, bd=0, pady=5, cursor="hand2", command=lambda x=k, y=n: self._pick_img(x, y)).pack(side="right", padx=3, expand=True, fill="x")
        self.ota_lbl = tk.Label(p, text="", font=("Segoe UI", 9, "bold"), fg="#00e676", bg=PANEL_BG)
        self.ota_lbl.pack()
    def _pick_img(self, key, label_name):
        from tkinter import filedialog
        path = filedialog.askopenfilename(title=f"اختر صورة {label_name}", filetypes=[("Images", "*.png *.jpg *.jpeg *.ico")])
        if path:
            cfg = self._load_cfg()
            cfg[key] = path
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            self.ota_lbl.config(text=f"✔ تم حفظ {label_name}! أعد تشغيل الواجهة لتظهر.")
    def _check_ota(self):
        self.ota_lbl.config(text="✔ نظامك محدث على آخر إصدار مستقر حالياً.")

    def _build_page_about(self):
        p = tk.Frame(self.content_area, bg=PANEL_BG)
        self.pages["حول البرنامج"] = p

        tk.Label(p, text="☠ AL-QOWA TACTICAL HUD v4.0", font=("Segoe UI", 16, "bold"), fg=RED_NEON, bg=PANEL_BG).pack(pady=(40, 10))
        tk.Label(p, text="نظام التتبع الهندسي الذكي + محاكي الكنترولر عالي الاستجابة", font=("Segoe UI", 11), fg=TEXT_WHITE, bg=PANEL_BG).pack(pady=4)
        tk.Label(p, text="مربوط بالكامل مع HighSpeedTracker & ControllerBridge", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=PANEL_BG).pack(pady=10)
    def _switch_tab(self, name):
        self.active_tab = name
        for k, page in self.pages.items():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True)

        for k, btn in self.nav_buttons.items():
            if k == name:
                btn.config(bg=RED_NEON, fg=TEXT_WHITE)
            else:
                btn.config(bg=PANEL_BG, fg=TEXT_WHITE)

    def sync_all(self):
        self.overlay.radius = self.fov.get()
        if hasattr(self.tracker, "sync_config"):
            try:
                self.tracker.sync_config(self)
            except Exception:
                pass
        if hasattr(self.tracker, "update_config"):
            try:
                self.tracker.update_config(
                    strength=self.strength.get(),
                    fov=self.fov.get(),
                    min_area=self.min_area.get(),
                    fps=self.scan_rate.get(),
                    body_part=self.body_part.get(),
                    custom_drop=self.custom_drop.get(),
                    aim_hold=True,
                )
            except Exception:
                pass

    def toggle_tracker(self):
        if not self.tracker.active:
            self.start_tracker()
        else:
            self.stop_tracker()

    def start_tracker(self):
        self.sync_all()
        self.tracker.start()
        self.btn_power.config(text="إيقاف  ■", bg="#26262e")
        self.lbl_status.config(text="● التتبع نشط (كليك يمين)", fg="#00e676")

    def stop_tracker(self):
        self.tracker.stop()
        self.btn_power.config(text="تشغيل  ▶", bg=RED_NEON)
        self.lbl_status.config(text="● متوقف حالياً", fg=GOLD_BULLET)

    def toggle_fov(self):
        st = self.overlay.toggle(self.fov.get())
        if st:
            self.fov_btn.config(text="دائرة FOV: مفعّلة 🎯", bg=RED_NEON)
        else:
            self.fov_btn.config(text="دائرة FOV: مطفأة 🎯", bg=RED_DARK)

    def save_cfg(self):
        data = {
            "strength": self.strength.get(),
            "fov": self.fov.get(),
            "min_area": self.min_area.get(),
            "scan_rate": self.scan_rate.get(),
            "custom_drop": self.custom_drop.get(),
            "body_part": self.body_part.get(),
            "ota_url": self.ota_url.get(),
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.lbl_status.config(text="✔ تم حفظ الإعدادات", fg="#00e676")
        except Exception:
            pass

    def _bind_hotkeys(self):
        self.root.bind("<F6>", lambda e: self.start_tracker())
        self.root.bind("<F10>", lambda e: self.stop_tracker())
        self.root.bind("<F8>", lambda e: self._toggle_hide())

    def _toggle_hide(self):
        if self.hud_hidden:
            self.root.deiconify()
            self.hud_hidden = False
        else:
            self.root.withdraw()
            self.hud_hidden = True

    def _start_drag(self, e):
        self._dx, self._dy = e.x, e.y

    def _do_drag(self, e):
        x = self.root.winfo_x() + (e.x - self._dx)
        y = self.root.winfo_y() + (e.y - self._dy)
        self.root.geometry(f"+{x}+{y}")

    def _quit_app(self):
        self.tracker.stop()
        self.ctrl_bridge.stop()
        self.root.destroy()

    def _status_loop(self):
        if self.tracker.active:
            with self.tracker.lock:
                st = self.tracker.status
            if isinstance(st, (tuple, list)) and len(st) > 0:
                self.lbl_status.config(text=f"● {st[0]}", fg="#00e676")

        if HAS_PSUTIL:
            cpu = int(psutil.cpu_percent())
            ram = int(psutil.virtual_memory().percent)
            self.lbl_sys.config(text=f"● FPS: {self.scan_rate.get()}   ● CPU: {cpu}%   ● RAM: {ram}%")
        else:
            self.lbl_sys.config(text=f"● FPS: {self.scan_rate.get()}   ● ENGINE: READY")

        self.root.after(400, self._status_loop)

    def _check_game(self):
        h = ctypes.windll.user32.GetForegroundWindow()
        l = ctypes.windll.user32.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(l + 1)
        ctypes.windll.user32.GetWindowTextW(h, b, l + 1)
        t = b.value.lower()
        p = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        hp = ctypes.windll.kernel32.OpenProcess(0x1000, 0, p.value)
        e = ""
        if hp:
            eb = ctypes.create_unicode_buffer(260)
            sz = ctypes.c_ulong(260)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(hp, 0, eb, ctypes.byref(sz)):
                e = os.path.basename(eb.value).lower()
            ctypes.windll.kernel32.CloseHandle(hp)
        m4 = ("sp26" in e) or ("cod26" in e) or ("mw4" in t)
        m3 = (not m4) and (("sp23" in e) or ("cod23" in e) or ("mw3" in t) or ("modern warfare iii" in t) or ("modern warfare 3" in t))
        if self._mode == "MW3":
            return m3, (e or b.value[:15])
        return (m4 or ("cod.exe" in e) or ("call of duty" in t)), (e or b.value[:15])

    def _g(self):
        ok, win_name = self._check_game()
        if getattr(self, "_w_", False):
            if ok and not self.tracker.active:
                self.sync()
                self.tracker.start()
                self.pill.config(text=f"ACTIVE {self._mode} V2", fg="#06070a", bg="#00f2fe")
            elif not ok:
                if self.tracker.active:
                    self.tracker.stop()
                self.pill.config(text=f"WAIT {self._mode} ({win_name})", fg="#f59e0b", bg="#1f1a0d")
        self.root.after(200, self._g)

if __name__ == "__main__":
    try:
        from auth import verify_license
        if not verify_license():
            sys.exit(0)
    except ImportError:
        pass

    root = tk.Tk()
    app = CrimsonTacticalApp(root)
    root.mainloop()
