import tkinter as tk
import json, os, ctypes, math, random
from tracker import HighSpeedTracker, BODY_DROP_PIXELS

CONFIG_FILE = "nexus_config.json"
BG_MAIN = "#06080F"; PANEL_BG = "#0D111C"; CARD_BG = "#141A2B"; INPUT_BG = "#1C243B"
ICE_CYAN = "#00F0FF"; ROYAL_BLUE = "#3B82F6"; LASER_RED = "#FF2E63"; TEXT_MAIN = "#F8FAFC"
TEXT_DIM = "#8A99B8"; EMERALD = "#10B981"; AMBER = "#F59E0B"

class FOVOverlay:
    def __init__(self, root):
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", "black")
        self.win.attributes("-alpha", 0.32)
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
            self.win.deiconify(); self.update_circle(radius)
        else:
            self.win.withdraw()
        return self.visible

class CyberBarSlider(tk.Canvas):
    def __init__(self, parent, var, min_v, max_v, unit, bg_c, on_change=None, width=320):
        super().__init__(parent, width=width, height=32, bg=bg_c, highlightthickness=0, cursor="hand2")
        self.var, self.min_v, self.max_v, self.unit, self.on_change = var, min_v, max_v, unit, on_change
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self.on_drag)
        self.bind("<B1-Motion>", self.on_drag)

    def on_drag(self, event):
        w = max(120, self.winfo_width())
        ratio = max(0.0, min(1.0, (event.x - 72) / float(w - 84)))
        val = int(round(self.min_v + ratio * (self.max_v - self.min_v)))
        self.var.set(val); self.redraw()
        if self.on_change: self.on_change(val)

    def redraw(self):
        self.delete("all")
        w, h = max(120, self.winfo_width()), 32
        cy = h // 2
        val = self.var.get()
        ratio = (val - self.min_v) / float(max(1, self.max_v - self.min_v))
        self.create_rectangle(2, 4, 60, h - 4, fill=INPUT_BG, outline=ICE_CYAN, width=1)
        self.create_text(31, cy, text=f"{val} {self.unit}", fill=ICE_CYAN, font=("Consolas", 9, "bold"))
        kx = 72 + ratio * (w - 84)
        self.create_line(72, cy, w - 12, cy, fill="#1E293B", width=6, capstyle="round")
        self.create_line(72, cy, kx, cy, fill=ROYAL_BLUE, width=6, capstyle="round")
        self.create_line(72, cy, kx, cy, fill=ICE_CYAN, width=2, capstyle="round")
        self.create_oval(kx - 8, cy - 8, kx + 8, cy + 8, fill="#0F172A", outline=ICE_CYAN, width=2)
        self.create_oval(kx - 4, cy - 4, kx + 4, cy + 4, fill="#FFFFFF", outline="")

class NexusV9UI:
    def __init__(self, root):
        self.root = root
        self.root.title("NEXUS AI — STEALTH CARBON V9")
        self.root.geometry("1060x710")
        self.root.configure(bg=BG_MAIN)
        self.root.resizable(False, False)
        self.bg_canvas = tk.Canvas(self.root, width=1060, height=710, bg=BG_MAIN, highlightthickness=0)
        self.bg_canvas.place(x=0, y=0)
        self.phase = 0.0
        self.nodes = [[random.randint(0, 1060), random.randint(0, 710), random.uniform(-0.6, 0.6), random.uniform(-0.6, 0.6)] for _ in range(32)]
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
        self.build_ui(); self.bind_keys(); self.sync_all(); self.animate_bg(); self.update_loop()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f: return json.load(f)
            except Exception: pass
        return {}

    def save_config(self):
        data = {"fov": self.fov.get(), "strength": self.strength.get(), "scan_rate": self.scan_rate.get(), "min_area": self.min_area.get(), "target_mode": self.target_mode.get(), "body_part": self.body_part.get(), "custom_drop": self.custom_drop.get(), "auto_aim": self.auto_aim_enabled.get(), "mouse_monitor": self.mouse_monitor_enabled.get()}
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
            self.footer_info.config(text="✔ تم حفظ الإعدادات | إيقاف F10 • بدء F6", fg=EMERALD)
            self.root.after(2200, lambda: self.footer_info.config(text="إيقاف F10 • بدء F6 • حفظ تلقائي للإعدادات", fg=TEXT_DIM))
        except Exception: pass

    def reset_defaults(self):
        self.fov.set(180); self.strength.set(95); self.scan_rate.set(240); self.min_area.set(6); self.custom_drop.set(12)
        for s in self.sliders: s.redraw()
        self.on_drop_slider(12); self.save_config()

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG_MAIN, height=70); top.pack(fill="x", padx=22, pady=(10, 6)); top.pack_propagate(False)
        lt = tk.Frame(top, bg=BG_MAIN); lt.pack(side="left", padx=6)
        tk.Label(lt, text="NEXUS", bg=BG_MAIN, fg=TEXT_MAIN, font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(lt, text="CARBON V9", bg=INPUT_BG, fg=ICE_CYAN, font=("Consolas", 10, "bold"), padx=8, pady=3, highlightbackground=ICE_CYAN, highlightthickness=1).pack(side="left", padx=10)
        self.status_pill = tk.Label(lt, text="● متوقف", bg="#261018", fg=LASER_RED, font=("Segoe UI", 9, "bold"), padx=12, pady=4, highlightbackground=LASER_RED, highlightthickness=1); self.status_pill.pack(side="left", padx=4)

        rt = tk.Frame(top, bg=BG_MAIN); rt.pack(side="right", padx=6)
        tk.Button(rt, text="■  إيقاف (F10)", bg=PANEL_BG, fg=TEXT_DIM, activebackground=LASER_RED, activeforeground=TEXT_MAIN, font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", padx=16, pady=7, highlightbackground="#334155", highlightthickness=1, command=self.stop_tracker).pack(side="left", padx=(0, 10))
        tk.Button(rt, text="▶  تشغيل النظام (F6)", bg=ICE_CYAN, fg="#041017", activebackground="#06B6D4", activeforeground=TEXT_MAIN, font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", padx=20, pady=7, command=self.start_tracker).pack(side="left")

        cols = tk.Frame(self.root, bg=BG_MAIN); cols.pack(fill="both", expand=True, padx=22, pady=2)
        left_p = tk.Frame(cols, bg=PANEL_BG, width=510, highlightbackground=ICE_CYAN, highlightthickness=1); left_p.pack(side="left", fill="both", expand=True, padx=(0, 12)); left_p.pack_propagate(False)
        lh = tk.Frame(left_p, bg=PANEL_BG); lh.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(lh, text="◈", bg=PANEL_BG, fg=ICE_CYAN, font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(lh, text="\u200Fوحدة التحكم والعدادات", bg=PANEL_BG, fg=TEXT_MAIN, font=("Segoe UI", 14, "bold")).pack(side="right")
        tk.Frame(left_p, bg="#1E293B", height=1).pack(fill="x", padx=18, pady=(2, 8))

        self.add_slider(left_p, "\u200Fقوة الاستجابة والالتصاق", self.strength, 10, 100, "%")
        self.add_slider(left_p, "\u200Fنطاق الرادار (FOV)", self.fov, 60, 400, "px")
        self.add_slider(left_p, "\u200Fحساسية حجم الهدف", self.min_area, 3, 35, "px")
        self.add_slider(left_p, "\u200Fتردد المسح (FPS)", self.scan_rate, 60, 240, "FPS")

        fov_c = tk.Frame(left_p, bg=CARD_BG, highlightbackground="#334155", highlightthickness=1); fov_c.pack(fill="x", padx=18, pady=(10, 6))
        self.circle_btn = tk.Button(fov_c, text="OFF  |  مطفأ", bg=INPUT_BG, fg=TEXT_DIM, activebackground="#FFFFFF", activeforeground="#000000", font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", width=14, pady=5, highlightbackground=ICE_CYAN, highlightthickness=1, command=self.toggle_circle); self.circle_btn.pack(side="left", padx=12, pady=8)
        tk.Label(fov_c, text="\u200Fدائرة النطاق البيضاء الشفافة (FOV)", bg=CARD_BG, fg=TEXT_MAIN, font=("Segoe UI", 10, "bold")).pack(side="right", padx=12)

        opt_c = tk.Frame(left_p, bg=CARD_BG, highlightbackground="#334155", highlightthickness=1); opt_c.pack(fill="x", padx=18, pady=6)
        tk.Checkbutton(opt_c, text="\u200Fالقفل التلقائي عند التصويب (كليك يمين)", variable=self.auto_aim_enabled, bg=CARD_BG, fg=TEXT_MAIN, selectcolor=INPUT_BG, activebackground=CARD_BG, activeforeground=ICE_CYAN, font=("Segoe UI", 10, "bold"), command=self.sync_all).pack(anchor="e", padx=12, pady=(8, 2))
        tk.Checkbutton(opt_c, text="\u200Fإظهار إحداثيات الماوس والمسافة الحية", variable=self.mouse_monitor_enabled, bg=CARD_BG, fg=TEXT_MAIN, selectcolor=INPUT_BG, activebackground=CARD_BG, activeforeground=ICE_CYAN, font=("Segoe UI", 10, "bold"), command=self.sync_all).pack(anchor="e", padx=12, pady=(2, 8))

        hud = tk.Frame(left_p, bg=INPUT_BG, highlightbackground=ICE_CYAN, highlightthickness=1); hud.pack(fill="both", expand=True, padx=18, pady=(6, 14))
        self.hud_main = tk.Label(hud, text="النظام في وضع الاستعداد...", bg=INPUT_BG, fg=ICE_CYAN, font=("Segoe UI", 11, "bold")); self.hud_main.pack(pady=(10, 2))
        self.hud_sub = tk.Label(hud, text="اضغط تشغيل النظام أو F6 للبدء", bg=INPUT_BG, fg=TEXT_MAIN, font=("Segoe UI", 9)); self.hud_sub.pack(pady=1)
        self.hud_mouse = tk.Label(hud, text="موقع الماوس: —  |  المسافة: —", bg=INPUT_BG, fg=LASER_RED, font=("Segoe UI", 9, "bold")); self.hud_mouse.pack(pady=(2, 8))

        right_p = tk.Frame(cols, bg=PANEL_BG, width=490, highlightbackground=ROYAL_BLUE, highlightthickness=1); right_p.pack(side="right", fill="both", expand=True, padx=(12, 0)); right_p.pack_propagate(False)
        rh = tk.Frame(right_p, bg=PANEL_BG); rh.pack(fill="x", padx=18, pady=(14, 4))
        self.zone_lbl = tk.Label(rh, text="المنطقة: الرأس", bg=INPUT_BG, fg=ICE_CYAN, font=("Segoe UI", 9, "bold"), padx=10, pady=3, highlightbackground=ICE_CYAN, highlightthickness=1); self.zone_lbl.pack(side="left")
        tk.Label(rh, text="\u200Fمجسم المعايرة التكتيكي 3D", bg=PANEL_BG, fg=TEXT_MAIN, font=("Segoe UI", 14, "bold")).pack(side="right")
        tk.Frame(right_p, bg=ICE_CYAN, height=1).pack(fill="x", padx=18, pady=(2, 8))

        dsl = CyberBarSlider(right_p, self.custom_drop, 0, 75, "px", PANEL_BG, on_change=self.on_drop_slider, width=450)
        dsl.pack(fill="x", padx=18, pady=(2, 6)); self.sliders.append(dsl)
        self.vis_canvas = tk.Canvas(right_p, width=450, height=470, bg="#080B12", highlightthickness=1, highlightbackground="#1E293B", cursor="crosshair")
        self.vis_canvas.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self.vis_canvas.bind("<Button-1>", self.on_canvas_click); self.vis_canvas.bind("<B1-Motion>", self.on_canvas_click)

        foot = tk.Frame(self.root, bg=BG_MAIN, height=44); foot.pack(fill="x", padx=22, pady=(4, 10))
        tk.Button(foot, text="حفظ الإعدادات", bg=INPUT_BG, fg=TEXT_MAIN, activebackground=ICE_CYAN, activeforeground="#000000", font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", padx=18, pady=5, highlightbackground=ICE_CYAN, highlightthickness=1, command=self.save_config).pack(side="right")
        tk.Button(foot, text="إعادة الضبط", bg=INPUT_BG, fg=TEXT_DIM, activebackground=LASER_RED, font=("Segoe UI", 9, "bold"), relief="flat", cursor="hand2", padx=14, pady=5, highlightbackground="#334155", highlightthickness=1, command=self.reset_defaults).pack(side="right", padx=10)
        self.footer_info = tk.Label(foot, text="إيقاف F10 • بدء F6 • حفظ تلقائي للإعدادات", bg=BG_MAIN, fg=TEXT_DIM, font=("Segoe UI", 9)); self.footer_info.pack(side="left")
        self.on_drop_slider(self.custom_drop.get())

    def add_slider(self, parent, title, var, min_v, max_v, unit):
        tk.Label(parent, text=title, bg=PANEL_BG, fg=TEXT_MAIN, font=("Segoe UI", 9, "bold")).pack(anchor="e", padx=18, pady=(4, 0))
        sl = CyberBarSlider(parent, var, min_v, max_v, unit, PANEL_BG, on_change=lambda v: self.sync_all(), width=470)
        sl.pack(fill="x", padx=18, pady=(0, 4)); self.sliders.append(sl)

    def get_zone_name(self, px):
        return "على العلامة مباشرة" if px <= 4 else ("الرأس" if px <= 16 else ("الرقبة" if px <= 24 else ("الصدر" if px <= 38 else ("البطن" if px <= 54 else "الأرجل"))))

    def on_drop_slider(self, val):
        px = int(float(val)); self.custom_drop.set(px); zone = self.get_zone_name(px); self.body_part.set(zone)
        self.zone_lbl.config(text=f"المنطقة: {zone}")
        for s in self.sliders:
            if s.var == self.custom_drop: s.redraw()
        self.draw_3d_body(px); self.sync_all()

    def on_canvas_click(self, event):
        px = int(round(((max(35, min(415, event.y)) - 35) / 380.0) * 75))
        self.on_drop_slider(px)

    def draw_3d_body(self, px_drop):
        c = self.vis_canvas; c.delete("all"); cx = 225
        for gx in range(25, 440, 35): c.create_line(gx, 10, gx, 450, fill="#0F172A")
        for gy in range(20, 450, 35): c.create_line(15, gy, 435, gy, fill="#0F172A")
        for i in range(-5, 6): c.create_line(cx + i * 26, 395, cx + i * 52, 440, fill="#1E293B")
        c.create_oval(cx - 105, 402, cx + 105, 436, outline=ROYAL_BLUE, width=1); c.create_oval(cx - 80, 408, cx + 80, 430, outline=ICE_CYAN, width=2)
        c.create_polygon(cx, 20, cx + 8, 30, cx, 40, cx - 8, 30, fill=ICE_CYAN, outline=TEXT_MAIN)
        c.create_polygon(cx - 24, 105, cx - 10, 90, cx + 10, 90, cx + 24, 105, cx + 36, 118, cx - 36, 118, fill="#0F172A", outline=ICE_CYAN, width=1)
        c.create_oval(cx - 22, 46, cx + 22, 92, fill="#1E293B", outline=ICE_CYAN, width=2)
        c.create_polygon(cx - 16, 63, cx + 16, 63, cx + 12, 75, cx - 12, 75, fill=ICE_CYAN, outline=TEXT_MAIN, width=1)
        c.create_polygon(cx - 60, 118, cx + 60, 118, cx + 46, 180, cx + 32, 235, cx - 32, 235, cx - 46, 180, fill="#0F172A", outline=ICE_CYAN, width=2, smooth=True)
        c.create_polygon(cx - 48, 124, cx - 4, 124, cx - 5, 166, cx - 40, 162, fill="#1E3A8A", outline=ICE_CYAN, width=1, smooth=True)
        c.create_polygon(cx + 48, 124, cx + 4, 124, cx + 5, 166, cx + 40, 162, fill="#1E3A8A", outline=ICE_CYAN, width=1, smooth=True)
        c.create_oval(cx - 8, 138, cx + 8, 154, fill=ICE_CYAN, outline=TEXT_MAIN, width=1)
        for row in range(3):
            ay1 = 172 + row * 19
            c.create_rectangle(cx - 19, ay1, cx - 3, ay1 + 14, fill="#1E293B", outline=ROYAL_BLUE, width=1); c.create_rectangle(cx + 3, ay1, cx + 19, ay1 + 14, fill="#1E293B", outline=ROYAL_BLUE, width=1)
        c.create_oval(cx - 72, 112, cx - 42, 144, fill="#1E3A8A", outline=ICE_CYAN, width=2); c.create_polygon(cx - 68, 140, cx - 48, 142, cx - 54, 188, cx - 74, 184, fill="#0F172A", outline=ICE_CYAN, width=1, smooth=True); c.create_polygon(cx - 72, 186, cx - 55, 188, cx - 62, 236, cx - 76, 232, fill="#1E293B", outline=ICE_CYAN, width=1, smooth=True)
        c.create_oval(cx + 42, 112, cx + 72, 144, fill="#1E3A8A", outline=ICE_CYAN, width=2); c.create_polygon(cx + 68, 140, cx + 48, 142, cx + 54, 188, cx + 74, 184, fill="#0F172A", outline=ICE_CYAN, width=1, smooth=True); c.create_polygon(cx + 72, 186, cx + 55, 188, cx + 62, 236, cx + 76, 232, fill="#1E293B", outline=ICE_CYAN, width=1, smooth=True)
        c.create_polygon(cx - 32, 235, cx + 32, 235, cx + 26, 260, cx - 26, 260, fill="#1E293B", outline=ICE_CYAN)
        c.create_polygon(cx - 34, 256, cx - 6, 256, cx - 9, 328, cx - 36, 328, fill="#0F172A", outline=ICE_CYAN, width=2, smooth=True); c.create_polygon(cx + 34, 256, cx + 6, 256, cx + 9, 328, cx + 36, 328, fill="#0F172A", outline=ICE_CYAN, width=2, smooth=True)
        c.create_polygon(cx - 33, 328, cx - 10, 328, cx - 14, 412, cx - 30, 412, fill="#1E293B", outline=ICE_CYAN, width=2, smooth=True); c.create_polygon(cx + 33, 328, cx + 10, 328, cx + 14, 412, cx + 30, 412, fill="#1E293B", outline=ICE_CYAN, width=2, smooth=True)
        ty = 35 + int((px_drop / 75.0) * 380)
        c.create_line(cx + 70, 35, cx + 135, 35, fill=TEXT_DIM, dash=(3, 3)); c.create_line(cx, ty, cx + 135, ty, fill=LASER_RED, width=1, dash=(4, 2)); c.create_line(cx + 125, 35, cx + 125, ty, fill=TEXT_MAIN, width=2)
        mid_y = max(48, (35 + ty) // 2)
        c.create_rectangle(cx + 133, mid_y - 11, cx + 188, mid_y + 11, fill=INPUT_BG, outline=LASER_RED, width=1); c.create_text(cx + 160, mid_y, text=f"{px_drop} px", fill=TEXT_MAIN, font=("Consolas", 9, "bold"))
        c.create_oval(cx - 16, ty - 16, cx + 16, ty + 16, outline=LASER_RED, width=1, dash=(3, 3)); c.create_oval(cx - 10, ty - 10, cx + 10, ty + 10, outline=LASER_RED, width=2); c.create_line(cx - 22, ty, cx + 22, ty, fill=LASER_RED, width=1); c.create_line(cx, ty - 22, cx, ty + 22, fill=LASER_RED, width=1); c.create_oval(cx - 4, ty - 4, cx + 4, ty + 4, fill=LASER_RED, outline=TEXT_MAIN)

    def animate_bg(self):
        if not getattr(self.tracker, "running", False):
            c = self.bg_canvas; c.delete("all"); self.phase += 0.03
            for n in self.nodes:
                n[0] += n[2]; n[1] += n[3]
                if n[0] < 0 or n[0] > 1060: n[2] *= -1
                if n[1] < 0 or n[1] > 710: n[3] *= -1
                c.create_oval(n[0]-2, n[1]-2, n[0]+2, n[1]+2, fill=ICE_CYAN, outline="")
            for i in range(len(self.nodes)):
                for j in range(i + 1, len(self.nodes)):
                    dx, dy = self.nodes[i][0] - self.nodes[j][0], self.nodes[i][1] - self.nodes[j][1]
                    if dx*dx + dy*dy < 16000:
                        c.create_line(self.nodes[i][0], self.nodes[i][1], self.nodes[j][0], self.nodes[j][1], fill="#13253D", width=1)
        self.root.after(45, self.animate_bg)

    def toggle_circle(self):
        active = self.overlay.toggle(self.fov.get())
        self.circle_btn.config(text="ON  |  مفعّل" if active else "OFF  |  مطفأ", bg="#FFFFFF" if active else INPUT_BG, fg="#06080F" if active else TEXT_DIM, highlightbackground="#FFFFFF" if active else ICE_CYAN)

    def sync_all(self):
        self.tracker.sync_config(self)
        with self.tracker.lock: self.tracker.cfg["custom_drop"] = self.custom_drop.get()
        if self.overlay.visible: self.overlay.update_circle(self.fov.get())

    def start_tracker(self):
        self.sync_all(); self.tracker.start()
        self.status_pill.config(text="● مفعل", bg="#0A2922", fg=EMERALD, highlightbackground=EMERALD)

    def stop_tracker(self):
        self.tracker.stop()
        self.status_pill.config(text="● متوقف", bg="#261018", fg=LASER_RED, highlightbackground=LASER_RED)

    def bind_keys(self):
        self.root.bind("<F6>", lambda e: self.start_tracker()); self.root.bind("<F10>", lambda e: self.stop_tracker()); self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        self.tracker.stop(); self.save_config(); self.root.destroy()

    def update_loop(self):
        with self.tracker.lock: t, sub, m = self.tracker.status
        self.hud_main.config(text=t); self.hud_sub.config(text=sub); self.hud_mouse.config(text=m)
        self.root.after(100, self.update_loop)

if __name__ == "__main__":
    root = tk.Tk()
    app = NexusV9UI(root)
    root.mainloop()
