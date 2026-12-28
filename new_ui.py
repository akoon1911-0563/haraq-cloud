import tkinter as tk
import json, os, ctypes, math, random
from tracker import HighSpeedTracker, BODY_DROP_PIXELS

CONFIG_FILE = "nexus_config.json"

BG_DEEP = "#070312"
GLASS_DARK = "#120826"
GLASS_CARD = "#1A0C36"
INPUT_DARK = "#231047"
NEON_PINK = "#F0249B"
NEON_VIOLET = "#9333EA"
NEON_CYAN = "#38BDF8"
TEXT_WHITE = "#FFFFFF"
TEXT_SOFT = "#C4B5FD"
GREEN_NEON = "#10B981"
RED_NEON = "#F43F5E"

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
            self.canvas.create_oval(
                self.cx - radius, self.cy - radius,
                self.cx + radius, self.cy + radius,
                outline="#FFFFFF", width=2
            )

    def toggle(self, radius):
        self.visible = not self.visible
        if self.visible:
            self.win.deiconify()
            self.update_circle(radius)
        else:
            self.win.withdraw()
        return self.visible

class CustomGlowingSlider(tk.Canvas):
    def __init__(self, parent, var, min_v, max_v, unit, bg_color, on_change=None, width=320):
        super().__init__(parent, width=width, height=34, bg=bg_color, highlightthickness=0, cursor="hand2")
        self.var = var
        self.min_v = min_v
        self.max_v = max_v
        self.unit = unit
        self.on_change = on_change
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self.on_drag)
        self.bind("<B1-Motion>", self.on_drag)

    def on_drag(self, event):
        w = max(120, self.winfo_width())
        ratio = max(0.0, min(1.0, (event.x - 74) / float(w - 86)))
        val = int(round(self.min_v + ratio * (self.max_v - self.min_v)))
        self.var.set(val)
        self.redraw()
        if self.on_change:
            self.on_change(val)

    def redraw(self):
        self.delete("all")
        w, h = max(120, self.winfo_width()), 34
        cy = h // 2
        val = self.var.get()
        ratio = (val - self.min_v) / float(max(1, self.max_v - self.min_v))

        self.create_rectangle(2, 5, 62, h - 5, fill=INPUT_DARK, outline=NEON_PINK, width=1)
        self.create_text(32, cy, text=f"{val} {self.unit}", fill=TEXT_WHITE, font=("Segoe UI", 9, "bold"))

        kx = 74 + ratio * (w - 86)
        self.create_line(74, cy, w - 12, cy, fill="#2A1752", width=5, capstyle="round")
        self.create_line(74, cy, kx, cy, fill=NEON_VIOLET, width=5, capstyle="round")
        self.create_line(74, cy, kx, cy, fill=NEON_PINK, width=2, capstyle="round")

        self.create_oval(kx - 9, cy - 9, kx + 9, cy + 9, fill="#4C1D95", outline=NEON_PINK, width=1)
        self.create_oval(kx - 7, cy - 7, kx + 7, cy + 7, fill="#FFFFFF", outline="")
class NexusCyberUI:
    def __init__(self, root):
        self.root = root
        self.root.title("NEXUS AI — V7 Plasma Glass")
        self.root.geometry("1060x710")
        self.root.configure(bg=BG_DEEP)
        self.root.resizable(False, False)

        self.bg_canvas = tk.Canvas(self.root, width=1060, height=710, bg=BG_DEEP, highlightthickness=0)
        self.bg_canvas.place(x=0, y=0)
        self.anim_phase = 0.0
        self.particles = [
            [random.randint(0, 1060), random.randint(0, 710), random.uniform(0.5, 1.4),
             random.choice([NEON_PINK, NEON_VIOLET, "#E879F9", "#FFFFFF"])]
            for _ in range(45)
        ]

        self.tracker = HighSpeedTracker()
        self.overlay = FOVOverlay(root)
        self.saved = self.load_config()

        self.fov = tk.IntVar(value=self.saved.get("fov", 180))
        self.strength = tk.IntVar(value=self.saved.get("strength", 95))
        self.scan_rate = tk.IntVar(value=self.saved.get("scan_rate", 240))
        self.min_area = tk.IntVar(value=self.saved.get("min_area", 6))
        self.target_mode = tk.StringVar(value=self.saved.get("target_mode", "MODERN 4"))
        self.body_part = tk.StringVar(value=self.saved.get("body_part", "الرأس"))
        self.custom_drop = tk.IntVar(value=self.saved.get("custom_drop", 12))
        self.auto_aim_enabled = tk.BooleanVar(value=self.saved.get("auto_aim", True))
        self.mouse_monitor_enabled = tk.BooleanVar(value=self.saved.get("mouse_monitor", True))

        self.sliders = []
        self.build_ui()
        self.bind_keys()
        self.sync_all()
        self.animate_background()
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
        data = {
            "fov": self.fov.get(), "strength": self.strength.get(),
            "scan_rate": self.scan_rate.get(), "min_area": self.min_area.get(),
            "target_mode": self.target_mode.get(), "body_part": self.body_part.get(),
            "custom_drop": self.custom_drop.get(),
            "auto_aim": self.auto_aim_enabled.get(), "mouse_monitor": self.mouse_monitor_enabled.get()
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.footer_info.config(text="✔ تم حفظ الإعدادات بنجاح | إيقاف F10 • بدء F6", fg=GREEN_NEON)
            self.root.after(2200, lambda: self.footer_info.config(text="إيقاف F10 • بدء F6 • حفظ تلقائي للإعدادات", fg=TEXT_SOFT))
        except Exception:
            pass

    def reset_defaults(self):
        self.fov.set(180); self.strength.set(95); self.scan_rate.set(240)
        self.min_area.set(6); self.custom_drop.set(12)
        for s in self.sliders:
            s.redraw()
        self.on_drop_slider(12); self.save_config()

    def build_ui(self):
        top_bar = tk.Frame(self.root, bg=BG_DEEP, height=72)
        top_bar.pack(fill="x", padx=22, pady=(10, 6))
        top_bar.pack_propagate(False)

        left_top = tk.Frame(top_bar, bg=BG_DEEP)
        left_top.pack(side="left", padx=6)
        tk.Label(left_top, text="NEXUS AI", bg=BG_DEEP, fg=TEXT_WHITE, font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(left_top, text=" V7 ", bg=INPUT_DARK, fg=NEON_PINK, font=("Segoe UI", 11, "bold"),
                 padx=8, pady=2, highlightbackground=NEON_PINK, highlightthickness=1).pack(side="left", padx=10)

        self.status_pill = tk.Label(
            left_top, text="● متوقف", bg="#240C24", fg=RED_NEON,
            font=("Segoe UI", 9, "bold"), padx=12, pady=4,
            highlightbackground=RED_NEON, highlightthickness=1
        )
        self.status_pill.pack(side="left", padx=6)

        right_top = tk.Frame(top_bar, bg=BG_DEEP)
        right_top.pack(side="right", padx=6)

        tk.Button(
            right_top, text="■  إيقاف (F10)", bg=GLASS_DARK, fg=TEXT_SOFT,
            activebackground=RED_NEON, activeforeground=TEXT_WHITE,
            font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
            padx=18, pady=7, highlightbackground=NEON_VIOLET, highlightthickness=1,
            command=self.stop_tracker
        ).pack(side="left", padx=(0, 10))

        tk.Button(
            right_top, text="▶  بدء التتبع (F6)", bg=NEON_PINK, fg=TEXT_WHITE,
            activebackground="#DB2777", activeforeground=TEXT_WHITE,
            font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
            padx=22, pady=7, command=self.start_tracker
        ).pack(side="left")

        cols = tk.Frame(self.root, bg=BG_DEEP)
        cols.pack(fill="both", expand=True, padx=22, pady=2)

        left_panel = tk.Frame(cols, bg=GLASS_DARK, width=510, highlightbackground=NEON_PINK, highlightthickness=1)
        left_panel.pack(side="left", fill="both", expand=True, padx=(0, 12))
        left_panel.pack_propagate(False)

        l_head = tk.Frame(left_panel, bg=GLASS_DARK)
        l_head.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(l_head, text="✦", bg=GLASS_DARK, fg=NEON_PINK, font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(l_head, text="\u200Fإعدادات التتبع", bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 14, "bold")).pack(side="right")
        tk.Frame(left_panel, bg=NEON_VIOLET, height=1).pack(fill="x", padx=18, pady=(2, 8))

        self.add_glow_slider(left_panel, "\u200Fالقوة وسرعة الالتصاق", self.strength, 10, 100, "%")
        self.add_glow_slider(left_panel, "\u200Fنطاق التتبع (FOV)", self.fov, 60, 400, "px")
        self.add_glow_slider(left_panel, "\u200Fأقل مساحة للعلامة", self.min_area, 3, 35, "px")
        self.add_glow_slider(left_panel, "\u200Fسرعة الفحص (FPS)", self.scan_rate, 60, 240, "FPS")

        fov_box = tk.Frame(left_panel, bg=GLASS_CARD, highlightbackground=NEON_VIOLET, highlightthickness=1)
        fov_box.pack(fill="x", padx=18, pady=(10, 6))

        self.circle_btn = tk.Button(
            fov_box, text="OFF  |  مطفأ", bg=INPUT_DARK, fg=TEXT_SOFT,
            activebackground="#FFFFFF", activeforeground="#000000",
            font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2",
            width=14, pady=5, highlightbackground=NEON_PINK, highlightthickness=1,
            command=self.toggle_circle
        )
        self.circle_btn.pack(side="left", padx=12, pady=8)

        tk.Label(
            fov_box, text="\u200Fدائرة النطاق البيضاء الشفافة (FOV)",
            bg=GLASS_CARD, fg=TEXT_WHITE, font=("Segoe UI", 10, "bold")
        ).pack(side="right", padx=12)

        opts_box = tk.Frame(left_panel, bg=GLASS_CARD, highlightbackground=NEON_VIOLET, highlightthickness=1)
        opts_box.pack(fill="x", padx=18, pady=6)

        tk.Checkbutton(
            opts_box, text="\u200Fتفعيل القفل التلقائي عند التصويب (كليك يمين)",
            variable=self.auto_aim_enabled, bg=GLASS_CARD, fg=TEXT_WHITE,
            selectcolor=INPUT_DARK, activebackground=GLASS_CARD, activeforeground=NEON_PINK,
            font=("Segoe UI", 10, "bold"), command=self.sync_all
        ).pack(anchor="e", padx=12, pady=(8, 2))

        tk.Checkbutton(
            opts_box, text="\u200Fعرض إحداثيات الماوس والمسافة الحية",
            variable=self.mouse_monitor_enabled, bg=GLASS_CARD, fg=TEXT_WHITE,
            selectcolor=INPUT_DARK, activebackground=GLASS_CARD, activeforeground=NEON_PINK,
            font=("Segoe UI", 10, "bold"), command=self.sync_all
        ).pack(anchor="e", padx=12, pady=(2, 8))

        hud_card = tk.Frame(left_panel, bg=INPUT_DARK, highlightbackground=NEON_PINK, highlightthickness=1)
        hud_card.pack(fill="both", expand=True, padx=18, pady=(6, 14))

        self.hud_main = tk.Label(hud_card, text="في انتظار التشغيل...", bg=INPUT_DARK, fg=NEON_CYAN, font=("Segoe UI", 11, "bold"))
        self.hud_main.pack(pady=(10, 2))
        self.hud_sub = tk.Label(hud_card, text="اضغط بدء التتبع أو F6", bg=INPUT_DARK, fg=TEXT_WHITE, font=("Segoe UI", 9))
        self.hud_sub.pack(pady=1)
        self.hud_mouse = tk.Label(hud_card, text="موقع الماوس: —  |  المسافة: —", bg=INPUT_DARK, fg=NEON_PINK, font=("Segoe UI", 9, "bold"))
        self.hud_mouse.pack(pady=(2, 8))
        right_panel = tk.Frame(cols, bg=GLASS_DARK, width=490, highlightbackground=NEON_VIOLET, highlightthickness=1)
        right_panel.pack(side="right", fill="both", expand=True, padx=(12, 0))
        right_panel.pack_propagate(False)

        r_head = tk.Frame(right_panel, bg=GLASS_DARK)
        r_head.pack(fill="x", padx=18, pady=(14, 4))
        self.zone_lbl = tk.Label(
            r_head, text="المنطقة: الرأس", bg=INPUT_DARK, fg=NEON_PINK,
            font=("Segoe UI", 9, "bold"), padx=10, pady=3,
            highlightbackground=NEON_PINK, highlightthickness=1
        )
        self.zone_lbl.pack(side="left")
        tk.Label(r_head, text="\u200Fمعاينة النزول وتحديد الطلق 3D", bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 14, "bold")).pack(side="right")
        tk.Frame(right_panel, bg=NEON_PINK, height=1).pack(fill="x", padx=18, pady=(2, 8))

        drop_slider = CustomGlowingSlider(right_panel, self.custom_drop, 0, 75, "px", GLASS_DARK, on_change=self.on_drop_slider, width=450)
        drop_slider.pack(fill="x", padx=18, pady=(2, 6))
        self.sliders.append(drop_slider)

        self.vis_canvas = tk.Canvas(right_panel, width=450, height=470, bg="#0C061C", highlightthickness=1, highlightbackground=NEON_VIOLET, cursor="crosshair")
        self.vis_canvas.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self.vis_canvas.bind("<Button-1>", self.on_canvas_click)
        self.vis_canvas.bind("<B1-Motion>", self.on_canvas_click)

        footer = tk.Frame(self.root, bg=BG_DEEP, height=44)
        footer.pack(fill="x", padx=22, pady=(4, 10))
        tk.Button(
            footer, text="حفظ الإعدادات", bg=INPUT_DARK, fg=TEXT_WHITE,
            activebackground=NEON_PINK, font=("Segoe UI", 9, "bold"),
            relief="flat", cursor="hand2", padx=18, pady=5,
            highlightbackground=NEON_PINK, highlightthickness=1, command=self.save_config
        ).pack(side="right")

        tk.Button(
            footer, text="إعادة الضبط", bg=INPUT_DARK, fg=TEXT_SOFT,
            activebackground=NEON_VIOLET, font=("Segoe UI", 9, "bold"),
            relief="flat", cursor="hand2", padx=14, pady=5,
            highlightbackground=NEON_VIOLET, highlightthickness=1, command=self.reset_defaults
        ).pack(side="right", padx=10)

        self.footer_info = tk.Label(footer, text="إيقاف F10 • بدء F6 • حفظ تلقائي للإعدادات", bg=BG_DEEP, fg=TEXT_SOFT, font=("Segoe UI", 9))
        self.footer_info.pack(side="left")

        self.on_drop_slider(self.custom_drop.get())

    def add_glow_slider(self, parent, title, var, min_v, max_v, unit):
        tk.Label(parent, text=title, bg=GLASS_DARK, fg=TEXT_WHITE, font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=18, pady=(4, 0))
        sl = CustomGlowingSlider(parent, var, min_v, max_v, unit, GLASS_DARK, on_change=lambda v: self.sync_all(), width=470)
        sl.pack(fill="x", padx=18, pady=(0, 4))
        self.sliders.append(sl)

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
        self.zone_lbl.config(text=f"المنطقة: {zone}")
        for s in self.sliders:
            if s.var == self.custom_drop: s.redraw()
        self.draw_3d_body(px)
        self.sync_all()

    def on_canvas_click(self, event):
        clamped_y = max(35, min(415, event.y))
        px = int(round(((clamped_y - 35) / 380.0) * 75))
        self.on_drop_slider(px)

    def draw_3d_body(self, px_drop):
        c = self.vis_canvas; c.delete("all"); cx = 225
        for gx in range(25, 440, 35): c.create_line(gx, 10, gx, 450, fill="#160C30")
        for gy in range(20, 450, 35): c.create_line(15, gy, 435, gy, fill="#160C30")
        for i in range(-5, 6): c.create_line(cx + i * 26, 395, cx + i * 52, 440, fill="#24124D")
        c.create_oval(cx - 105, 402, cx + 105, 436, outline=NEON_PINK, width=1)
        c.create_oval(cx - 80, 408, cx + 80, 430, outline=NEON_CYAN, width=2)
        c.create_polygon(cx, 20, cx + 8, 30, cx, 40, cx - 8, 30, fill=NEON_PINK, outline=TEXT_WHITE)
        c.create_polygon(cx - 24, 105, cx - 10, 90, cx + 10, 90, cx + 24, 105, cx + 36, 118, cx - 36, 118, fill="#172554", outline=NEON_CYAN, width=1)
        c.create_oval(cx - 22, 46, cx + 22, 92, fill="#1E1B4B", outline=NEON_CYAN, width=2)
        c.create_polygon(cx - 16, 63, cx + 16, 63, cx + 12, 75, cx - 12, 75, fill=NEON_PINK, outline=TEXT_WHITE, width=1)
        c.create_polygon(cx - 60, 118, cx + 60, 118, cx + 46, 180, cx + 32, 235, cx - 32, 235, cx - 46, 180, fill="#172554", outline=NEON_CYAN, width=2, smooth=True)
        c.create_polygon(cx - 48, 124, cx - 4, 124, cx - 5, 166, cx - 40, 162, fill="#1D4ED8", outline="#60A5FA", width=1, smooth=True)
        c.create_polygon(cx + 48, 124, cx + 4, 124, cx + 5, 166, cx + 40, 162, fill="#1D4ED8", outline="#60A5FA", width=1, smooth=True)
        c.create_oval(cx - 8, 138, cx + 8, 154, fill=NEON_PINK, outline=TEXT_WHITE, width=1)
        for row in range(3):
            ay1 = 172 + row * 19
            c.create_rectangle(cx - 19, ay1, cx - 3, ay1 + 14, fill="#1E3A8A", outline="#60A5FA", width=1)
            c.create_rectangle(cx + 3, ay1, cx + 19, ay1 + 14, fill="#1E3A8A", outline="#60A5FA", width=1)
        c.create_oval(cx - 72, 112, cx - 42, 144, fill="#1D4ED8", outline=NEON_CYAN, width=2)
        c.create_polygon(cx - 68, 140, cx - 48, 142, cx - 54, 188, cx - 74, 184, fill="#172554", outline=NEON_CYAN, width=1, smooth=True)
        c.create_polygon(cx - 72, 186, cx - 55, 188, cx - 62, 236, cx - 76, 232, fill="#1E1B4B", outline=NEON_CYAN, width=1, smooth=True)
        c.create_oval(cx + 42, 112, cx + 72, 144, fill="#1D4ED8", outline=NEON_CYAN, width=2)
        c.create_polygon(cx + 68, 140, cx + 48, 142, cx + 54, 188, cx + 74, 184, fill="#172554", outline=NEON_CYAN, width=1, smooth=True)
        c.create_polygon(cx + 72, 186, cx + 55, 188, cx + 62, 236, cx + 76, 232, fill="#1E1B4B", outline=NEON_CYAN, width=1, smooth=True)
        c.create_polygon(cx - 32, 235, cx + 32, 235, cx + 26, 260, cx - 26, 260, fill="#1E1B4B", outline=NEON_CYAN)
        c.create_polygon(cx - 34, 256, cx - 6, 256, cx - 9, 328, cx - 36, 328, fill="#172554", outline=NEON_CYAN, width=2, smooth=True)
        c.create_polygon(cx + 34, 256, cx + 6, 256, cx + 9, 328, cx + 36, 328, fill="#172554", outline=NEON_CYAN, width=2, smooth=True)
        c.create_polygon(cx - 33, 328, cx - 10, 328, cx - 14, 412, cx - 30, 412, fill="#1E1B4B", outline=NEON_CYAN, width=2, smooth=True)
        c.create_polygon(cx + 33, 328, cx + 10, 328, cx + 14, 412, cx + 30, 412, fill="#1E1B4B", outline=NEON_CYAN, width=2, smooth=True)
        ty = 35 + int((px_drop / 75.0) * 380)
        c.create_line(cx + 70, 35, cx + 135, 35, fill=TEXT_SOFT, dash=(3, 3))
        c.create_line(cx, ty, cx + 135, ty, fill=NEON_PINK, width=1, dash=(4, 2))
        c.create_line(cx + 125, 35, cx + 125, ty, fill=TEXT_WHITE, width=2)
        mid_y = max(48, (35 + ty) // 2)
        c.create_rectangle(cx + 133, mid_y - 11, cx + 188, mid_y + 11, fill=INPUT_DARK, outline=NEON_PINK, width=1)
        c.create_text(cx + 160, mid_y, text=f"{px_drop} px", fill=TEXT_WHITE, font=("Segoe UI", 9, "bold"))
        c.create_oval(cx - 16, ty - 16, cx + 16, ty + 16, outline=NEON_PINK, width=1, dash=(3, 3))
        c.create_oval(cx - 10, ty - 10, cx + 10, ty + 10, outline=NEON_PINK, width=2)
        c.create_line(cx - 22, ty, cx + 22, ty, fill=NEON_PINK, width=1)
        c.create_line(cx, ty - 22, cx, ty + 22, fill=NEON_PINK, width=1)
        c.create_oval(cx - 4, ty - 4, cx + 4, ty + 4, fill=NEON_PINK, outline=TEXT_WHITE)

    def animate_background(self):
        if not getattr(self.tracker, "running", False):
            c = self.bg_canvas; c.delete("all"); self.anim_phase += 0.05
            pts1 = [0, 0]
            pts2 = [0, 0]
            for x in range(0, 1080, 40):
                pts1.extend([x, 95 + int(32 * math.sin(x * 0.008 + self.anim_phase))])
                pts2.extend([x, 125 + int(28 * math.cos(x * 0.006 - self.anim_phase * 0.8))])
            pts1.extend([1060, 0]); pts2.extend([1060, 0])
            c.create_polygon(pts1, fill="#2E0B4E", outline="", smooth=True)
            c.create_polygon(pts2, fill="#581158", outline="", smooth=True)
            r_glow = 240 + int(40 * math.sin(self.anim_phase))
            c.create_oval(530 - r_glow, 360 - r_glow, 530 + r_glow, 360 + r_glow, fill="#1E0B3B", outline="")
            for p in self.particles:
                p[1] -= p[2]; p[0] += math.sin(self.anim_phase + p[1] * 0.02) * 0.5
                if p[1] < -10: p[1], p[0] = 720, random.randint(0, 1060)
                sz = 2 if p[2] < 1.0 else 3
                c.create_oval(p[0], p[1], p[0] + sz, p[1] + sz, fill=p[3], outline="")
        self.root.after(45, self.animate_background)

    def bind_keys(self):
        self.root.bind("<F6>", lambda e: self.start_tracker())
        self.root.bind("<F10>", lambda e: self.stop_tracker())
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        self.tracker.stop()
        self.save_config()
        self.root.destroy()

    def update_loop(self):
        with self.tracker.lock:
            t, sub, m = self.tracker.status
        self.hud_main.config(text=t)
        self.hud_sub.config(text=sub)
        self.hud_mouse.config(text=m)
        self.root.after(100, self.update_loop)

if __name__ == "__main__":
    root = tk.Tk()
    app = NexusCyberUI(root)
    root.mainloop()