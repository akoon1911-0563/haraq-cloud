from pathlib import Path
import cv2
import numpy as np


class ShapeIgnoreFilter:
    def __init__(
        self,
        shapes_dir="ignore_shapes",
        shape_threshold=0.30,
        inner_threshold=0.55,
        norm_size=48,
        sat_threshold=95,
        ignore_top_ratio=0.0,
    ):
        self.shape_threshold = shape_threshold
        self.inner_threshold = inner_threshold
        self.norm_size = norm_size
        self.sat_threshold = sat_threshold
        self.ignore_top_ratio = ignore_top_ratio
        self.references = []
        self._load_shapes(shapes_dir)

    def _to_binary(self, img):
        if img.ndim == 3 and not np.array_equal(img[:, :, 0], img[:, :, 1]):
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            # يعزل اللون الوردي/البنفسجي الفاقع ويترك الخلفية الرمادية أو البنية أسود
            pink_mask = cv2.inRange(
                hsv,
                np.array([135, self.sat_threshold, 70]),
                np.array([175, 255, 255]),
            )
            if cv2.countNonZero(pink_mask) > 15:
                return pink_mask

            _, sat_bin = cv2.threshold(
                hsv[:, :, 1], self.sat_threshold, 255, cv2.THRESH_BINARY
            )
            return sat_bin

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        _, binary = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY)
        return binary

    def _normalize_patch(self, binary_img, contour):
        x, y, w, h = cv2.boundingRect(contour)
        if w == 0 or h == 0:
            return None

        crop = binary_img[y:y + h, x:x + w]
        side = max(w, h)
        canvas = np.zeros((side, side), dtype=np.uint8)
        y_off = (side - h) // 2
        x_off = (side - w) // 2
        canvas[y_off:y_off + h, x_off:x_off + w] = crop

        return cv2.resize(
            canvas,
            (self.norm_size, self.norm_size),
            interpolation=cv2.INTER_AREA,
        )

    def _add_reference_from_binary(self, binary):
        contours, _ = cv2.findContours(
            binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        valid = [c for c in contours if cv2.contourArea(c) > 8]
        if not valid:
            return

        # يدمج الجمجمة مع المثلث الوردي حتى لو انقطع العمود الشفاف بينهم
        combined = np.vstack(valid)
        hull = cv2.convexHull(combined)
        patch = self._normalize_patch(binary, combined)
        if patch is not None:
            self.references.append((hull, patch))

    def _load_shapes(self, shapes_dir):
        folder = Path(shapes_dir)
        folder.mkdir(exist_ok=True)

        for img_path in folder.iterdir():
            if img_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp"}:
                continue

            img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
            if img is None:
                continue

            sharp_bin = self._to_binary(img)
            self._add_reference_from_binary(sharp_bin)

            # نسخة مموّهة لمحاكاة الأيقونة وهي بعيدة أو صغيرة
            blurred = cv2.GaussianBlur(img, (7, 7), 0)
            blur_bin = self._to_binary(blurred)
            self._add_reference_from_binary(blur_bin)

    def _is_diamond_marker(self, contour):
        x, y, w, h = cv2.boundingRect(contour)
        if w < 8 or h < 8:
            return False

        ratio = w / float(h)
        if not (0.75 <= ratio <= 1.30):
            return False

        hull = cv2.convexHull(contour)
        peri = cv2.arcLength(hull, True)
        if peri == 0:
            return False

        approx = cv2.approxPolyDP(hull, 0.05 * peri, True)
        if len(approx) != 4:
            return False

        # يتأكد أن الزوايا الأربع قريبة من منتصف الأضلاع الأربعة (شكل معيّن لا مربع)
        pts = approx.reshape(4, 2).astype(np.float32)
        cx, cy = x + w * 0.5, y + h * 0.5
        near_axes = 0
        for px, py in pts:
            dx = abs(px - cx) / (w * 0.5)
            dy = abs(py - cy) / (h * 0.5)
            if (dx > 0.72 and dy < 0.35) or (dy > 0.72 and dx < 0.35):
                near_axes += 1

        return near_axes >= 3

    def should_ignore(self, contour, binary_mask=None):
        if binary_mask is not None and self.ignore_top_ratio > 0:
            img_h = binary_mask.shape[0]
            _, y, _, h = cv2.boundingRect(contour)
            if (y + h * 0.5) <= img_h * self.ignore_top_ratio:
                return True

        # 1. يتجاهل أي أيقونة معيّن وردية (A / B / C ...) مهما اختلف الحرف أو المسافة
        if self._is_diamond_marker(contour):
            return True

        # 2. يقارن مع الصور المحفوظة داخل ignore_shapes/ (مثل الجمجمة + المثلث)
        hull = cv2.convexHull(contour)
        patch = None
        if binary_mask is not None:
            patch = self._normalize_patch(binary_mask, contour)

        for ref_hull, ref_patch in self.references:
            shape_score = cv2.matchShapes(
                hull, ref_hull, cv2.CONTOURS_MATCH_I1, 0.0
            )
            if shape_score > self.shape_threshold:
                continue

            if patch is None:
                return True

            res = cv2.matchTemplate(patch, ref_patch, cv2.TM_CCOEFF_NORMED)
            if float(res[0, 0]) >= self.inner_threshold:
                return True

        return False