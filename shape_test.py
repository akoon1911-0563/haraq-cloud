import cv2
import numpy as np
import math
import random

WIDTH, HEIGHT = 1100, 700
WINDOW = "NEXUS AI - COLOR TRACKING SIMULATOR"

# إنشاء الأجسام
objects = []

colors = [
    ("RED", (0, 0, 255), 12),
    ("BLUE", (255, 0, 0), 4),
    ("YELLOW", (0, 255, 255), 3)
]

for name, color, count in colors:
    for _ in range(count):
        objects.append({
            "name": name,
            "color": color,
            "x": random.randint(80, WIDTH - 80),
            "y": random.randint(80, HEIGHT - 80),
            "vx": random.uniform(-2.5, 2.5),
            "vy": random.uniform(-2.5, 2.5),
            "radius": random.randint(12, 19)
        })

marker = [WIDTH // 2, HEIGHT // 2]
holding = False
selected = None

cv2.namedWindow(WINDOW)

def nothing(value):
    pass

cv2.createTrackbar("FOV Size", WINDOW, 220, 350, nothing)
cv2.createTrackbar("Tracking Speed", WINDOW, 80, 100, nothing)

def mouse_callback(event, x, y, flags, param):
    global holding

    if event == cv2.EVENT_RBUTTONDOWN:
        holding = True

    elif event == cv2.EVENT_RBUTTONUP:
        holding = False

cv2.setMouseCallback(WINDOW, mouse_callback)

while True:
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)

    fov = cv2.getTrackbarPos("FOV Size", WINDOW)
    speed = cv2.getTrackbarPos("Tracking Speed", WINDOW)

    center = (WIDTH // 2, HEIGHT // 2)

    # تحريك ورسم الأجسام
    for obj in objects:
        obj["x"] += obj["vx"]
        obj["y"] += obj["vy"]

        if obj["x"] < 30 or obj["x"] > WIDTH - 30:
            obj["vx"] *= -1

        if obj["y"] < 30 or obj["y"] > HEIGHT - 30:
            obj["vy"] *= -1

        pos = (int(obj["x"]), int(obj["y"]))

        cv2.circle(
            frame, pos, obj["radius"],
            obj["color"], -1
        )

        if obj["name"] != "RED":
            cv2.circle(frame, pos, obj["radius"] + 3,
                       (100, 100, 100), 1)

    # البحث عن أقرب جسم أحمر داخل FOV
    selected = None
    closest_distance = float("inf")

    for obj in objects:
        if obj["name"] != "RED":
            continue

        distance_from_center = math.dist(
            center, (obj["x"], obj["y"])
        )

        if distance_from_center <= fov:
            if distance_from_center < closest_distance:
                closest_distance = distance_from_center
                selected = obj

    # تحريك علامة التتبع المرئية داخل المحاكي
    if holding and selected is not None:
        factor = max(0.01, speed / 100 * 0.45)

        marker[0] += (selected["x"] - marker[0]) * factor
        marker[1] += (selected["y"] - marker[1]) * factor

    # رسم FOV
    cv2.circle(frame, center, fov, (0, 255, 0), 2)

    # رسم علامة التتبع
    marker_pos = (int(marker[0]), int(marker[1]))

    cv2.drawMarker(
        frame, marker_pos,
        (255, 255, 255),
        cv2.MARKER_CROSS, 28, 2
    )

    # تحديد الجسم الأحمر المختار
    if selected is not None:
        cv2.circle(
            frame,
            (int(selected["x"]), int(selected["y"])),
            selected["radius"] + 8,
            (255, 255, 255), 2
        )

    status = "TRACKING RED" if holding and selected else "WAITING"

    cv2.putText(frame, status, (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8, (0, 255, 0), 2)

    cv2.putText(frame, "RED: 12 | BLUE: 4 | YELLOW: 3",
                (20, 70), cv2.FONT_HERSHEY_SIMPLEX,
                0.6, (255, 255, 255), 2)

    cv2.imshow(WINDOW, frame)

    key = cv2.waitKey(16) & 0xFF

    if key == 27:
        break

cv2.destroyAllWindows()