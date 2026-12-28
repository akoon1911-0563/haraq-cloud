import cv2
import numpy as np

WIDTH, HEIGHT = 900, 600

position = 100
direction = 1
previous_gray = None

while True:
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)

    # دائرة حمراء متحركة
    cv2.circle(frame, (position, 250), 18, (0, 0, 255), -1)

    # أشكال حمراء للتجاهل
    cv2.rectangle(frame, (300, 150), (360, 180), (0, 0, 255), -1)
    cv2.circle(frame, (500, 350), 18, (0, 0, 255), -1)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    red = cv2.inRange(
        hsv,
        np.array([0, 120, 100]),
        np.array([10, 255, 255])
    )

    if previous_gray is not None:
        difference = cv2.absdiff(gray, previous_gray)
        _, motion = cv2.threshold(
            difference, 20, 255, cv2.THRESH_BINARY
        )

        moving_red = cv2.bitwise_and(red, motion)

        contours, _ = cv2.findContours(
            moving_red,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        for contour in contours:
            area = cv2.contourArea(contour)

            if area < 20:
                continue

            perimeter = cv2.arcLength(contour, True)

            if perimeter == 0:
                continue

            circularity = 4 * np.pi * area / (perimeter ** 2)

            if circularity > 0.70:
                x, y, w, h = cv2.boundingRect(contour)

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    "MOVING CIRCLE",
                    (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    2
                )

    previous_gray = gray.copy()

    cv2.imshow("NEXUS AI - Circle Detection", frame)

    position += 4 * direction

    if position >= 850 or position <= 50:
        direction *= -1

    if cv2.waitKey(30) & 0xFF == 27:
        break

cv2.destroyAllWindows()