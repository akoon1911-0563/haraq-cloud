import os, subprocess, hashlib, datetime, urllib.request, tkinter as tk
from tkinter import messagebox

SECRET_SALT = "NEXUS_V556_PRIVATE_KEY_2026"
LICENSE_FILE = os.path.join(os.getenv("APPDATA", "."), "nexus_v99_timed.lic")

def get_hwid() -> str:
    try:
        out = subprocess.check_output("wmic csproduct get uuid", shell=True, stderr=subprocess.DEVNULL).decode(errors="ignore")
        lines = [l.strip() for l in out.splitlines() if l.strip() and "UUID" not in l]
        base = lines[0] if lines else os.environ.get("COMPUTERNAME", "UNKNOWN")
    except Exception:
        base = os.environ.get("COMPUTERNAME", "UNKNOWN")
    h = hashlib.sha256(base.encode()).hexdigest().upper()
    return f"NX-{h[:4]}-{h[4:8]}"

def get_real_date() -> datetime.date:
    try:
        req = urllib.request.urlopen("https://google.com", timeout=3)
        date_str = req.headers.get("Date")
        if date_str:
            dt = datetime.datetime.strptime(date_str, "%a, %d %b %Y %H:%M:%S %Z")
            return dt.date()
    except Exception:
        pass
    return datetime.date.today()

def make_timed_key(hwid: str, days: int) -> str:
    if days <= 0:
        exp = "99991231"
    else:
        exp = (get_real_date() + datetime.timedelta(days=days)).strftime("%Y%m%d")
    raw = f"{hwid.strip().upper()}|{exp}|{SECRET_SALT}".encode("utf-8")
    sig = hashlib.sha256(raw).hexdigest().upper()[:12]
    return f"{exp}-{sig}"

def check_key_valid(hwid: str, key: str) -> tuple[bool, str]:
    try:
        parts = key.strip().upper().split("-")
        if len(parts) != 2 or len(parts[0]) != 8:
            return False, "صيغة الكود غير صحيحة!"
        exp, sig = parts[0], parts[1]
        raw = f"{hwid.strip().upper()}|{exp}|{SECRET_SALT}".encode("utf-8")
        expected_sig = hashlib.sha256(raw).hexdigest().upper()[:12]
        if sig != expected_sig:
            return False, "كود التفعيل غير صحيح لهذا الجهاز!"
        if exp != "99991231":
            exp_date = datetime.datetime.strptime(exp, "%Y%m%d").date()
            if get_real_date() > exp_date:
                return False, f"انتهت صلاحية هذا الكود بتاريخ ({exp_date})!"
        return True, "تم التفعيل بنجاح"
    except Exception:
        return False, "خطأ في قراءة الكود!"

def verify_license() -> bool:
    hwid = get_hwid()
    if os.path.exists(LICENSE_FILE):
        try:
            saved_key = open(LICENSE_FILE, "r").read().strip()
            ok, _ = check_key_valid(hwid, saved_key)
            if ok:
                return True
        except Exception:
            pass

    state = {"ok": False}
    win = tk.Tk()
    win.title("NEXUS AI — تفعيل الجهاز")
    win.geometry("420x255")
    win.configure(bg="#090E1C")
    win.resizable(False, False)

    tk.Label(win, text="البرنامج محمي — أدخل كود التفعيل", bg="#090E1C", fg="#00F5D4", font=("Segoe UI", 12, "bold")).pack(pady=(16, 6))
    tk.Label(win, text="انسخ رقم جهازك وأرسله للمطور للحصول على الكود:", bg="#090E1C", fg="#CBD5E1", font=("Segoe UI", 9)).pack()

    id_box = tk.Entry(win, justify="center", font=("Consolas", 12, "bold"), bg="#121D36", fg="#FFFFFF", relief="flat")
    id_box.insert(0, hwid)
    id_box.pack(pady=8, ipady=4, ipadx=10)

    key_entry = tk.Entry(win, justify="center", font=("Consolas", 12), bg="#121D36", fg="#00F5D4", insertbackground="#FFFFFF")
    key_entry.pack(pady=6, ipady=4, ipadx=25)

    def activate():
        k = key_entry.get().strip().upper()
        ok, msg = check_key_valid(hwid, k)
        if ok:
            with open(LICENSE_FILE, "w") as f:
                f.write(k)
            state["ok"] = True
            win.destroy()
        else:
            messagebox.showerror("تنبيه التفعيل", msg)

    tk.Button(win, text="تفعيل وتشغيل", bg="#00F5D4", fg="#03131A", font=("Segoe UI", 10, "bold"), relief="flat", padx=20, pady=5, command=activate).pack(pady=10)
    win.mainloop()
    return state["ok"]