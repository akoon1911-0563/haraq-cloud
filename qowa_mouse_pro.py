import os
import sys
import json
import math
import ctypes
import webbrowser
import tkinter as tk
from PIL import Image, ImageTk
from tracker_engine import HighSpeedTracker

_MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AL_QOWA_TACTICAL_MOUSE_V5")
if ctypes.windll.kernel32.GetLastError() == 183:
    sys.exit(0)

_ASSET_CACHE = {}
def get_asset_path(filename):
    if filename in _ASSET_CACHE:
        return _ASSET_CACHE[filename]
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for root_dir in (base, r"C:\New folder"):
        direct = os.path.join(root_dir, filename)
        if os.path.exists(direct):
            _ASSET_CACHE[filename] = direct
            return direct
        if os.path.exists(root_dir):
            for r, _, files in os.walk(root_dir):
                if filename in files:
                    found = os.path.join(r, filename)
                    _ASSET_CACHE[filename] = found
                    return found
    return filename

CURRENT_VERSION = "v1.0"
DEFAULT_OTA_URL = "https://github.com"
CFG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_mouse.json")

MAX_STRENGTH = 100
MAX_FOV = 300
MAX_MIN_AREA = 40
MAX_FPS = 240

BG_DARK = "#090304"
BG_PANEL = "#120507"
BG_CARD = "#1D080B"
RED_BORDER = "#FF3B00"
RED_DIM = "#7A1500"
RED_BRIGHT = "#FF6A00"
FIRE_GOLD = "#FFB700"
TEXT_MAIN = "#FFF5F0"
TEXT_MUTED = "#B88A82"


def drop_to_part_name(drop_px: int):
    if drop_px <= 6:
        return "على العلامة مباشرة", "Direct"
    elif drop_px <= 20:
        return "الرأس", "Head"
    elif drop_px <= 32:
        return "الرقبة", "Neck"
    elif drop_px <= 48:
        return "الصدر", "Chest"
    elif drop_px <= 68:
        return "البطن", "Stomach"
    else:
        return "الأرجل", "Legs"

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]

class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

def get_ram_percent():
    mem = MEMORYSTATUSEX()
    mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
        return int(mem.dwMemoryLoad)
    return 0

_prev_sys_times = None
def get_cpu_percent():
    global _prev_sys_times
    idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return 0
    to_int = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime
    i, k, u = to_int(idle), to_int(kernel), to_int(user)
    if _prev_sys_times is None:
        _prev_sys_times = (i, k, u)
        return 12
    pi, pk, pu = _prev_sys_times
    _prev_sys_times = (i, k, u)
    tot = (k - pk) + (u - pu)
    if tot <= 0:
        return 0
    return max(1, min(100, int(round((1.0 - ((i - pi) / float(tot))) * 100.0))))

class FOVOverlay:
    def __init__(self, root: tk.Tk):
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", "#010101")
        self.win.configure(bg="#010101")
        self.win.withdraw()
        self.sw = self.win.winfo_screenwidth()
        self.sh = self.win.winfo_screenheight()
        self.win.geometry(f"{self.sw}x{self.sh}+0+0")
        self.canvas = tk.Canvas(self.win, width=self.sw, height=self.sh, bg="#010101", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        try:
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id())
            ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)
        except Exception:
            pass
        self.visible = False

    def update_circle(self, radius: int, active: bool):
        self.canvas.delete("all")
        if not self.visible:
            return
        cx, cy = self.sw // 2, self.sh // 2
        col = "#00E676" if active else RED_BRIGHT
        self.canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline=col, width=2)
        self.canvas.create_line(cx - 5, cy, cx + 5, cy, fill="#FFFFFF", width=1)
        self.canvas.create_line(cx, cy - 5, cx, cy + 5, fill="#FFFFFF", width=1)

    def toggle(self, radius: int, active: bool) -> bool:
        self.visible = not self.visible
        if self.visible:
            self.win.deiconify()
            self.update_circle(radius, active)
        else:
            self.win.withdraw()
        return self.visible

class InstantSlider(tk.Canvas):
    def __init__(self, parent, title, var, frm, to, unit="", command=None):
        super().__init__(parent, height=46, bg=BG_PANEL, highlightthickness=0, cursor="hand2")
        self.title = title
        self.var = var
        self.frm = frm
        self.to = to
        self.unit = unit
        self.command = command
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._jump)
        self.bind("<B1-Motion>", self._jump)

    def _jump(self, event):
        w = max(1, self.winfo_width() - 28)
        ratio = max(0.0, min(1.0, (event.x - 14) / float(w)))
        val = int(round(self.frm + ratio * (self.to - self.frm)))
        self.var.set(val)
        self._draw()
        if self.command:
            self.command(val)

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 30:
            return
        val = self.var.get()
        ratio = (val - self.frm) / float(max(1, self.to - self.frm))
        x1, x2 = 14, w - 14
        fx = x1 + int(ratio * (x2 - x1))

        self.create_text(x2, 11, text=self.title, anchor="e", fill=TEXT_MAIN, font=("Segoe UI", 9, "bold"))
        self.create_text(x1, 11, text=f"{val}{self.unit}", anchor="w", fill=RED_BRIGHT, font=("Segoe UI", 9, "bold"))

        self.create_line(x1, 31, x2, 31, fill="#1E2230", width=6, capstyle="round")
        if fx > x1:
            self.create_line(x1, 31, fx, 31, fill=RED_BORDER, width=6, capstyle="round")
        self.create_oval(fx - 7, 31 - 7, fx + 7, 31 + 7, fill=RED_BRIGHT, outline="#FFFFFF", width=2)
class QowaTacticalMouseUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("القوة - ماوس | AL-QOWA TACTICAL")
        self.root.overrideredirect(True)
        self.root.attributes("-alpha", 0.91)
        self.root.configure(bg=BG_DARK)

        ico = get_asset_path("app_icon.ico")
        if os.path.exists(ico):
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

        w, h = 1120, 655
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w)//2}+{(sh - h)//2}")

        self._drag_x = 0
        self._drag_y = 0
        self._img_refs = {}
        self._anim_phase = 0.0
        self._hidden = False

        self.strength = tk.IntVar(value=95)
        self.fov = tk.IntVar(value=220)
        self.min_area = tk.IntVar(value=3)
        self.scan_rate = tk.IntVar(value=240)
        self.drop_px = tk.IntVar(value=40)
        self.body_part = tk.StringVar(value="الصدر")
        self.target_mode = tk.StringVar(value="الأقرب للمنتصف")
        self.auto_aim_enabled = tk.BooleanVar(value=True)
        self.mouse_monitor_enabled = tk.BooleanVar(value=False)
        self.ota_url = tk.StringVar(value=DEFAULT_OTA_URL)

        self.tracker = HighSpeedTracker()
        self.fov_overlay = FOVOverlay(self.root)
        try:
            self.fov_overlay.win.attributes("-alpha", 0.35)
        except Exception:
            pass
        self.active = False

        self._load_config()
        self._build_ui()
        self._sync()

        self.root.bind("<F6>", lambda e: self.start_tracking())
        self.root.bind("<F10>", lambda e: self.stop_tracking())
        self.root.bind("<F8>", lambda e: self.toggle_visibility())

        self._animate_3d_model()
        self._poll_metrics()

    def _load_png(self, name, size):
     path = get_asset_path(name)
     if not os.path.exists(path):
         return None
     try:
         im = Image.open(path).convert("RGBA").resize(size, Image.Resampling.LANCZOS)
         px = im.load()
         w, h = im.size
         for y in range(h):
             for x in range(w):
                 r, g, b, a = px[x, y]
                 lum = max(r, g, b)
                 if lum < 32:
                     px[x, y] = (0, 0, 0, 0)
                 elif name == "spin_model.png" and (b > g + 8 or b > r + 5):
                     intensity = max(r, b)
                     px[x, y] = (min(255, int(intensity * 1.25)), int(g * 0.25), 0, min(255, int(lum * 1.35)))
         tk_im = ImageTk.PhotoImage(im)
         self._img_refs[f"{name}_{size}"] = tk_im
         return tk_im
     except Exception:
         return None


    def _start_drag(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event):
        x = self.root.winfo_x() + (event.x - self._drag_x)
        y = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")

    def _build_ui(self):
        outer = tk.Frame(self.root, bg=RED_BORDER, padx=1, pady=1)
        outer.pack(fill="both", expand=True)

        main = tk.Frame(outer, bg=BG_DARK)
        main.pack(fill="both", expand=True)

        top_bar = tk.Frame(main, bg=BG_PANEL, height=44)
        top_bar.pack(fill="x", padx=6, pady=(6, 4))
        top_bar.pack_propagate(False)
        top_bar.bind("<Button-1>", self._start_drag)
        top_bar.bind("<B1-Motion>", self._do_drag)

        logo_im = self._load_png("app_logo.png", (30, 30))
        if logo_im:
            l_img = tk.Label(top_bar, image=logo_im, bg=BG_PANEL)
            l_img.pack(side="right", padx=(6, 12))
            l_img.bind("<Button-1>", self._start_drag)
            l_img.bind("<B1-Motion>", self._do_drag)

        l_title = tk.Label(top_bar, text=f"القـوة  |  AL-QOWA MOUSE  ({CURRENT_VERSION})", font=("Segoe UI", 11, "bold"), fg=TEXT_MAIN, bg=BG_PANEL)
        l_title.pack(side="right", padx=4)
        l_title.bind("<Button-1>", self._start_drag)
        l_title.bind("<B1-Motion>", self._do_drag)

        win_box = tk.Frame(top_bar, bg=RED_BORDER, padx=1, pady=1)
        win_box.pack(side="left", padx=8, pady=6)
        tk.Button(win_box, text="✕", font=("Segoe UI", 9, "bold"), fg="#FFFFFF", bg=BG_PANEL, activebackground=RED_BRIGHT, bd=0, width=3, cursor="hand2", command=self._on_close).pack(side="left")
        tk.Button(win_box, text="—", font=("Segoe UI", 9, "bold"), fg="#FFFFFF", bg=BG_PANEL, activebackground=BG_CARD, bd=0, width=3, cursor="hand2", command=self._minimize_win).pack(side="left")

        mid_area = tk.Frame(main, bg=BG_DARK)
        mid_area.pack(fill="both", expand=True, padx=6, pady=2)

        side_border = tk.Frame(mid_area, bg=RED_BORDER, padx=1, pady=1, width=185)
        side_border.pack(side="right", fill="y", padx=(6, 0))
        side_border.pack_propagate(False)
        sidebar = tk.Frame(side_border, bg=BG_PANEL)
        sidebar.pack(fill="both", expand=True)

        self.side_btns = {}
        self.pages = {}
        nav_items = [
            ("home", "🏠   الرئيسية"),
            ("adv", "🎚️   الضبط المتقدم"),
            ("files", "🗂️   الملفات"),
            ("ota", "⚙️   الإعدادات"),
            ("about", "ℹ️   حول البرنامج"),
        ]
        for key, label in nav_items:
            btn = tk.Button(
                sidebar, text=label, font=("Segoe UI", 10, "bold"),
                fg=TEXT_MAIN, bg=BG_PANEL, activebackground=RED_BORDER, activeforeground="#FFFFFF",
                bd=0, anchor="e", padx=18, pady=13, cursor="hand2",
                command=lambda k=key: self._switch_page(k)
            )
            btn.pack(fill="x", pady=1)
            self.side_btns[key] = btn

        content_border = tk.Frame(mid_area, bg=RED_BORDER, padx=1, pady=1)
        content_border.pack(side="left", fill="both", expand=True)
        content_host = tk.Frame(content_border, bg=BG_DARK)
        content_host.pack(fill="both", expand=True)

        p_home = tk.Frame(content_host, bg=BG_DARK)
        self.pages["home"] = p_home

        char_card = tk.Frame(p_home, bg=BG_PANEL, width=295)
        char_card.pack(side="right", fill="y", padx=(4, 8), pady=8)
        char_card.pack_propagate(False)

        badge_border = tk.Frame(char_card, bg=RED_BORDER, padx=1, pady=1)
        badge_border.pack(pady=(10, 4), padx=14, fill="x")
        self.lbl_target_badge = tk.Label(badge_border, text="الهدف: الصدر (Chest)", font=("Segoe UI", 10, "bold"), fg="#FFFFFF", bg="#260A0E", pady=5)
        self.lbl_target_badge.pack(fill="x")

        self.canvas_3d = tk.Canvas(char_card, width=265, height=345, bg=BG_PANEL, highlightthickness=0, cursor="hand2")
        self.canvas_3d.pack(pady=2)
        self.canvas_3d.bind("<Button-1>", self._on_model_click)
        self.canvas_3d.bind("<B1-Motion>", self._on_model_click)


        self.sl_drop = InstantSlider(char_card, "ارتفاع نقطة التصويب (سحب)", self.drop_px, 0, 82, " px", lambda v: self._on_drop_slide(v))
        self.sl_drop.pack(fill="x", padx=8, pady=(2, 6))

        ctrl_card = tk.Frame(p_home, bg=BG_PANEL)
        ctrl_card.pack(side="left", fill="both", expand=True, padx=(8, 4), pady=8)

        tk.Label(ctrl_card, text="◈ التحكم السريع بالتتبع والمدى", font=("Segoe UI", 11, "bold"), fg=RED_BRIGHT, bg=BG_PANEL).pack(anchor="e", padx=16, pady=(12, 8))

        self.sl_str = InstantSlider(ctrl_card, "قوة التتبع", self.strength, 5, MAX_STRENGTH, "%", lambda v: self._sync())
        self.sl_str.pack(fill="x", padx=12, pady=6)

        self.sl_fov = InstantSlider(ctrl_card, "نطاق التتبع FOV", self.fov, 40, MAX_FOV, " px", lambda v: self._sync())
        self.sl_fov.pack(fill="x", padx=12, pady=6)

        self.sl_area = InstantSlider(ctrl_card, "أقل مساحة للعلامة", self.min_area, 1, MAX_MIN_AREA, " px", lambda v: self._sync())
        self.sl_area.pack(fill="x", padx=12, pady=6)

        self.sl_fps = InstantSlider(ctrl_card, "سرعة الفحص", self.scan_rate, 60, MAX_FPS, " FPS", lambda v: self._sync())
        self.sl_fps.pack(fill="x", padx=12, pady=6)

        self.btn_fov = tk.Button(
            ctrl_card, text="⭕  إظهار دائرة FOV البيضاء الشفافة", font=("Segoe UI", 10, "bold"),
            fg="#FFFFFF", bg=BG_CARD, activebackground=RED_BORDER, activeforeground="#FFFFFF",
            bd=0, pady=10, cursor="hand2", command=self.toggle_fov_circle
        )
        dev_box = tk.Frame(ctrl_card, bg=BG_CARD, padx=18, pady=8)
        dev_box.pack(pady=(12, 6))

        m_im = self._load_png("mouse.png", (72, 72))
        if m_im:
            tk.Label(dev_box, image=m_im, bg=BG_CARD).pack(side="right", padx=14)

        kb_im = self._load_png("kb.png", (115, 72))
        if kb_im:
            tk.Label(dev_box, image=kb_im, bg=BG_CARD).pack(side="left", padx=14)


        p_adv = tk.Frame(content_host, bg=BG_PANEL)
        self.pages["adv"] = p_adv
        tk.Label(p_adv, text="◈ الضبط المتقدم للمحرك", font=("Segoe UI", 13, "bold"), fg=RED_BRIGHT, bg=BG_PANEL).pack(anchor="e", padx=24, pady=(24, 14))
        chk_cfg = {"bg": BG_PANEL, "fg": TEXT_MAIN, "selectcolor": BG_CARD, "activebackground": BG_PANEL, "activeforeground": RED_BRIGHT, "font": ("Segoe UI", 11, "bold"), "anchor": "e"}
        tk.Checkbutton(p_adv, text="تفعيل القفل التلقائي عند التصويب (زر الماوس الأيمن)", variable=self.auto_aim_enabled, command=self._sync, **chk_cfg).pack(fill="x", padx=24, pady=10)
        tk.Checkbutton(p_adv, text="عرض إحداثيات المسافة والماوس في شريط الحالة", variable=self.mouse_monitor_enabled, command=self._sync, **chk_cfg).pack(fill="x", padx=24, pady=10)

        p_files = tk.Frame(content_host, bg=BG_PANEL)
        self.pages["files"] = p_files
        tk.Label(p_files, text="◈ إدارة ملفات الإعدادات", font=("Segoe UI", 13, "bold"), fg=RED_BRIGHT, bg=BG_PANEL).pack(anchor="e", padx=24, pady=(24, 14))
        tk.Button(p_files, text="💾  حفظ الإعدادات الحالية", font=("Segoe UI", 11, "bold"), fg="#FFFFFF", bg=RED_BORDER, activebackground=RED_BRIGHT, bd=0, pady=10, cursor="hand2", command=self._save_config).pack(fill="x", padx=40, pady=10)
        tk.Button(p_files, text="🔄  إعادة ضبط الإعدادات الافتراضية (Reset)", font=("Segoe UI", 11, "bold"), fg="#FFFFFF", bg=BG_CARD, activebackground=RED_DIM, bd=0, pady=10, cursor="hand2", command=self._reset_defaults).pack(fill="x", padx=40, pady=10)

        p_ota = tk.Frame(content_host, bg=BG_PANEL)
        self.pages["ota"] = p_ota
        tk.Label(p_ota, text="الإعدادات والتحديث عن بُعد (Cloud OTA)", font=("Segoe UI", 13, "bold"), fg=TEXT_MAIN, bg=BG_PANEL).pack(pady=(24, 10))
        keys_box = tk.Frame(p_ota, bg="#260A0E", padx=16, pady=6)
        keys_box.pack(pady=(0, 16))
        tk.Label(keys_box, text="F6 :تشغيل   |   F10 :إيقاف   |   F8 :إخفاء/إظهار", font=("Segoe UI", 9, "bold"), fg="#FFFFFF", bg="#260A0E").pack()

        ota_border = tk.Frame(p_ota, bg=RED_BORDER, padx=1, pady=1)
        ota_border.pack(fill="x", padx=32, pady=8)
        ota_inner = tk.Frame(ota_border, bg=BG_DARK, padx=16, pady=16)
        ota_inner.pack(fill="both", expand=True)
        tk.Label(ota_inner, text=":رابط التحديث السحابي المباشر (Direct EXE URL)", font=("Segoe UI", 9, "bold"), fg=TEXT_MAIN, bg=BG_DARK).pack(anchor="e")
        tk.Entry(ota_inner, textvariable=self.ota_url, font=("Segoe UI", 10), fg="#FFFFFF", bg=BG_CARD, insertbackground="#FFFFFF", bd=0).pack(fill="x", pady=(6, 12), ipady=6)
        self.lbl_ota_msg = tk.Label(ota_inner, text="", font=("Segoe UI", 9, "bold"), fg="#00E676", bg=BG_DARK)
        self.lbl_ota_msg.pack(pady=(0, 6))
        tk.Button(ota_inner, text="⬇  فحص وتحميل التحديث عن بُعد الآن", font=("Segoe UI", 10, "bold"), fg="#FFFFFF", bg=RED_BORDER, activebackground=RED_BRIGHT, bd=0, pady=9, cursor="hand2", command=self._check_ota).pack(fill="x")

        p_about = tk.Frame(content_host, bg=BG_PANEL)
        self.pages["about"] = p_about
        tk.Label(p_about, text=f"الإصدار السحابي المتكامل — AL-QOWA {CURRENT_VERSION}", font=("Segoe UI", 14, "bold"), fg=TEXT_MAIN, bg=BG_PANEL).pack(pady=(60, 10))
        tk.Label(p_about, text="محرك العزل الهندسي والتتبع عالي السرعة — نسخة الماوس المستقلة", font=("Segoe UI", 10), fg=TEXT_MUTED, bg=BG_PANEL).pack()

        bot_bar = tk.Frame(main, bg=BG_PANEL, height=50)
        bot_bar.pack(fill="x", padx=6, pady=(4, 6))
        bot_bar.pack_propagate(False)

        self.lbl_metrics = tk.Label(bot_bar, text="FPS: 240  |  ◆ CPU: 12%  |  ▪ RAM: 45%", font=("Segoe UI", 9, "bold"), fg=TEXT_MAIN, bg=BG_PANEL)
        self.lbl_metrics.pack(side="left", padx=14)

        self.lbl_engine_status = tk.Label(bot_bar, text="جاهز للتشغيل", font=("Segoe UI", 9, "bold"), fg=RED_BRIGHT, bg=BG_PANEL)
        self.lbl_engine_status.pack(side="left", padx=10)

        self.btn_toggle = tk.Button(
            bot_bar, text="تشغيل  ▶", font=("Segoe UI", 11, "bold"),
            fg="#FFFFFF", bg=RED_BORDER, activebackground=RED_BRIGHT, activeforeground="#FFFFFF",
            bd=0, width=15, cursor="hand2", command=self.toggle_tracking
        )
        self.btn_toggle.pack(side="right", padx=10, pady=7, fill="y")

        self._on_drop_slide(self.drop_px.get())
        self._switch_page("home")

    def _switch_page(self, key):
        for k, frame in self.pages.items():
            frame.pack_forget()
            self.side_btns[k].config(bg=BG_PANEL, fg=TEXT_MAIN)
        self.pages[key].pack(fill="both", expand=True)
        self.side_btns[key].config(bg=RED_BORDER, fg="#FFFFFF")

    def _on_drop_slide(self, val):
        ar, en = drop_to_part_name(int(val))
        self.body_part.set(ar)
        self.lbl_target_badge.config(text=f"الهدف: {ar} ({en}) — {int(val)}px")
        self._sync()

    def _animate_3d_model(self):
        c = self.canvas_3d
        c.delete("all")
        self._anim_phase += 0.16
        bob_y = int(round(math.sin(self._anim_phase) * 4))
        pulse = int(round(math.sin(self._anim_phase * 1.8) * 6))

        # طبقات لهب متدرجة خلف الشخصية (أحمر قاني -> برتقالي -> ذهبي)
        c.create_oval(26 - pulse, 14, 238 + pulse, 320, fill="#1E0505", outline="#801100", width=1)
        c.create_oval(46 + pulse // 2, 34, 218 - pulse // 2, 305, fill="#2E0905", outline="#CC2900", width=1)
        c.create_oval(54, 310, 210, 338, fill="#1F0604", outline="#FF6A00", width=2)

        # شرر وجمر ناري متصاعد باستمرار
        for i in range(14):
            t = (self._anim_phase * 0.55 + i * 0.73) % 1.0
            ex = 55 + ((i * 37) % 155) + int(math.sin(self._anim_phase + i) * 10)
            ey = int(325 - t * 305)
            r = 3 if t < 0.5 else 2
            col = "#FFD000" if t < 0.35 else ("#FF5500" if t < 0.75 else "#991100")
            c.create_oval(ex - r, ey - r, ex + r, ey + r, fill=col, outline="")

        im = self._load_png("spin_model.png", (195, 300))
        if im:
            c.create_image(132, 168 + bob_y, image=im)

        ratio = self.drop_px.get() / 82.0
        tx, ty = 132, int(28 + ratio * 255) + bob_y
        c.create_oval(tx - 15, ty - 15, tx + 15, ty + 15, outline="#FFB700", width=2)
        c.create_oval(tx - 4, ty - 4, tx + 4, ty + 4, fill="#FF2A00", outline="#FFFFFF", width=1)
        c.create_line(tx - 28, ty, tx - 15, ty, fill="#FFB700", width=2, dash=(3, 2))
        c.create_line(tx + 15, ty, tx + 28, ty, fill="#FFB700", width=2, dash=(3, 2))
        c.create_line(tx, ty - 24, tx, ty - 15, fill="#FFB700", width=2)
        c.create_line(tx, ty + 15, tx, ty + 24, fill="#FFB700", width=2)

        if not self._hidden:
            self.root.after(55, self._animate_3d_model)

    def _on_model_click(self, event):
        ratio = max(0.0, min(1.0, (event.y - 25) / 255.0))
        val = int(round(ratio * 82))
        self.drop_px.set(val)
        self.sl_drop._draw()
        self._on_drop_slide(val)

    def _draw_white_fov(self):
        ov = self.fov_overlay
        ov.canvas.delete("all")
        if not ov.visible:
            return
        cx, cy = ov.sw // 2, ov.sh // 2
        r = self.fov.get()
        ov.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#FFFFFF", width=2)
        ov.canvas.create_line(cx - 5, cy, cx + 5, cy, fill="#FFFFFF", width=1)
        ov.canvas.create_line(cx, cy - 5, cx, cy + 5, fill="#FFFFFF", width=1)

    def toggle_fov_circle(self):
        self.fov_overlay.visible = not self.fov_overlay.visible
        if self.fov_overlay.visible:
            self.fov_overlay.win.deiconify()
            self._draw_white_fov()
            self.btn_fov.config(text="⭕  إخفاء دائرة FOV البيضاء", bg=RED_BORDER)
        else:
            self.fov_overlay.win.withdraw()
            self.btn_fov.config(text="⭕  إظهار دائرة FOV البيضاء الشفافة", bg=BG_CARD)

    def _sync(self):
        self.tracker.sync_config(self)
        
        self._draw_white_fov()

    def start_tracking(self):
        if not self.active:
            self.toggle_tracking()

    def stop_tracking(self):
        if self.active:
            self.toggle_tracking()

    def toggle_tracking(self):
        self.active = not self.active
        if self.active:
            self._sync()
            self.tracker.start()
            self.btn_toggle.config(text="إيقاف  ■", bg="#00B84D", activebackground="#009E42")
        else:
            self.tracker.stop()
            self.btn_toggle.config(text="تشغيل  ▶", bg=RED_BORDER, activebackground=RED_BRIGHT)

    def toggle_visibility(self):
        self._hidden = not self._hidden
        if self._hidden:
            self.root.withdraw()
        else:
            self.root.deiconify()
            self._animate_3d_model()

    def _poll_metrics(self):
        cpu = get_cpu_percent()
        ram = get_ram_percent()
        fps = self.scan_rate.get()
        self.lbl_metrics.config(text=f"FPS: {fps}  |  ◆ CPU: {cpu}%  |  ▪ RAM: {ram}%")
        with self.tracker.lock:
            st_txt, st_col = self.tracker.status
        self.lbl_engine_status.config(text=st_txt, fg=RED_BRIGHT if st_col == "#00E5FF" else st_col)
        self.root.after(800, self._poll_metrics)

    def _check_ota(self):
        url = self.ota_url.get().strip()
        if url:
            self.lbl_ota_msg.config(text="جاري فتح رابط التحديث...", fg="#00E676")
            webbrowser.open(url)

    def _save_config(self):
        data = {
            "strength": self.strength.get(),
            "fov": self.fov.get(),
            "min_area": self.min_area.get(),
            "scan_rate": self.scan_rate.get(),
            "drop_px": self.drop_px.get(),
            "auto_aim": self.auto_aim_enabled.get(),
            "mouse_monitor": self.mouse_monitor_enabled.get(),
            "ota_url": self.ota_url.get(),
        }
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            with self.tracker.lock:
                self.tracker.status = ("✔ تم حفظ الإعدادات", "#00E676")
        except Exception:
            pass

    def _reset_defaults(self):
        self.strength.set(95)
        self.fov.set(220)
        self.min_area.set(3)
        self.scan_rate.set(240)
        self.drop_px.set(40)
        self.auto_aim_enabled.set(True)
        self.mouse_monitor_enabled.set(False)
        for sl in (self.sl_str, self.sl_fov, self.sl_area, self.sl_fps, self.sl_drop):
            sl._draw()
        self._on_drop_slide(40)
        with self.tracker.lock:
            self.tracker.status = ("↺ تمت إعادة الضبط للافتراضي", "#FFD600")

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
            self.drop_px.set(max(0, min(82, int(data.get("drop_px", 40)))))
            self.auto_aim_enabled.set(bool(data.get("auto_aim", True)))
            self.mouse_monitor_enabled.set(bool(data.get("mouse_monitor", False)))
            if data.get("ota_url"):
                self.ota_url.set(data["ota_url"])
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
    app = QowaTacticalMouseUI(root)
    root.mainloop()
