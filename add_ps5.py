import os

t = open("tracker.py", encoding="utf-8").read()

ps5_block = """import os, time, ctypes, math, threading, cv2, mss
from collections import deque
import numpy as np

try:
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame
    pygame.init()
    pygame.joystick.init()
    HAS_PAD = True
except Exception:
    HAS_PAD = False

def get_pad_triggers():
    if not HAS_PAD:
        return False, False
    try:
        pygame.event.pump()
        if pygame.joystick.get_count() == 0:
            pygame.joystick.quit()
            pygame.joystick.init()
            return False, False
        joy = pygame.joystick.Joystick(0)
        if not joy.get_init():
            joy.init()
        axes = [joy.get_axis(i) for i in range(joy.get_numaxes())]
        l2 = (len(axes) > 4 and axes[4] > 0.25) or (len(axes) > 2 and axes[2] > 0.25) or (joy.get_numbuttons() > 6 and joy.get_button(6))
        r2 = (len(axes) > 5 and axes[5] > 0.25) or (joy.get_numbuttons() > 7 and joy.get_button(7))
        return bool(l2), bool(r2)
    except Exception:
        return False, False
"""

if "get_pad_triggers" not in t:
    t = t.replace("import os, time, ctypes, math, threading, cv2, mss\nfrom collections import deque\nimport numpy as np", ps5_block, 1)
    t = t.replace(
        "right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0\n                left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0",
        "pad_l2, pad_r2 = get_pad_triggers()\n                right_click = ((user32.GetAsyncKeyState(0x02) & 0x8000) != 0) or pad_l2\n                left_click = ((user32.GetAsyncKeyState(0x01) & 0x8000) != 0) or pad_r2"
    )
    open("tracker.py", "w", encoding="utf-8").write(t)

ds4_auto = """import subprocess, glob
for _p in glob.glob(r"C:\\**\\DS4Windows.exe", recursive=True):
    try:
        subprocess.Popen([_p, "-m"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        break
    except Exception:
        pass
"""

for fn in ("run_mw3_v2.py", "run_mw4_v2.py"):
    if os.path.exists(fn):
        s = open(fn, encoding="utf-8").read()
        if "DS4Windows.exe" not in s:
            open(fn, "w", encoding="utf-8").write(ds4_auto + "\n" + s)

print("PS5_AND_DS4_LINKED_OK")