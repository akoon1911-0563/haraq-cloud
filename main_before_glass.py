import tkinter as tk
import json, os, ctypes, math, random
from tracker import HighSpeedTracker, BODY_DROP_PIXELS

CONFIG_FILE = "nexus_config.json"
BG_VOID, GLASS_DARK, GLASS_CARD, INPUT_BG, BORDER_DIM = "#04060E", "#090E1C", "#0D1528", "#121D36", "#1E2F54"
NEON_CYAN, NEON_BLUE, NEON_PURPLE, NEON_PINK = "#00F5D4", "#38BDF8", "#A855F7", "#FB7185"
TEXT_WHITE, TEXT_MUTED, GREEN_OK, RED_STOP = "#F8FAFC", "#94A3B8", "#10B981", "#F43F5E"

class FOVOverlay:
    def __init__(self, root):
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", "black")
        self.win.attributes("-alpha", 0.35)
        self.win.config(bg="black")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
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
        self.visible = False

    def update_circle(self, radius):
        self.canvas.delete("all")
        if self.visible:
            self.canvas.create_oval(self.cx - radius, self.cy - radius, self.cx + radius, self.cy + radius, outline="#FFFFFF", width=2)

    def toggle(self, radius):
        self.visible = not self.visible
        if self.visible:
            self.win.deiconify()
            self.update_circle(radius)
        else:
            self.win.withdraw()
        return self.visible

class NexusSplitUI:
    def __init__(self, root):
        self.root = root
        self.root.title("NEXUS AI — Cyber-Core HUD")
        self.root.geometry("1060x710")
        self.root.configure(bg=BG_VOID)
        self.root.resizable(False, False)
        self.tracker = HighSpeedTracker()
        self.overlay = FOVOverlay(root)
        self.saved = self.load_config()
        self.is_running, self.anim_tick = False, 0.0

        self.fov = tk.IntVar(value=self.saved.get("fov", 180))
        self.strength = tk.IntVar(value=self.saved.get("strength", 95))
        self.scan_rate = tk.IntVar(value=self.saved.get("scan_rate", 240))
        self.min_area = tk.IntVar(value=self.saved.get("min_area", 6))
        self.target_mode = tk.StringVar(value=self.saved.get("target_mode", "MODERN 4"))
        self.body_part = tk.StringVar(value=self.saved.get("body_part", "الرأس"))
        self.custom_drop = tk.IntVar(value=self.saved.get("custom_drop", 12))
        self.auto_aim_enabled = tk.BooleanVar(value=self.saved.get("auto_aim", True))
        self.mouse_monitor_enabled = tk.BooleanVar(value=self.saved.get("mouse_monitor", True))

        self.particles = [{"x": random.uniform(20, 1040), "y": random.uniform(20, 690), "vx": random.uniform(-1.1, 1.1), "vy": random.uniform(-0.9, 0.9), "r": random.choice([2, 2, 3, 4]), "color": random.choice([NEON_CYAN, NEON_BLUE, NEON_PURPLE])} for _ in range(44)]
        self.build_ui()
        self.bind_keys()
        self.sync_all()
        self.animate_bg()
        self.update_loop()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_config(self):
        data = {"fov": self.fov.get(), "strength": self.strength.get(), "scan_rate": self.scan_rate.get(), "min_area": self.min_area.get(), "target_mode": self.target_mode.get(), "body_part": self.body_part.get(), "custom_drop": self.custom_drop.get(), "auto_aim": self.auto_aim_enabled.get(), "mouse_monitor": self.mouse_monitor_enabled.get()}
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.footer_info.config(text="✔ تم حفظ الإعدادات تلقائياً  |  F6 تشغيل • F10 إيقاف", fg=NEON_CYAN)
            self.root.after(2200, lambda: self.footer_info.config(text="F6 تشغيل التتبع  •  F10 إيقاف فوري  •  NEXUS CORE", fg=TEXT_MUTED))
        except Exception:
            pass

    def reset_defaults(self):
        self.fov.set(180); self.strength.set(95); self.scan_rate.set(240); self.min_area.set(6); self.custom_drop.set(12)
        self.on_drop_slider(12); self.save_config()
    def build_ui(self):
        self.bg_canvas = tk.Canvas(self.root, width=1060, height=710, bg=BG_VOID, highlightthickness=0)
        self.bg_canvas.place(x=0, y=0)

        top = tk.Frame(self.bg_canvas, bg=GLASS_DARK, highlightbackground=NEON_BLUE, highlightthickness=1)
        self.bg_canvas.create_window(530, 46, window=top, width=1016, height=62)
        top.pack_propagate(False)

        lt = tk.Frame(top, bg=GLASS_DARK); lt.pack(side="left", padx=18)
        tk.Label(lt, text="◈ NEXUS", bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 20, "bold")).pack(side="left")
        tk.Label(lt, text="AI", bg=GLASS_DARK, fg=NEON_CYAN, font=("Segoe UI", 20, "bold")).pack(side="left", padx=(4, 10))
        tk.Label(lt, text="V56 CORE", bg=INPUT_BG, fg=NEON_CYAN, font=("Segoe UI", 8, "bold"), padx=8, pady=3, highlightbackground=NEON_CYAN, highlightthickness=1).pack(side="left", padx=(0, 10))
        self.status_pill = tk.Label(lt, text="● متوقف", bg="#260D18", fg=RED_STOP, font=("Segoe UI", 9, "bold"), padx=12, pady=4, highlightbackground=RED_STOP, highlightthickness=1)
        self.status_pill.pack(side="left")

        rt = tk.Frame(top, bg=GLASS_DARK); rt.pack(side="right", padx=18)
        tk.Button(rt, text="■  إيقاف (F10)", bg=INPUT_BG, fg=RED_STOP, activebackground=RED_STOP, activeforeground=TEXT_WHITE, font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", padx=16, pady=6, highlightbackground=RED_STOP, highlightthickness=1, command=self.stop_tracker).pack(side="left", padx=(0, 10))
        tk.Button(rt, text="⚡  تشغيل التتبع (F6)", bg=NEON_CYAN, fg="#03131A", activebackground=NEON_BLUE, activeforeground="#03131A", font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", padx=20, pady=6, command=self.start_tracker).pack(side="left")

        left_p = tk.Frame(self.bg_canvas, bg=GLASS_DARK, highlightbackground=BORDER_DIM, highlightthickness=1)
        self.bg_canvas.create_window(272, 372, window=left_p, width=492, height=548)
        left_p.pack_propagate(False)

        lh = tk.Frame(left_p, bg=GLASS_DARK); lh.pack(fill="x", padx=18, pady=(12, 4))
        tk.Label(lh, text="⚙ NEURAL PARAMETERS", bg=GLASS_DARK, fg=NEON_CYAN, font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(lh, text="\u200Fإعدادات التتبع والأشرطة", bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 12, "bold")).pack(side="right")

        sliders_box = tk.Frame(left_p, bg=GLASS_CARD, highlightbackground=BORDER_DIM, highlightthickness=1)
        sliders_box.pack(fill="x", padx=14, pady=5)
        self.add_slider(sliders_box, "\u200Fالقوة وسرعة الالتصاق", self.strength, 10, 100, "%")
        self.add_slider(sliders_box, "\u200Fنطاق التتبع (FOV)", self.fov, 60, 400, "px")
        self.add_slider(sliders_box, "\u200Fأقل مساحة للعلامة", self.min_area, 3, 35, "px")
        self.add_slider(sliders_box, "\u200Fسرعة الفحص (FPS)", self.scan_rate, 60, 240, "FPS")
        tk.Frame(sliders_box, bg=GLASS_CARD, height=6).pack()

        opts_box = tk.Frame(left_p, bg=GLASS_CARD, highlightbackground=BORDER_DIM, highlightthickness=1)
        opts_box.pack(fill="x", padx=14, pady=6)
        fov_row = tk.Frame(opts_box, bg=GLASS_CARD); fov_row.pack(fill="x", padx=14, pady=(10, 6))
        self.circle_btn = tk.Button(fov_row, text="OFF  |  مطفأ", bg=INPUT_BG, fg=TEXT_MUTED, activebackground=NEON_CYAN, activeforeground="#000000", font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", width=14, pady=4, highlightbackground=BORDER_DIM, highlightthickness=1, command=self.toggle_circle)
        self.circle_btn.pack(side="left")
        tk.Label(fov_row, text="\u200Fدائرة النطاق البيضاء الشفافة (FOV)", bg=GLASS_CARD, fg=TEXT_WHITE, font=("Segoe UI", 10, "bold")).pack(side="right")
        tk.Frame(opts_box, bg=BORDER_DIM, height=1).pack(fill="x", padx=14, pady=4)
        tk.Checkbutton(opts_box, text="\u200Fتفعيل القفل التلقائي عند التصويب (كليك يمين)", variable=self.auto_aim_enabled, bg=GLASS_CARD, fg=TEXT_WHITE, selectcolor=INPUT_BG, activebackground=GLASS_CARD, activeforeground=NEON_CYAN, font=("Segoe UI", 10, "bold"), command=self.sync_all).pack(anchor="e", padx=14, pady=(4, 2))
        tk.Checkbutton(opts_box, text="\u200Fعرض إحداثيات الماوس والمسافة الحية", variable=self.mouse_monitor_enabled, bg=GLASS_CARD, fg=TEXT_WHITE, selectcolor=INPUT_BG, activebackground=GLASS_CARD, activeforeground=NEON_CYAN, font=("Segoe UI", 10, "bold"), command=self.sync_all).pack(anchor="e", padx=14, pady=(2, 10))

        hud_box = tk.Frame(left_p, bg=INPUT_BG, highlightbackground=NEON_CYAN, highlightthickness=1)
        hud_box.pack(fill="both", expand=True, padx=14, pady=(6, 12))
        self.hud_main = tk.Label(hud_box, text="في انتظار التشغيل...", bg=INPUT_BG, fg=NEON_CYAN, font=("Segoe UI", 12, "bold")); self.hud_main.pack(pady=(12, 2))
        self.hud_sub = tk.Label(hud_box, text="اضغط تشغيل التتبع أو F6", bg=INPUT_BG, fg=TEXT_WHITE, font=("Segoe UI", 9)); self.hud_sub.pack(pady=1)
        self.hud_mouse = tk.Label(hud_box, text="موقع الماوس: —  |  المسافة: —", bg=INPUT_BG, fg=NEON_PINK, font=("Segoe UI", 10, "bold")); self.hud_mouse.pack(pady=(4, 10))

        right_p = tk.Frame(self.bg_canvas, bg=GLASS_DARK, highlightbackground=BORDER_DIM, highlightthickness=1)
        self.bg_canvas.create_window(796, 372, window=right_p, width=480, height=548)
        right_p.pack_propagate(False)

        rh = tk.Frame(right_p, bg=GLASS_DARK); rh.pack(fill="x", padx=16, pady=(12, 4))
        self.zone_lbl = tk.Label(rh, text="المنطقة: الرأس", bg=INPUT_BG, fg=NEON_CYAN, font=("Segoe UI", 9, "bold"), padx=10, pady=3, highlightbackground=NEON_CYAN, highlightthickness=1); self.zone_lbl.pack(side="left")
        tk.Label(rh, text="\u200Fتحديد نقطة التصويب على المجسم 3D", bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 12, "bold")).pack(side="right")

        vis_card = tk.Frame(right_p, bg=GLASS_CARD, highlightbackground=BORDER_DIM, highlightthickness=1); vis_card.pack(fill="both", expand=True, padx=14, pady=(4, 12))
        d_row = tk.Frame(vis_card, bg=GLASS_CARD); d_row.pack(fill="x", padx=14, pady=(10, 4))
        self.drop_badge = tk.Label(d_row, text=f"{self.custom_drop.get()} px", bg=INPUT_BG, fg=NEON_PINK, font=("Segoe UI", 9, "bold"), width=7, pady=3, highlightbackground=NEON_PINK, highlightthickness=1); self.drop_badge.pack(side="left", padx=(0, 10))
        tk.Scale(d_row, from_=0, to=75, orient="horizontal", variable=self.custom_drop, showvalue=False, bg=GLASS_CARD, fg=NEON_PINK, troughcolor=INPUT_BG, highlightthickness=0, bd=0, sliderrelief="flat", activebackground=NEON_CYAN, command=self.on_drop_slider).pack(side="right", fill="x", expand=True)

        self.vis_canvas = tk.Canvas(vis_card, width=440, height=440, bg="#050814", highlightthickness=1, highlightbackground=NEON_BLUE, cursor="crosshair")
        self.vis_canvas.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        self.vis_canvas.bind("<Button-1>", self.on_canvas_click)
        self.vis_canvas.bind("<B1-Motion>", self.on_canvas_click)

        foot = tk.Frame(self.bg_canvas, bg=GLASS_DARK, highlightbackground=BORDER_DIM, highlightthickness=1)
        self.bg_canvas.create_window(530, 680, window=foot, width=1016, height=40)
        foot.pack_propagate(False)
        tk.Button(foot, text="💾 حفظ الإعدادات", bg=INPUT_BG, fg=NEON_CYAN, activebackground=NEON_CYAN, activeforeground="#000000", font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", padx=16, pady=3, highlightbackground=NEON_CYAN, highlightthickness=1, command=self.save_config).pack(side="right", padx=12, pady=4)
        tk.Button(foot, text="↺ إعادة الضبط", bg=INPUT_BG, fg=TEXT_MUTED, activebackground=RED_STOP, activeforeground=TEXT_WHITE, font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", padx=14, pady=3, highlightbackground=BORDER_DIM, highlightthickness=1, command=self.reset_defaults).pack(side="right", pady=4)
        self.footer_info = tk.Label(foot, text="F6 تشغيل التتبع  •  F10 إيقاف فوري  •  NEXUS CORE", bg=GLASS_DARK, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold")); self.footer_info.pack(side="left", padx=14)
        self.on_drop_slider(self.custom_drop.get())
    def animate_bg(self):
        c = self.bg_canvas
        c.delete("bg_fx")
        sp = 2.2 if self.is_running else 1.0
        self.anim_tick += 0.06 * sp
        for gx in range(40, 1060, 85):
            c.create_line(gx, 0, gx, 710, fill="#091124", tags="bg_fx")
        for gy in range(40, 710, 85):
            c.create_line(0, gy, 1060, gy, fill="#091124", tags="bg_fx")
        pts = []
        for x in range(0, 1080, 30):
            pts.extend([x, 355 + math.sin((x * 0.008) + self.anim_tick) * 48])
        c.create_line(*pts, fill="#0F2D4A", width=2, smooth=True, tags="bg_fx")
        n = len(self.particles)
        for i in range(n):
            p = self.particles[i]
            p["x"] += p["vx"] * sp; p["y"] += p["vy"] * sp
            if p["x"] <= 5 or p["x"] >= 1055: p["vx"] *= -1
            if p["y"] <= 5 or p["y"] >= 705: p["vy"] *= -1
            for j in range(i + 1, n):
                p2 = self.particles[j]
                if math.hypot(p["x"] - p2["x"], p["y"] - p2["y"]) < 140:
                    c.create_line(p["x"], p["y"], p2["x"], p2["y"], fill="#134E4A" if self.is_running else "#172554", width=1, tags="bg_fx")
            r = p["r"]
            c.create_oval(p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r, fill=NEON_CYAN if self.is_running and r > 2 else p["color"], outline="", tags="bg_fx")
        self.root.after(33, self.animate_bg)

    def add_slider(self, parent, title, var, min_v, max_v, unit):
        fr = tk.Frame(parent, bg=GLASS_CARD); fr.pack(fill="x", padx=14, pady=5)
        tp = tk.Frame(fr, bg=GLASS_CARD); tp.pack(fill="x")
        tk.Label(tp, text=title, bg=GLASS_CARD, fg=TEXT_WHITE, font=("Segoe UI", 9, "bold")).pack(side="right")
        bd = tk.Label(tp, text=f"{var.get()} {unit}", bg=INPUT_BG, fg=NEON_CYAN, font=("Segoe UI", 9, "bold"), width=8, pady=1, highlightbackground=BORDER_DIM, highlightthickness=1); bd.pack(side="left")
        tk.Scale(fr, from_=min_v, to=max_v, orient="horizontal", variable=var, showvalue=False, bg=GLASS_CARD, fg=NEON_CYAN, troughcolor=INPUT_BG, highlightthickness=0, bd=0, sliderrelief="flat", activebackground=TEXT_WHITE, command=lambda v, b=bd, u=unit: (b.config(text=f"{int(float(v))} {u}"), self.sync_all())).pack(fill="x", pady=(2, 0))

    def get_zone_name(self, px):
        if px <= 4: return "على العلامة مباشرة"
        elif px <= 16: return "الرأس"
        elif px <= 24: return "الرقبة"
        elif px <= 38: return "الصدر"
        elif px <= 54: return "البطن"
        else: return "الأرجل"

    def on_drop_slider(self, val):
        px = int(float(val))
        self.custom_drop.set(px)
        zone = self.get_zone_name(px)
        self.body_part.set(zone)
        self.drop_badge.config(text=f"{px} px")
        self.zone_lbl.config(text=f"المنطقة: {zone}")
        self.draw_3d_body(px)
        self.sync_all()

    def on_canvas_click(self, event):
        clamped_y = max(35, min(395, event.y))
        self.on_drop_slider(int(round(((clamped_y - 35) / 360.0) * 75)))

    def draw_3d_body(self, px_drop):
        c = self.vis_canvas; c.delete("all"); cx = 218
        for gx in range(25, 425, 35): c.create_line(gx, 10, gx, 430, fill="#0A1226")
        for gy in range(20, 430, 35): c.create_line(15, gy, 420, gy, fill="#0A1226")
        for i in range(-5, 6): c.create_line(cx + i * 26, 375, cx + i * 52, 420, fill="#112240")
        c.create_oval(cx - 110, 380, cx + 110, 418, outline=NEON_PURPLE, width=1)
        c.create_oval(cx - 82, 387, cx + 82, 411, outline=NEON_CYAN, width=2)
        c.create_polygon(cx, 20, cx + 9, 31, cx, 42, cx - 9, 31, fill=NEON_CYAN, outline=TEXT_WHITE)
        c.create_polygon(cx - 24, 102, cx - 10, 88, cx + 10, 88, cx + 24, 102, cx + 36, 114, cx - 36, 114, fill="#0D253F", outline=NEON_BLUE, width=1)
        c.create_oval(cx - 22, 46, cx + 22, 90, fill="#0B1F36", outline=NEON_CYAN, width=2)
        c.create_polygon(cx - 16, 62, cx + 16, 62, cx + 12, 74, cx - 12, 74, fill=NEON_CYAN, outline=TEXT_WHITE, width=1)
        c.create_polygon(cx - 60, 114, cx + 60, 114, cx + 46, 174, cx + 32, 226, cx - 32, 226, cx - 46, 174, fill="#091A2E", outline=NEON_BLUE, width=2, smooth=True)
        c.create_polygon(cx - 48, 120, cx - 4, 120, cx - 5, 160, cx - 40, 156, fill="#103252", outline=NEON_CYAN, width=1, smooth=True)
        c.create_polygon(cx + 48, 120, cx + 4, 120, cx + 5, 160, cx + 40, 156, fill="#103252", outline=NEON_CYAN, width=1, smooth=True)
        c.create_oval(cx - 8, 134, cx + 8, 150, fill=NEON_CYAN, outline=TEXT_WHITE, width=1)
        for row in range(3):
            ay1 = 166 + row * 18
            c.create_rectangle(cx - 19, ay1, cx - 3, ay1 + 13, fill="#0E2C47", outline=NEON_BLUE, width=1)
            c.create_rectangle(cx + 3, ay1, cx + 19, ay1 + 13, fill="#0E2C47", outline=NEON_BLUE, width=1)
        c.create_oval(cx - 72, 108, cx - 42, 140, fill="#103252", outline=NEON_CYAN, width=2)
        c.create_polygon(cx - 68, 136, cx - 48, 138, cx - 54, 182, cx - 74, 178, fill="#0B1F36", outline=NEON_BLUE, width=1, smooth=True)
        c.create_polygon(cx - 72, 180, cx - 55, 182, cx - 62, 228, cx - 76, 224, fill="#091A2E", outline=NEON_BLUE, width=1, smooth=True)
        c.create_oval(cx + 42, 108, cx + 72, 140, fill="#103252", outline=NEON_CYAN, width=2)
        c.create_polygon(cx + 68, 136, cx + 48, 138, cx + 54, 182, cx + 74, 178, fill="#0B1F36", outline=NEON_BLUE, width=1, smooth=True)
        c.create_polygon(cx + 72, 180, cx + 55, 182, cx + 62, 228, cx + 76, 224, fill="#091A2E", outline=NEON_BLUE, width=1, smooth=True)
        c.create_polygon(cx - 32, 226, cx + 32, 226, cx + 26, 250, cx - 26, 250, fill="#081526", outline=NEON_BLUE)
        c.create_polygon(cx - 34, 246, cx - 6, 246, cx - 9, 316, cx - 36, 316, fill="#0B1F36", outline=NEON_BLUE, width=2, smooth=True)
        c.create_polygon(cx + 34, 246, cx + 6, 246, cx + 9, 316, cx + 36, 316, fill="#0B1F36", outline=NEON_BLUE, width=2, smooth=True)
        c.create_polygon(cx - 33, 316, cx - 10, 316, cx - 14, 392, cx - 30, 392, fill="#091A2E", outline=NEON_BLUE, width=2, smooth=True)
        c.create_polygon(cx + 33, 316, cx + 10, 316, cx + 14, 392, cx + 30, 392, fill="#091A2E", outline=NEON_BLUE, width=2, smooth=True)
        ty = 35 + int((px_drop / 75.0) * 360)
        c.create_line(cx + 75, 35, cx + 135, 35, fill=TEXT_MUTED, dash=(3, 3))
        c.create_line(cx, ty, cx + 135, ty, fill=NEON_PINK, width=1, dash=(4, 2))
        c.create_line(cx + 125, 35, cx + 125, ty, fill=TEXT_WHITE, width=2)
        mid_y = max(48, (35 + ty) // 2)
        c.create_rectangle(cx + 133, mid_y - 11, cx + 188, mid_y + 11, fill=INPUT_BG, outline=NEON_PINK, width=1)
        c.create_text(cx + 160, mid_y, text=f"{px_drop} px", fill=NEON_CYAN, font=("Segoe UI", 9, "bold"))
        c.create_oval(cx - 19, ty - 19, cx + 19, ty + 19, outline=NEON_PINK, width=1, dash=(3, 3))
        c.create_oval(cx - 11, ty - 11, cx + 11, ty + 11, outline=NEON_PINK, width=2)
        c.create_line(cx - 25, ty, cx + 25, ty, fill=NEON_PINK, width=1)
        c.create_line(cx, ty - 25, cx, ty + 25, fill=NEON_PINK, width=1)
        c.create_oval(cx - 4, ty - 4, cx + 4, ty + 4, fill=NEON_PINK, outline=TEXT_WHITE)

    def toggle_circle(self):
        active = self.overlay.toggle(self.fov.get())
        self.circle_btn.config(text="ON  |  مفعّل" if active else "OFF  |  مطفأ", bg=NEON_CYAN if active else INPUT_BG, fg="#03131A" if active else TEXT_MUTED, highlightbackground=NEON_CYAN if active else BORDER_DIM)

    def sync_all(self):
        self.tracker.sync_config(self)
        with self.tracker.lock:
            self.tracker.cfg["custom_drop"] = self.custom_drop.get()
        if self.overlay.visible:
            self.overlay.update_circle(self.fov.get())

    def start_tracker(self):
        self.is_running = True; self.sync_all(); self.tracker.start()
        self.status_pill.config(text="● مفعل ويعمل الآن", bg="#062922", fg=GREEN_OK, highlightbackground=GREEN_OK)

    def stop_tracker(self):
        self.is_running = False; self.tracker.stop()
        self.status_pill.config(text="● متوقف", bg="#260D18", fg=RED_STOP, highlightbackground=RED_STOP)

    def bind_keys(self):
        self.root.bind("<F6>", lambda e: self.start_tracker())
        self.root.bind("<F10>", lambda e: self.stop_tracker())
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        self.tracker.stop(); self.save_config(); self.root.destroy()

    def update_loop(self):
        with self.tracker.lock:
            t, sub, m = self.tracker.status
        self.hud_main.config(text=t); self.hud_sub.config(text=sub); self.hud_mouse.config(text=m)
        self.root.after(100, self.update_loop)

if __name__ == "__main__":
    root = tk.Tk()
    app = NexusSplitUI(root)
    root.mainloop()
