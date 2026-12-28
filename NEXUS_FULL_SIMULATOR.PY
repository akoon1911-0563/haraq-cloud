"""
NEXUS AI - Desktop Color Detector + Mouse Position Monitor
تتبع بصري للون ومراقبة موقع مؤشر الماوس فقط.
لا يحرك المؤشر تلقائياً.
"""

import tkinter as tk
from tkinter import messagebox
import threading
import time
import ctypes
import json
import os
import math

import cv2
import numpy as np
import mss

TITLE = "NEXUS AI - متتبع الألوان ومراقبة الماوس"
SETTINGS = "nexus_desktop_settings.json"
user32 = ctypes.windll.user32

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_mouse_position():
    point = POINT()
    if user32.GetCursorPos(ctypes.byref(point)):
        return point.x, point.y
    return None

class NexusDesktop:
    def __init__(self, root):
        self.root = root
        root.title(TITLE)
        root.geometry("820x1080")
        root.minsize(760, 900)
        root.configure(bg="#171b24")
        root.resizable(True, True)

        self.running = False
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        self.ui_data = ("متوقف", "لا يتم فحص الشاشة.", "—")
        self.track_point = None
        self.track_misses = 0
        self.mouse_monitor_enabled = tk.BooleanVar(value=True)

        self.offset = tk.IntVar(value=34)
        self.strength = tk.IntVar(value=55)
        self.fov = tk.IntVar(value=180)
        self.scan_rate = tk.IntVar(value=30)
        self.min_area = tk.IntVar(value=18)
        self.saturation = tk.IntVar(value=170)
        self.brightness = tk.IntVar(value=90)
        self.color_hex = tk.StringVar(value="FF0000")
        self.body_part = tk.StringVar(value="BODY")

        self.load_settings()
        self.build_ui()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll_status()

    def build_ui(self):
        header = tk.Frame(self.root, bg="#202838", padx=18, pady=13)
        header.pack(fill="x")
        tk.Label(header, text="NEXUS AI", bg="#202838", fg="#62a8ff",
                 font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(header, text="كاشف الألوان ومراقبة مؤشر الماوس", bg="#202838",
                 fg="#c5cfdd", font=("Segoe UI", 9, "bold")).pack(side="left", padx=12)
        self.badge = tk.Label(header, text="● متوقف", bg="#202838",
                              fg="#ff7777", font=("Segoe UI", 10, "bold"))
        self.badge.pack(side="right")

        main = tk.Frame(self.root, bg="#171b24", padx=18, pady=14)
        main.pack(fill="both", expand=True)

        buttons = tk.Frame(main, bg="#171b24")
        buttons.pack(fill="x", pady=(0, 12))
        self.start_btn = tk.Button(buttons, text="تشغيل", command=self.start,
                                   bg="#16834a", fg="white", relief="flat",
                                   font=("Segoe UI", 11, "bold"), pady=9)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.stop_btn = tk.Button(buttons, text="إيقاف", command=self.stop,
                                  bg="#a8323b", fg="white", relief="flat",
                                  font=("Segoe UI", 11, "bold"), pady=9,
                                  state="disabled")
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(5, 0))

        panel = tk.Frame(main, bg="#202838", padx=16, pady=12)
        panel.pack(fill="x")

        self.slider(panel, "الإزاحة (بكسل)", self.offset, 0, 150)
        self.slider(panel, "قوة الاستجابة (%)", self.strength, 1, 100)
        self.slider(panel, "نصف قطر نطاق البحث (بكسل)", self.fov, 40, 700)
        self.slider(panel, "سرعة المسح المستهدفة (هرتز)", self.scan_rate, 5, 60)
        self.slider(panel, "أقل مساحة للون", self.min_area, 1, 1000)
        self.slider(panel, "أقل تشبع للون", self.saturation, 100, 255)
        self.slider(panel, "أقل سطوع للون", self.brightness, 40, 255)

        row = tk.Frame(panel, bg="#202838")
        row.pack(fill="x", pady=(8, 2))
        tk.Label(row, text="رمز اللون المطلوب", bg="#202838", fg="white",
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Entry(row, textvariable=self.color_hex, width=10,
                 font=("Consolas", 11)).pack(side="left", padx=10)
        tk.Label(row, text="الأحمر الافتراضي: FF0000", bg="#202838",
                 fg="#ff7777").pack(side="left")

        mouse_box = tk.LabelFrame(
            main, text="مراقبة مؤشر الماوس", bg="#202838",
            fg="#62a8ff", padx=12, pady=10
        )
        mouse_box.pack(fill="x", pady=(10, 4))
        tk.Checkbutton(
            mouse_box, text="عرض موقع المؤشر والمسافة عن اللون المكتشف",
            variable=self.mouse_monitor_enabled, bg="#202838", fg="white",
            selectcolor="#354154", activebackground="#202838"
        ).pack(anchor="w")
        self.mouse_info = tk.Label(
            mouse_box, text="موقع الماوس: — | المسافة عن اللون: —",
            bg="#202838", fg="#9ed0ff", font=("Consolas", 10),
            anchor="w", justify="left"
        )
        self.mouse_info.pack(fill="x", pady=(6, 0))
        tk.Label(
            mouse_box,
            text="اضغط باستمرار على كليك يمين لتفعيل فحص اللون داخل FOV. لا يتم تحريك الماوس تلقائيًا.",
            bg="#202838", fg="#ffca45", wraplength=700, justify="left"
        ).pack(anchor="w", pady=(5, 0))

        body_box = tk.LabelFrame(
            main, text="اختيار موضع العلامة في الرسم",
            bg="#202838", fg="#62a8ff", padx=10, pady=8
        )
        body_box.pack(fill="x", pady=(8, 4))
        body_row = tk.Frame(body_box, bg="#202838")
        body_row.pack(fill="x")
        self.body_canvas = tk.Canvas(
            body_row, width=150, height=190, bg="#151b26",
            highlightthickness=1, highlightbackground="#354154"
        )
        self.body_canvas.pack(side="left", padx=(0, 18))
        self.body_canvas.create_oval(57, 8, 93, 44, outline="#e6edf7", width=3)
        self.body_canvas.create_line(75, 44, 75, 116, fill="#e6edf7", width=4)
        self.body_canvas.create_line(75, 62, 35, 102, fill="#e6edf7", width=4)
        self.body_canvas.create_line(75, 62, 115, 102, fill="#e6edf7", width=4)
        self.body_canvas.create_line(75, 116, 47, 180, fill="#e6edf7", width=4)
        self.body_canvas.create_line(75, 116, 103, 180, fill="#e6edf7", width=4)
        self.body_dot = self.body_canvas.create_oval(
            66, 76, 84, 94, fill="#ffca45", outline=""
        )
        self.body_canvas.bind("<Button-1>", self._body_diagram_click)

        body_choices = tk.Frame(body_row, bg="#202838")
        body_choices.pack(side="left", fill="y")
        for label, value in (("الرأس", "الرأس"), ("الجسم / الصدر", "BODY"), ("الأرجل", "الأرجل")):
            tk.Radiobutton(
                body_choices, text=label, value=value,
                variable=self.body_part, command=self._update_body_dot,
                bg="#202838", fg="white", selectcolor="#354154",
                activebackground="#202838"
            ).pack(anchor="w", pady=9)

        self.status = tk.Label(main, text="متوقف", bg="#171b24",
                               fg="#f0f3f8", font=("Segoe UI", 12, "bold"))
        self.status.pack(anchor="w", pady=(12, 4))
        self.details = tk.Label(main, text="لا يوجد فحص للشاشة حاليًا.",
                                bg="#171b24", fg="#c5cfdd",
                                justify="left", anchor="w",
                                font=("Consolas", 10))
        self.details.pack(fill="x")

        footer = tk.Frame(main, bg="#171b24")
        footer.pack(fill="x", pady=12)
        tk.Button(footer, text="حفظ الإعدادات", command=self.save_settings,
                  bg="#354154", fg="white", relief="flat", padx=12, pady=7).pack(side="right")

        tk.Label(
            main,
            text="التفعيل بكليك يمين، والتتبع بصري فقط دون تحريك تلقائي للماوس. معدل المسح الفعلي يعتمد على أداء الكمبيوتر، والحد الحالي 60 هرتز.",
            bg="#171b24", fg="#9aa7b8", wraplength=700,
            justify="left", font=("Segoe UI", 9)
        ).pack(anchor="w")

    def slider(self, parent, label, var, lo, hi):
        tk.Label(parent, text=label, bg="#202838", fg="#e7edf6",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(5, 0))
        tk.Scale(parent, from_=lo, to=hi, orient="horizontal", variable=var,
                 bg="#202838", fg="white", troughcolor="#354154",
                 highlightthickness=0, length=650).pack(fill="x")

    def _body_diagram_click(self, event):
        if event.y < 52:
            self.body_part.set("الرأس")
        elif event.y < 125:
            self.body_part.set("BODY")
        else:
            self.body_part.set("الأرجل")
        self._update_body_dot()

    def _update_body_dot(self):
        positions = {
            "الرأس": (66, 16, 84, 34),
            "BODY": (66, 76, 84, 94),
            "الأرجل": (66, 145, 84, 163)
        }
        self.body_canvas.coords(self.body_dot, *positions[self.body_part.get()])

    def target_hsv(self):
        value = self.color_hex.get().strip().replace("#", "")
        if len(value) != 6:
            raise ValueError("يجب أن يتكون رمز اللون من 6 خانات بالضبط.")
        rgb = tuple(int(value[i:i+2], 16) for i in (0, 2, 4))
        bgr = np.uint8([[rgb[::-1]]])
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[0, 0]
        return int(hsv[0])

    def start(self):
        if self.running:
            return
        try:
            hue = self.target_hsv()
        except Exception as exc:
            messagebox.showerror("لون غير صالح", str(exc))
            return
        self.running = True
        self.stop_event.clear()
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.badge.config(text="● يعمل", fg="#58d68d")
        self.track_point = None
        self.track_misses = 0
        self.scan_config = {
            "radius": max(40, min(int(self.fov.get()), 700)),
            "sat": max(0, min(int(self.saturation.get()), 255)),
            "val": max(0, min(int(self.brightness.get()), 255)),
            "min_area": max(1, int(self.min_area.get())),
            "target_hz": max(5, min(int(self.scan_rate.get()), 60)),
            "hue": hue,
            "mouse_monitor_enabled": bool(self.mouse_monitor_enabled.get()),
        }
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        self.stop_event.set()
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.badge.config(text="● متوقف", fg="#ff7777")
        self.status.config(text="متوقف")
        self.details.config(text="لا يوجد فحص للشاشة حاليًا.")
        self.mouse_info.config(text="موقع الماوس: — | المسافة عن اللون: —")

    def loop(self):
        try:
            with mss.mss() as sct:
                mon = sct.monitors[1]
                screen_left, screen_top = mon["left"], mon["top"]
                sw, sh = mon["width"], mon["height"]
                cx, cy = screen_left + sw // 2, screen_top + sh // 2
                while not self.stop_event.is_set():
                    started = time.perf_counter()
                    cfg = self.scan_config
                    # Right mouse button activates visual color detection only.
                    # No mouse movement or automatic aiming is performed.
                    if not (user32.GetAsyncKeyState(0x02) & 0x8000):
                        with self.lock:
                            mouse = get_mouse_position() if cfg["mouse_monitor_enabled"] else None
                            mouse_text = (
                                f"موقع الماوس: س={mouse[0]}، ص={mouse[1]} | انتظر كليك يمين"
                                if mouse else "انتظر كليك يمين لتفعيل فحص اللون"
                            )
                            self.ui_data = ("بانتظار كليك يمين", "اضغط باستمرار على زر الماوس الأيمن لتفعيل فحص اللون داخل FOV.", mouse_text)
                        time.sleep(0.02)
                        continue

                    radius = cfg["radius"]
                    sat, val = cfg["sat"], cfg["val"]
                    min_area, target_hz, hue = cfg["min_area"], cfg["target_hz"], cfg["hue"]

                    left = max(screen_left, cx - radius)
                    top = max(screen_top, cy - radius)
                    right = min(screen_left + sw, cx + radius)
                    bottom = min(screen_top + sh, cy + radius)
                    region = {"left": left, "top": top,
                              "width": max(1, right-left), "height": max(1, bottom-top)}
                    shot = np.asarray(sct.grab(region))
                    bgr = cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)
                    hsv_img = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

                    lo_h, hi_h = max(0, hue-8), min(179, hue+8)
                    mask = cv2.inRange(
                        hsv_img, np.array([lo_h, sat, val], np.uint8),
                        np.array([hi_h, 255, 255], np.uint8)
                    )
                    if hue <= 8 or hue >= 171:
                        mask = cv2.bitwise_or(mask, cv2.inRange(
                            hsv_img, np.array([172, sat, val], np.uint8),
                            np.array([179, 255, 255], np.uint8)))
                        mask = cv2.bitwise_or(mask, cv2.inRange(
                            hsv_img, np.array([0, sat, val], np.uint8),
                            np.array([8, 255, 255], np.uint8)))

                    kernel = np.ones((3, 3), np.uint8)
                    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
                    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
                    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    candidates = []
                    for contour in contours:
                        area = cv2.contourArea(contour)
                        if area < min_area:
                            continue
                        x, y, w, h = cv2.boundingRect(contour)
                        tx, ty = left + x + w//2, top + y + h//2
                        dist = math.hypot(tx-cx, ty-cy)
                        if dist <= radius:
                            candidates.append((dist, tx, ty, area))
                    candidates.sort(key=lambda item: item[0])

                    if candidates:
                        if self.track_point is not None:
                            px, py = self.track_point
                            chosen = min(candidates, key=lambda item: math.hypot(item[1]-px, item[2]-py))
                            if math.hypot(chosen[1]-px, chosen[2]-py) > max(90, radius*0.65):
                                chosen = candidates[0]
                        else:
                            chosen = candidates[0]
                        _dist, tx, ty, area = chosen
                        self.track_point = (tx, ty)
                        self.track_misses = 0
                        state = "يتم تتبع اللون المحدد"
                        detail = (f"مركز اللون: س={tx}، ص={ty} | المساحة: {area:.0f} بكسل\n"
                                  f"المناطق المطابقة: {len(candidates)} | نطاق البحث: {radius} بكسل")
                        target = (tx, ty)
                    else:
                        self.track_misses += 1
                        if self.track_misses > 5:
                            self.track_point = None
                        target = self.track_point
                        state = "فُقد اللون — جارٍ البحث" if target is None else "اختفاء مؤقت للون"
                        detail = f"نطاق البحث: {radius} بكسل | المناطق المطابقة: 0"

                    mouse = get_mouse_position() if cfg["mouse_monitor_enabled"] else None
                    if mouse and target:
                        distance = math.hypot(mouse[0]-target[0], mouse[1]-target[1])
                        mouse_text = f"موقع الماوس: س={mouse[0]}، ص={mouse[1]} | المسافة عن اللون: {distance:.1f} بكسل"
                    elif mouse:
                        mouse_text = f"موقع الماوس: س={mouse[0]}، ص={mouse[1]} | لم يُكتشف لون"
                    else:
                        mouse_text = "مراقبة الماوس متوقفة"

                    with self.lock:
                        self.ui_data = (state, detail, mouse_text)

                    elapsed = time.perf_counter() - started
                    time.sleep(max(0.005, (1.0/target_hz)-elapsed))
        except Exception as exc:
            self.root.after(0, lambda msg=str(exc): self.worker_error(msg))

    def poll_status(self):
        with self.lock:
            state, detail, mouse_text = self.ui_data
        if self.running:
            self.status.config(text=state)
            self.details.config(text=detail)
            self.mouse_info.config(text=mouse_text)
        self.root.after(100, self.poll_status)

    def worker_error(self, msg):
        self.stop()
        messagebox.showerror("خطأ في NEXUS", msg)

    def save_settings(self):
        data = {
            "offset": self.offset.get(), "strength": self.strength.get(),
            "fov": self.fov.get(), "scan_rate": self.scan_rate.get(),
            "min_area": self.min_area.get(), "saturation": self.saturation.get(),
            "brightness": self.brightness.get(), "color_hex": self.color_hex.get(),
            "body_part": self.body_part.get(),
            "mouse_monitor_enabled": self.mouse_monitor_enabled.get()
        }
        try:
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("NEXUS", "تم حفظ الإعدادات.")
        except Exception as exc:
            messagebox.showerror("NEXUS", str(exc))

    def load_settings(self):
        if not os.path.exists(SETTINGS):
            return
        try:
            with open(SETTINGS, "r", encoding="utf-8") as f:
                d = json.load(f)
            for key, var in (
                ("offset", self.offset), ("strength", self.strength),
                ("fov", self.fov), ("scan_rate", self.scan_rate),
                ("min_area", self.min_area), ("saturation", self.saturation),
                ("brightness", self.brightness), ("color_hex", self.color_hex),
                ("body_part", self.body_part),
                ("mouse_monitor_enabled", self.mouse_monitor_enabled)
            ):
                if key in d:
                    var.set(d[key])
        except Exception:
            pass

    def close(self):
        self.stop_event.set()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = NexusDesktop(root)
    root.mainloop()