import tkinter as tk
import math

BODY_POINTS = {
    "على العلامة مباشرة": (80, 12),
    "الرأس": (80, 44),
    "الرقبة": (80, 64),
    "الصدر": (80, 92),
    "البطن": (80, 124),
    "الأرجل": (80, 175),
}

class HumanBodySelector(tk.LabelFrame):
    def __init__(self, parent, body_part_var):
        super().__init__(
            parent,
            text="2. مكان الطلق على الجسم أسفل اللون (انقر على المجسم)",
            bg="#202838", fg="#62a8ff", padx=12, pady=8
        )
        self.body_part = body_part_var

        row = tk.Frame(self, bg="#202838")
        row.pack(fill="x")

        self.canvas = tk.Canvas(
            row, width=160, height=215, bg="#121722",
            highlightthickness=1, highlightbackground="#354154", cursor="hand2"
        )
        self.canvas.pack(side="left", padx=(0, 18))
        self._draw_body()
        self.canvas.bind("<Button-1>", self._on_click)

        choices = tk.Frame(row, bg="#202838")
        choices.pack(side="left", fill="both", expand=True)
        tk.Label(
            choices, text="اختر مكان التصويب أسفل العلامة:",
            bg="#202838", fg="#ffca45", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", pady=(0, 4))

        grid_f = tk.Frame(choices, bg="#202838")
        grid_f.pack(fill="x")
        parts = ["على العلامة مباشرة", "الرأس", "الرقبة", "الصدر", "البطن", "الأرجل"]
        for i, p in enumerate(parts):
            tk.Radiobutton(
                grid_f, text=p, value=p, variable=self.body_part,
                command=self.update_dot, bg="#202838", fg="white",
                selectcolor="#354154", activebackground="#202838",
                font=("Segoe UI", 9, "bold")
            ).grid(row=i // 2, column=i % 2, sticky="w", padx=6, pady=4)

        self.target_lbl = tk.Label(
            choices, text="مكان الطلق المختار: الصدر",
            bg="#202838", fg="#4ee47e", font=("Segoe UI", 10, "bold")
        )
        self.target_lbl.pack(anchor="w", pady=(10, 0))
        self.update_dot()

    def _draw_body(self):
        c, sk, ol = self.canvas, "#2a384c", "#62a8ff"
        c.create_oval(72, 4, 88, 20, fill="#ff0000", outline="#ffffff", width=1)
        c.create_oval(62, 28, 98, 60, fill=sk, outline=ol, width=2)
        c.create_rectangle(73, 59, 87, 70, fill=sk, outline=ol, width=1)
        c.create_polygon(54, 70, 106, 70, 100, 140, 60, 140, fill=sk, outline=ol, width=2)
        c.create_polygon(54, 72, 38, 72, 24, 130, 36, 133, 50, 90, fill=sk, outline=ol, width=2)
        c.create_polygon(106, 72, 122, 72, 136, 130, 124, 133, 110, 90, fill=sk, outline=ol, width=2)
        c.create_polygon(60, 140, 78, 140, 74, 208, 58, 208, fill=sk, outline=ol, width=2)
        c.create_polygon(82, 140, 100, 140, 102, 208, 86, 208, fill=sk, outline=ol, width=2)
        for px, py in BODY_POINTS.values():
            c.create_oval(px - 3, py - 3, px + 3, py + 3, fill="#9ed0ff", outline="")
        self.aim_ring = c.create_oval(70, 82, 90, 102, outline="#ffca45", width=2)
        self.body_dot = c.create_oval(76, 88, 84, 96, fill="#4ee47e", outline="")

    def _on_click(self, ev):
        cp = min(BODY_POINTS.keys(), key=lambda k: math.hypot(BODY_POINTS[k][0] - ev.x, BODY_POINTS[k][1] - ev.y))
        self.body_part.set(cp)
        self.update_dot()

    def update_dot(self):
        p = self.body_part.get()
        if p not in BODY_POINTS:
            p = "الصدر"
            self.body_part.set(p)
        px, py = BODY_POINTS[p]
        self.canvas.coords(self.aim_ring, px - 10, py - 10, px + 10, py + 10)
        self.canvas.coords(self.body_dot, px - 4, py - 4, px + 4, py + 4)
        self.target_lbl.config(text=f"مكان الطلق المختار: {p}")