import os, json, base64, ctypes, threading
import tkinter as tk
import webview
from tracker import HighSpeedTracker

CONFIG_FILE = "nexus_config.json"

class DummyVar:
    def __init__(self, val): self._v = val
    def get(self): return self._v
    def set(self, val): self._v = val

class FOVOverlay:
    def __init__(self):
        self.visible, self.radius, self.root, self.canvas = False, 180, None, None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True); self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "black"); self.root.attributes("-alpha", 0.35)
        self.root.config(bg="black")
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.cx, self.cy = sw // 2, sh // 2
        self.root.geometry(f"{sw}x{sh}+0+0")
        self.canvas = tk.Canvas(self.root, width=sw, height=sh, bg="black", highlightthickness=0)
        self.canvas.pack()
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20)
        except Exception: pass
        self.root.withdraw(); self.root.mainloop()

    def update(self, radius):
        self.radius = radius
        if self.root and self.canvas: self.root.after(0, self._draw)

    def _draw(self):
        self.canvas.delete("all")
        if self.visible:
            self.root.deiconify(); r = self.radius
            self.canvas.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, outline="#FFFFFF", width=2)
        else: self.root.withdraw()

    def toggle(self, radius):
        self.visible = not self.visible; self.update(radius); return self.visible

class NexusAPI:
    def __init__(self):
        self.tracker, self.overlay = HighSpeedTracker(), FOVOverlay()
        s = self._load()
        self.fov, self.strength = DummyVar(s.get("fov", 180)), DummyVar(s.get("strength", 95))
        self.scan_rate, self.min_area = DummyVar(s.get("scan_rate", 240)), DummyVar(s.get("min_area", 6))
        self.target_mode, self.body_part = DummyVar(s.get("target_mode", "MODERN 4")), DummyVar(s.get("body_part", "الرأس"))
        self.custom_drop = DummyVar(s.get("custom_drop", 12))
        self.auto_aim_enabled = DummyVar(s.get("auto_aim", True))
        self.mouse_monitor_enabled = DummyVar(s.get("mouse_monitor", True))
        self.sync()

    def _load(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f: return json.load(f)
            except Exception: pass
        return {}

    def get_init_state(self):
        bg_b64 = ""
        for name in ["bg.jpg", "bg.png", "bg.jpeg"]:
            if os.path.exists(name):
                with open(name, "rb") as f:
                    ext = "png" if name.endswith("png") else "jpeg"
                    bg_b64 = f"data:image/{ext};base64," + base64.b64encode(f.read()).decode()
                break
        return {"fov": self.fov.get(), "strength": self.strength.get(), "scan_rate": self.scan_rate.get(), "min_area": self.min_area.get(), "custom_drop": self.custom_drop.get(), "body_part": self.body_part.get(), "auto_aim": self.auto_aim_enabled.get(), "mouse_monitor": self.mouse_monitor_enabled.get(), "bg": bg_b64}

    def update_param(self, key, val):
        m = {"fov": self.fov, "strength": self.strength, "scan_rate": self.scan_rate, "min_area": self.min_area, "custom_drop": self.custom_drop, "body_part": self.body_part, "auto_aim": self.auto_aim_enabled, "mouse_monitor": self.mouse_monitor_enabled}
        if key in m: m[key].set(val); self.sync()

    def sync(self):
        self.tracker.sync_config(self)
        with self.tracker.lock: self.tracker.cfg["custom_drop"] = int(self.custom_drop.get())
        if self.overlay.visible: self.overlay.update(int(self.fov.get()))

    def toggle_fov(self): return self.overlay.toggle(int(self.fov.get()))
    def start_tracker(self): self.sync(); self.tracker.start(); return True
    def stop_tracker(self): self.tracker.stop(); return False
    def save_config(self):
        d = {"fov": int(self.fov.get()), "strength": int(self.strength.get()), "scan_rate": int(self.scan_rate.get()), "min_area": int(self.min_area.get()), "target_mode": self.target_mode.get(), "body_part": self.body_part.get(), "custom_drop": int(self.custom_drop.get()), "auto_aim": bool(self.auto_aim_enabled.get()), "mouse_monitor": bool(self.mouse_monitor_enabled.get())}
        with open(CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=2)
        return True
    def get_status(self):
        with self.tracker.lock: t, sub, m = self.tracker.status
        return {"main": t, "sub": sub, "mouse": m}
HTML_UI = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="UTF-8"><style>
*{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',Tahoma,sans-serif;user-select:none}
body{background:#05070d;color:#f8fafc;overflow:hidden;height:100vh;width:100vw}
#bg-img{position:fixed;inset:-4%;width:108%;height:108%;object-fit:cover;object-position:center 20%;filter:brightness(.68) contrast(1.12) saturate(1.15);animation:breathe 11s ease-in-out infinite alternate;z-index:0}
@keyframes breathe{0%{transform:scale(1) translate(0,0)}100%{transform:scale(1.06) translate(-8px,-6px)}}
.vignette{position:fixed;inset:0;z-index:1;pointer-events:none;background:radial-gradient(circle at 50% 45%,rgba(6,10,20,.1) 0%,rgba(4,6,14,.76) 100%)}
#fx{position:fixed;inset:0;z-index:2;pointer-events:none}
.app{position:relative;z-index:3;display:flex;flex-direction:column;height:100vh;padding:14px 18px;gap:12px}
.glass{background:rgba(10,14,26,.40);backdrop-filter:blur(10px) saturate(140%);-webkit-backdrop-filter:blur(10px) saturate(140%);border:1px solid rgba(255,255,255,.16);box-shadow:0 12px 35px rgba(0,0,0,.55);border-radius:14px}
.topbar{display:flex;justify-content:space-between;align-items:center;padding:10px 18px}
.brand{display:flex;align-items:center;gap:10px;direction:ltr}.brand h1{font-size:21px;font-weight:800;letter-spacing:1px;text-shadow:0 0 18px rgba(0,245,212,.5)}.brand span{color:#00f5d4}
.tag{font-size:11px;font-weight:700;padding:3px 9px;border-radius:6px;background:rgba(0,245,212,.15);border:1px solid #00f5d4;color:#00f5d4}
.pill{font-size:12px;font-weight:700;padding:4px 12px;border-radius:20px;background:rgba(244,63,94,.18);border:1px solid #f43f5e;color:#fb7185;transition:.25s}
.pill.on{background:rgba(16,185,129,.2);border-color:#10b981;color:#34d399;box-shadow:0 0 15px rgba(16,185,129,.35)}
.actions{display:flex;gap:10px}button{cursor:pointer;border:none;border-radius:9px;font-weight:700;font-size:13px;transition:.2s}
.btn-start{background:linear-gradient(135deg,#00f5d4,#0ea5e9);color:#03131a;padding:8px 18px;box-shadow:0 0 18px rgba(0,245,212,.35)}
.btn-stop{background:rgba(244,63,94,.18);color:#fb7185;border:1px solid rgba(244,63,94,.55);padding:8px 15px}
.grid{display:grid;grid-template-columns:1.05fr .95fr;gap:14px;flex:1;min-height:0}
.panel{padding:14px 16px;display:flex;flex-direction:column;gap:10px}
.sec-title{display:flex;justify-content:space-between;align-items:center;font-size:14px;font-weight:700;color:#e2e8f0;border-bottom:1px solid rgba(255,255,255,.08);padding-bottom:7px}.sec-title small{color:#00f5d4;font-size:11px;letter-spacing:1px}
.card-inner{background:rgba(6,10,20,.36);border:1px solid rgba(255,255,255,.08);border-radius:11px;padding:10px 12px;display:flex;flex-direction:column;gap:9px}
.slider-row{display:flex;flex-direction:column;gap:4px}.slider-head{display:flex;justify-content:space-between;font-size:12.5px;font-weight:600}
.val-badge{background:rgba(0,245,212,.14);color:#00f5d4;border:1px solid rgba(0,245,212,.35);padding:1px 8px;border-radius:6px;font-size:11.5px;direction:ltr}
input[type=range]{-webkit-appearance:none;width:100%;height:5px;background:rgba(255,255,255,.14);border-radius:5px;outline:none}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:15px;height:15px;border-radius:50%;background:#00f5d4;box-shadow:0 0 10px #00f5d4;cursor:pointer}
.opt-row{display:flex;justify-content:space-between;align-items:center;font-size:12.5px;font-weight:600}
.fov-btn{padding:4px 12px;border-radius:7px;font-size:11.5px;background:rgba(255,255,255,.08);color:#cbd5e1;border:1px solid rgba(255,255,255,.18)}.fov-btn.active{background:#fff;color:#05070d;box-shadow:0 0 12px rgba(255,255,255,.6)}
input[type=checkbox]{accent-color:#00f5d4;width:16px;height:16px;cursor:pointer}
.hud-live{margin-top:auto;background:rgba(0,245,212,.08);border:1px solid rgba(0,245,212,.35);border-radius:11px;padding:10px;text-align:center}
.hud-live .m{font-size:14px;font-weight:800;color:#00f5d4}.hud-live .s{font-size:11.5px;color:#cbd5e1;margin-top:2px}.hud-live .c{font-size:12px;font-weight:700;color:#fb7185;margin-top:4px}
.body-wrap{position:relative;flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;background:rgba(4,7,15,.28);border:1px solid rgba(255,255,255,.1);border-radius:12px;overflow:hidden;cursor:crosshair}
.zone-chip{background:rgba(244,63,94,.18);border:1px solid #fb7185;color:#fda4af;padding:2px 10px;border-radius:7px;font-size:12px;font-weight:700}
.footer{display:flex;justify-content:space-between;align-items:center;padding:7px 16px;font-size:12px;color:#cbd5e1}
.btn-save{background:rgba(0,245,212,.16);color:#00f5d4;border:1px solid #00f5d4;padding:5px 14px;font-size:12px}
.btn-reset{background:rgba(255,255,255,.08);color:#cbd5e1;border:1px solid rgba(255,255,255,.16);padding:5px 12px;font-size:12px;margin-right:8px}
</style></head><body>
<img id="bg-img" src="" alt=""><div class="vignette"></div><canvas id="fx"></canvas>
<div class="app">
<div class="glass topbar"><div class="brand"><h1>◈ NEXUS <span>AI</span></h1><div class="tag">V56 TACTICAL</div><div id="pill" class="pill">● متوقف</div></div><div class="actions"><button class="btn-stop" onclick="stopTrk()">■ إيقاف (F10)</button><button class="btn-start" onclick="startTrk()">⚡ تشغيل التتبع (F6)</button></div></div>
<div class="grid">
<div class="glass panel"><div class="sec-title"><span>إعدادات التتبع والأشرطة</span><small>NEURAL ENGINE</small></div>
<div class="card-inner">
<div class="slider-row"><div class="slider-head"><span>القوة وسرعة الالتصاق</span><span class="val-badge" id="v_strength">95 %</span></div><input type="range" id="strength" min="10" max="100" value="95" oninput="setP('strength',this.value,'%')"></div>
<div class="slider-row"><div class="slider-head"><span>نطاق التتبع (FOV)</span><span class="val-badge" id="v_fov">180 px</span></div><input type="range" id="fov" min="60" max="400" value="180" oninput="setP('fov',this.value,'px')"></div>
<div class="slider-row"><div class="slider-head"><span>أقل مساحة للعلامة</span><span class="val-badge" id="v_min_area">6 px</span></div><input type="range" id="min_area" min="3" max="35" value="6" oninput="setP('min_area',this.value,'px')"></div>
<div class="slider-row"><div class="slider-head"><span>سرعة الفحص (FPS)</span><span class="val-badge" id="v_scan_rate">240 FPS</span></div><input type="range" id="scan_rate" min="60" max="240" value="240" oninput="setP('scan_rate',this.value,'FPS')"></div>
</div>
<div class="card-inner">
<div class="opt-row"><span>دائرة النطاق البيضاء الشفافة (FOV)</span><button id="fovBtn" class="fov-btn" onclick="togFov()">OFF | مطفأ</button></div>
<div class="opt-row"><span>تفعيل القفل التلقائي عند التصويب (كليك يمين)</span><input type="checkbox" id="auto_aim" checked onchange="setChk('auto_aim',this.checked)"></div>
<div class="opt-row"><span>عرض إحداثيات الماوس والمسافة الحية</span><input type="checkbox" id="mouse_monitor" checked onchange="setChk('mouse_monitor',this.checked)"></div>
</div>
<div class="hud-live"><div class="m" id="h_main">في انتظار التشغيل...</div><div class="s" id="h_sub">اضغط تشغيل التتبع أو F6</div><div class="c" id="h_mouse">موقع الماوس: — | المسافة: —</div></div>
</div>
<div class="glass panel"><div class="sec-title"><span>نقطة التصويب على المقاتل 3D</span><span class="zone-chip" id="zoneChip">الرأس (12 px)</span></div>
<div class="slider-row"><input type="range" id="custom_drop" min="0" max="75" value="12" oninput="setDrop(this.value)"></div>
<div class="body-wrap" id="bodyWrap" onmousedown="pickBody(event)" onmousemove="if(event.buttons===1)pickBody(event)">
<svg id="opSvg" viewBox="0 0 320 410" width="100%" height="100%"><defs>
<radialGradient id="holoBase" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#00f5d4" stop-opacity=".55"/><stop offset="100%" stop-color="#00f5d4" stop-opacity="0"/></radialGradient>
<linearGradient id="armorGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#475569"/><stop offset="50%" stop-color="#1e293b"/><stop offset="100%" stop-color="#0f172a"/></linearGradient>
<linearGradient id="vestGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#64748b"/><stop offset="50%" stop-color="#334155"/><stop offset="100%" stop-color="#0f172a"/></linearGradient>
<linearGradient id="visorGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#ef4444"/><stop offset="50%" stop-color="#f97316"/><stop offset="100%" stop-color="#ef4444"/></linearGradient>
<filter id="glow"><feGaussianBlur stdDeviation="2.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<ellipse cx="160" cy="384" rx="95" ry="18" fill="url(#holoBase)"/><ellipse cx="160" cy="384" rx="74" ry="12" fill="none" stroke="#00f5d4" stroke-width="1.5" stroke-dasharray="6 4"/>
<polygon points="160,10 168,20 160,30 152,20" fill="#00f5d4" stroke="#ffffff" stroke-width="1.2" filter="url(#glow)"/>
<path d="M136,68 C136,42 184,42 184,68 L182,92 C174,102 146,102 138,92 Z" fill="url(#armorGrad)" stroke="#94a3b8" stroke-width="1.5"/>
<path d="M142,66 Q160,72 178,66 L175,77 Q160,82 145,77 Z" fill="url(#visorGrad)" filter="url(#glow)"/>
<path d="M144,82 L160,97 L176,82 L171,94 L160,101 L149,94 Z" fill="#0f172a" stroke="#64748b" stroke-width="1"/>
<path d="M144,98 L176,98 L186,114 L134,114 Z" fill="#1e293b" stroke="#475569" stroke-width="1"/>
<path d="M114,114 Q160,106 206,114 L196,178 L184,222 L136,222 L124,178 Z" fill="url(#vestGrad)" stroke="#94a3b8" stroke-width="1.5"/>
<path d="M128,122 L156,125 L154,158 L131,154 Z" fill="#1e293b" stroke="#38bdf8" stroke-width="1"/><path d="M192,122 L164,125 L166,158 L189,154 Z" fill="#1e293b" stroke="#38bdf8" stroke-width="1"/>
<circle cx="160" cy="142" r="6" fill="#00f5d4" filter="url(#glow)"/>
<rect x="142" y="166" width="15" height="12" rx="2" fill="#0f172a" stroke="#64748b"/><rect x="163" y="166" width="15" height="12" rx="2" fill="#0f172a" stroke="#64748b"/>
@'
<script>
let running = false;
function zoneName(px) {
  if (px <= 4) return "على العلامة مباشرة";
  if (px <= 16) return "الرأس";
  if (px <= 24) return "الرقبة";
  if (px <= 38) return "الصدر";
  if (px <= 54) return "البطن";
  return "الأرجل";
}
function setDrop(v) {
  let px = parseInt(v);
  document.getElementById('custom_drop').value = px;
  let z = zoneName(px);
  document.getElementById('zoneChip').innerText = z + " (" + px + " px)";
  let y = 20 + (px / 75.0) * 355;
  document.getElementById('aimLine').setAttribute('y1', y);
  document.getElementById('aimLine').setAttribute('y2', y);
  document.getElementById('aimOuter').setAttribute('cy', y);
  document.getElementById('aimDot').setAttribute('cy', y);
  if (window.pywebview) {
    pywebview.api.update_param('custom_drop', px);
    pywebview.api.update_param('body_part', z);
  }
}
function pickBody(e) {
  let r = document.getElementById('bodyWrap').getBoundingClientRect();
  let y = Math.max(0.05, Math.min(0.94, (e.clientY - r.top) / r.height));
  setDrop(Math.round(((y - 0.05) / 0.89) * 75));
}
function setP(k, v, u) {
  document.getElementById('v_' + k).innerText = v + ' ' + u;
  if (window.pywebview) pywebview.api.update_param(k, parseInt(v));
}
function setChk(k, v) {
  if (window.pywebview) pywebview.api.update_param(k, v);
}
function togFov() {
  if (window.pywebview) pywebview.api.toggle_fov().then(on => {
    let b = document.getElementById('fovBtn');
    b.innerText = on ? "ON | مفعّل" : "OFF | مطفأ";
    b.className = on ? "fov-btn active" : "fov-btn";
  });
}
function startTrk() {
  if (window.pywebview) pywebview.api.start_tracker().then(() => {
    running = true;
    let p = document.getElementById('pill');
    p.innerText = "● مفعل ويعمل الآن";
    p.className = "pill on";
  });
}
function stopTrk() {
  if (window.pywebview) pywebview.api.stop_tracker().then(() => {
    running = false;
    let p = document.getElementById('pill');
    p.innerText = "● متوقف";
    p.className = "pill";
  });
}
function saveAll() {
  if (window.pywebview) pywebview.api.save_config().then(() => {
    let f = document.getElementById('footMsg');
    f.innerText = "✔ تم حفظ الإعدادات بنجاح";
    f.style.color = "#00f5d4";
    setTimeout(() => {
      f.innerText = "F6 تشغيل التتبع • F10 إيقاف فوري • NEXUS GLASS HUD";
      f.style.color = "#cbd5e1";
    }, 2000);
  });
}
function resetAll() {
  ['strength', 'fov', 'min_area', 'scan_rate'].forEach((k, i) => {
    let d = [95, 180, 6, 240][i], u = ['%', 'px', 'px', 'FPS'][i];
    document.getElementById(k).value = d;
    setP(k, d, u);
  });
  setDrop(12);
  saveAll();
}
document.addEventListener('keydown', e => {
  if (e.key === 'F6') startTrk();
  if (e.key === 'F10') stopTrk();
});
window.addEventListener('pywebviewready', () => {
  pywebview.api.get_init_state().then(st => {
    if (st.bg) document.getElementById('bg-img').src = st.bg;
    document.getElementById('strength').value = st.strength; setP('strength', st.strength, '%');
    document.getElementById('fov').value = st.fov; setP('fov', st.fov, 'px');
    document.getElementById('min_area').value = st.min_area; setP('min_area', st.min_area, 'px');
    document.getElementById('scan_rate').value = st.scan_rate; setP('scan_rate', st.scan_rate, 'FPS');
    document.getElementById('auto_aim').checked = st.auto_aim;
    document.getElementById('mouse_monitor').checked = st.mouse_monitor;
    setDrop(st.custom_drop);
  });
  setInterval(() => {
    pywebview.api.get_status().then(s => {
      document.getElementById('h_main').innerText = s.main;
      document.getElementById('h_sub').innerText = s.sub;
      document.getElementById('h_mouse').innerText = s.mouse;
    });
  }, 120);
});
const cvs = document.getElementById('fx'), ctx = cvs.getContext('2d');
function resize() { cvs.width = window.innerWidth; cvs.height = window.innerHeight; }
window.onresize = resize; resize();
const pts = Array.from({length: 36}, () => ({
  x: Math.random() * cvs.width,
  y: Math.random() * cvs.height,
  vx: (Math.random() - 0.5) * 0.9,
  vy: (Math.random() - 0.5) * 0.9,
  r: Math.random() * 2.2 + 1,
  c: Math.random() > 0.4 ? '#00f5d4' : '#f43f5e'
}));
function anim() {
  ctx.clearRect(0, 0, cvs.width, cvs.height);
  let sp = running ? 2.2 : 1.0;
  pts.forEach(p => {
    p.x += p.vx * sp; p.y += p.vy * sp;
    if (p.x < 0 || p.x > cvs.width) p.vx *= -1;
    if (p.y < 0 || p.y > cvs.height) p.vy *= -1;
    ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
    ctx.fillStyle = p.c; ctx.globalAlpha = 0.7; ctx.fill();
  });
  requestAnimationFrame(anim);
}
anim();
</script>
</body>
</html>"""

if __name__ == "__main__":
    api = NexusAPI()
    win = webview.create_window("NEXUS AI — Tactical Glass HUD", html=HTML_UI, js_api=api, width=1080, height=720, resizable=False, background_color="#05070d")
    webview.start()
