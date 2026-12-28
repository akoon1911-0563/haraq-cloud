import os

base = open("main.py", encoding="utf-8").read()

helper = """    def _check_game(self):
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

if __name__ =="""

new_start = """    def start_trk(self):
        self._w_ = True
        ok, win_name = self._check_game()
        if ok:
            self.sync()
            self.tracker.start()
            self.pill.config(text=f"ACTIVE {self._mode} V2", fg="#06070a", bg="#00f2fe")
        else:
            self.tracker.stop()
            self.pill.config(text=f"WAIT {self._mode} ({win_name})", fg="#f59e0b", bg="#1f1a0d")"""

for m in ("MW3", "MW4"):
    s = base.replace("burn_config.json", f"cfg_{m.lower()}_v2.json")
    s = s.replace("BURN 3D", f"{m} V2")
    s = s.replace("self._animate_3d()", f"self._animate_3d(); self._mode='{m}'; self._w_=False; self._g()")
    s = s.replace("    def start_trk(self):\n        self.sync()\n        self.tracker.start()\n        self.pill.config(text=\"● مفعل ويعمل الآن\", fg=\"#06070a\", bg=\"#00f2fe\")", new_start)
    s = s.replace("def stop_trk(self):", "def stop_trk(self):\n        self._w_ = False")
    s = s.replace("if __name__ ==", helper)
    open(f"run_{m.lower()}_v2.py", "w", encoding="utf-8").write(s)

print("V2_SCRIPTS_CREATED_OK") 