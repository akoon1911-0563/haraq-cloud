import tkinter as tk
from auth import make_timed_key

win = tk.Tk()
win.title("NEXUS AI — صانع الأكواد المؤقتة")
win.geometry("440x320")
win.configure(bg="#090E1C")
win.resizable(False, False)

tk.Label(win, text="صانع أكواد التفعيل المؤقتة", bg="#090E1C", fg="#00F5D4", font=("Segoe UI", 12, "bold")).pack(pady=(14, 4))
tk.Label(win, text="الصق رقم جهاز العميل (NX-XXXX-XXXX):", bg="#090E1C", fg="#CBD5E1", font=("Segoe UI", 9)).pack()

hwid_in = tk.Entry(win, justify="center", font=("Consolas", 12, "bold"), bg="#121D36", fg="#FFFFFF", insertbackground="#FFFFFF")
hwid_in.pack(pady=6, ipady=4, ipadx=15)

days_var = tk.IntVar(value=7)
opts_frame = tk.Frame(win, bg="#090E1C")
opts_frame.pack(pady=6)

for label, d in [("يوم 1", 1), ("3 أيام", 3), ("أسبوع", 7), ("شهر", 30), ("مفتوح", 0)]:
    tk.Radiobutton(opts_frame, text=label, variable=days_var, value=d, bg="#090E1C", fg="#FFFFFF", selectcolor="#121D36", activebackground="#090E1C", activeforeground="#00F5D4", font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)

out_box = tk.Entry(win, justify="center", font=("Consolas", 12, "bold"), bg="#121D36", fg="#10B981", relief="flat")
out_box.pack(pady=6, ipady=4, ipadx=25)

msg = tk.Label(win, text="", bg="#090E1C", fg="#00F5D4", font=("Segoe UI", 9))
msg.pack()

def generate():
    h = hwid_in.get().strip()
    if not h:
        return
    d = days_var.get()
    key = make_timed_key(h, d)
    out_box.delete(0, tk.END)
    out_box.insert(0, key)
    win.clipboard_clear()
    win.clipboard_append(key)
    dur_txt = "مفتوح للأبد" if d == 0 else f"لمدة {d} يوم"
    msg.config(text=f"✔ تم توليد الكود ({dur_txt}) ونسخه تلقائياً!")

tk.Button(win, text="توليد ونسخ الكود", bg="#00F5D4", fg="#03131A", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=6, command=generate).pack(pady=10)
win.mainloop()