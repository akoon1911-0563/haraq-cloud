t = open("tracker12.py", encoding="utf-8").read()

pad_reader = """import os
try:
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame
    pygame.init()
    pygame.joystick.init()
    HAS_PG = True
except Exception:
    HAS_PG = False

def read_ps5_triggers():
    if not HAS_PG:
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
        l2 = (len(axes) > 4 and axes[4] > 0.15) or (len(axes) > 2 and axes[2] > 0.15) or (joy.get_numbuttons() > 6 and joy.get_button(6))
        r2 = (len(axes) > 5 and axes[5] > 0.15) or (joy.get_numbuttons() > 7 and joy.get_button(7))
        return bool(l2), bool(r2)
    except Exception:
        return False, False
"""

if "read_ps5_triggers" not in t:
    t = pad_reader + "\n" + t

# ربط L2 و R2 مكان كليك يمين ويسار داخل حلقة التتبع في tracker12.py
t = t.replace(
    "right_click = (user32.GetAsyncKeyState(0x02) & 0x8000) != 0",
    "pad_l2, pad_r2 = read_ps5_triggers()\n                right_click = pad_l2"
)
t = t.replace(
    "left_click = (user32.GetAsyncKeyState(0x01) & 0x8000) != 0",
    "left_click = pad_r2"
)

# إعادة عصا التحكم للصفر عند ترك L2 حتى لا يستمر الدوران
t = t.replace(
    "if not right_click:",
    "if not right_click and VPAD is not None:\n                    VPAD.right_joystick_float(x_value_float=0.0, y_value_float=0.0)\n                    VPAD.update()\n                if not right_click:"
)

open("tracker12.py", "w", encoding="utf-8").write(t)
print("TRACKER12_PS5_WIRED_OK")