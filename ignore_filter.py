from pathlib import Path
import cv2
import numpy as np


class ShapeIgnoreFilter:
    def __init__(
        self,
        templates_dir="ignored_templates",
        threshold=0.66,
        scales=(0.35, 0.55, 0.8, 1.0, 1.25),
        lower_hsv=(131, 82, 92),
        upper_hsv=(168, 255, 255),
        min_area=30,
        max_area=35000,
    ):
        self.threshold = threshold
        self.scales = scales
        self.lower_hsv = np.array(lower_hsv, dtype=np.uint8)
        self.upper_hsv = np.array(upper_hsv, dtype=np.uint8)
        self.min_area = min_area
        self.max_area = max_area

        dirs = [Path("ignored_templates")]
        if templates_dir and Path(templates_dir) not in dirs:
            dirs.append(Path(templates_dir))
        self.templates = self._load_templates(dirs)

    def _to_color_mask(self, img):
        if img.ndim == 2:
            mask = img
        else:
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, self.lower_hsv, self.upper_hsv)
        return cv2.GaussianBlur(mask, (3, 3), 0)

    def _rotate_keep_bounds(self, img, angle):
        h, w = img.shape[:2]
        center = (w / 2.0, h / 2.0)
        mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        cos = abs(mat[0, 0])
        sin = abs(mat[0, 1])
        new_w = int((h * sin) + (w * cos))
        new_h = int((h * cos) + (w * sin))
        mat[0, 2] += (new_w / 2.0) - center[0]
        mat[1, 2] += (new_h / 2.0) - center[1]
        return cv2.warpAffine(img, mat, (new_w, new_h), borderValue=0)

    def _load_templates(self, dirs):
        loaded = []
        seen = set()
        for folder in dirs:
            if not folder.exists():
                continue
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp"}:
                    continue
                resolved = path.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                bgr = cv2.imread(str(path))
                if bgr is None:
                    continue

                base_mask = self._to_color_mask(bgr)
                angles = range(0, 360, 30) if "arrow" in path.stem.lower() else (0,)

                for angle in angles:
                    rotated = (
                        self._rotate_keep_bounds(base_mask, angle)
                        if angle != 0
                        else base_mask
                    )
                    for scale in self.scales:
                        tw = max(8, int(rotated.shape[1] * scale))
                        th = max(8, int(rotated.shape[0] * scale))
                        resized = cv2.resize(
                            rotated, (tw, th), interpolation=cv2.INTER_AREA
                        )
                        loaded.append(resized)
        return loaded

    def _matches_ignored_shape(self, img, x, y, w, h, pad=10):
        if not self.templates:
            return False

        fh, fw = img.shape[:2]
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(fw, x + w + pad)
        y2 = min(fh, y + h + pad)

        roi_mask = self._to_color_mask(img[y1:y2, x1:x2])
        rh, rw = roi_mask.shape[:2]

        for tpl in self.templates:
            th, tw = tpl.shape[:2]
            if th > rh or tw > rw:
                continue
            res = cv2.matchTemplate(roi_mask, tpl, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(res)
            if max_val >= self.threshold:
                return True
        return False

    def should_ignore(self, contour, frame_or_mask=None):
        area = cv2.contourArea(contour)
        if area < self.min_area or area > self.max_area:
            return True

        x, y, w, h = cv2.boundingRect(contour)
        if w == 0 or h == 0:
            return True

        if frame_or_mask is not None and self._matches_ignored_shape(
            frame_or_mask, x, y, w, h
        ):
            return True

        return False
