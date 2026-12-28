import os, sys, time, hashlib, base64, subprocess, tkinter as tk
from tkinter import messagebox

SECRET = b"QOWA_MOD_2026_ULTRA_LOCK_#9981"
EDITION = "ALL"
LIC_DIR = os.path.join(os.getenv("APPDATA", "."), "QOWA_Licenses")
os.makedirs(LIC_DIR, exist_ok=True)
LICENSE_FILE = os.path.join(LIC_DIR, f"{EDITION}.lic")
USED_FILE = os.path.join(LIC_DIR, "used_nonces.dat")

def get_hwid() -> str:
    try:
        out = subprocess.check_output("wmic csproduct get uuid", shell=True, stderr=subprocess.DEVNULL).decode(errors="ignore")
        lines = [l.strip() for l in out.splitlines() if l.strip() and "UUID" not in l]
        if lines:
            return hashlib.sha256(lines[0].encode()).hexdigest().upper()[:16]
    except Exception:
        pass
    return hashlib.sha256(os.getenv("COMPUTERNAME", "PC").encode()).hexdigest().upper()[:16]

def check_key_valid(hwid: str, key: str, allow_used: bool = False):
    try:
        k = key.strip()
        if not k.startswith("QOWA-"):
            return False, "صيغة الكود غير صحيحة!"
        b64 = k[5:] + ("=" * ((4 - len(k[5:]) % 4) % 4))
        decoded = base64.urlsafe_b64decode(b64.encode()).decode("utf-8")
        parts = decoded.split("|")
        if len(parts) != 5:
            return False, "الكود تالف أو ناقص!"
        ed, khwid, exp_s, nonce, sig = parts
        if ed != EDITION and EDITION != "ALL":
            return False, f"هذا الكود مخصص لنسخة ({ed}) وليس ({EDITION})!"
        if khwid.upper() != hwid.strip().upper():
            return False, "كود التفعيل غير مرتبط بهذا الجهاز (HWID)!"
        raw = f"{ed}|{khwid}|{exp_s}|{nonce}"
        expected_sig = hashlib.sha256(SECRET + raw.encode()).hexdigest()[:14].upper()
        if sig.upper() != expected_sig:
            return False, "توقيع الكود غير صحيح!"
        if int(time.time()) > int(exp_s):
            return False, "انتهت صلاحية كود التفعيل!"
        if not allow_used and os.path.exists(USED_FILE):
            if nonce in open(USED_FILE, "r", encoding="utf-8", errors="ignore").read().splitlines():
                return False, "هذا الكود مستخدم مسبقاً (يُستخدم لمرة واحدة فقط)!"
        return True, nonce
    except Exception:
        return False, "فشل التحقق من الكود!"

def verify_license() -> bool:
    hwid = get_hwid()
    if os.path.exists(LICENSE_FILE):
        try:
            saved_key = open(LICENSE_FILE, "r", encoding="utf-8").read().strip()
            ok, _ = check_key_valid(hwid, saved_key, allow_used=True)
            if ok:
                return True
        except Exception:
            pass

    res = {"ok": False}
    win = tk.Tk()
    win.title(f"تفعيل QOWA | {EDITION}")
    win.geometry("440x290")
    win.configure(bg="#060B14")
    win.resizable(False, False)
    win.attributes("-topmost", True)

    tk.Label(win, text=f"تفعيل نسخة {EDITION}", font=("Segoe UI", 15, "bold"), fg="#1E90FF", bg="#060B14").pack(pady=(16, 6))
    tk.Label(win, text="انسخ رقم جهازك (HWID) وأرسله للمطور للحصول على الكود:", font=("Segoe UI", 9), fg="#FFFFFF", bg="#060B14").pack()

    id_box = tk.Entry(win, justify="center", font=("Consolas", 12, "bold"), bg="#0D1626", fg="#FFFFFF", relief="flat", width=26)
    id_box.insert(0, hwid)
    id_box.config(state="readonly")
    id_box.pack(pady=8, ipady=4)

    tk.Label(win, text="أدخل كود التفعيل:", font=("Segoe UI", 10, "bold"), fg="#FFFFFF", bg="#060B14").pack(pady=(4, 2))
    key_entry = tk.Entry(win, justify="center", font=("Consolas", 11), bg="#0D1626", fg="#00F5D4", insertbackground="#FFFFFF", width=38)
    key_entry.pack(pady=4, ipady=4)

    def on_act():
        k = key_entry.get().strip()
        ok, info = check_key_valid(hwid, k, allow_used=False)
        if ok:
            with open(LICENSE_FILE, "w", encoding="utf-8") as f:
                f.write(k)
            with open(USED_FILE, "a", encoding="utf-8") as f:
                f.write(info + "\n")
            res["ok"] = True
            messagebox.showinfo("تم التفعيل", "تم تفعيل البرنامج بنجاح!")
            win.destroy()
        else:
            messagebox.showerror("فشل التفعيل", info)

    tk.Button(win, text="تفعيل الآن", command=on_act, font=("Segoe UI", 11, "bold"), bg="#1E90FF", fg="#FFFFFF", relief="flat", width=20, pady=4).pack(pady=12)
    win.protocol("WM_DELETE_WINDOW", win.destroy)
    win.mainloop()
    return res["ok"]



