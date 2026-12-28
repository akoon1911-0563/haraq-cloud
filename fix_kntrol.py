s = open("vBorn13.py", encoding="utf-8").read()

ps5_patch = """import os, ctypes
try:
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame
    pygame.init()
    pygame.joystick.init()
    HAS_PG = True
except Exception:
    HAS_PG = False

try:
    import vgamepad as vg
    VPAD = vg.VX360Gamepad()
except Exception:
    VPAD = None

def get_pad_triggers():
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
        l2 = (len(axes) > 4 and axes[4] > 0.25) or (len(axes) > 2 and axes[2] > 0.25) or (joy.get_numbuttons() > 6 and joy.get_button(6))
        r2 = (len(axes) > 5 and axes[5] > 0.25) or (joy.get_numbuttons() > 7 and joy.get_button(7))
        return bool(l2), bool(r2)
    except Exception:
        return False, False
"""

if "get_pad_triggers" not in s:
    s = ps5_patch + "\n" + s

s = s.replace(
    "if aim_pad or fire_pad:",
    "pg_l2, pg_r2 = get_pad_triggers()\n    aim_pad = aim_pad or pg_l2\n    fire_pad = fire_pad or pg_r2\n    if aim_pad or fire_pad:"
)

old_mv = """def move_mouse_direct(dx, dy):
    ix, iy = int(round(dx)), int(round(dy))
    if ix != 0 or iy != 0:
        user32.mouse_event(0x0001, ix, iy, 0, 0)"""

new_mv = """def move_mouse_direct(dx, dy):
    if VPAD is not None:
        rx = max(-1.0, min(1.0, dx / 22.0))
        ry = max(-1.0, min(1.0, -dy / 22.0))
        VPAD.right_joystick_float(x_value_float=rx, y_value_float=ry)
        VPAD.update()
        return
    ix, iy = int(round(dx)), int(round(dy))
    if ix != 0 or iy != 0:
        user32.mouse_event(0x0001, ix, iy, 0, 0)"""

s = s.replace(old_mv, new_mv)
open("vBorn13.py", "w", encoding="utf-8").write(s)
print("VBORN13_PS5_READY")
