"""Template alignment: put a phone photo exactly on top of the customer's blank form, then cut each
answer box. Classic computer vision (OpenCV SIFT + RANSAC homography), no AI, ~0.3 s per page.
"""
import cv2
import numpy as np
from PIL import Image


class Aligner:
    def __init__(self, blank: Image.Image, max_side: int = 1400):
        self.size = blank.size
        self.scale = min(1.0, max_side / max(blank.size))
        self.sift = cv2.SIFT_create(nfeatures=4000)
        g = self._gray(blank, self.scale)
        kp, des = self.sift.detectAndCompute(g, None)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        # Drop points that look like another point of the same form (a footer code printed 8 times,
        # identical boxes, repeated letters): they match the wrong copy and drag the page onto a line.
        keep = []
        for m in self.matcher.knnMatch(des, des, k=3):
            others = [x for x in m if x.queryIdx != x.trainIdx]
            nearest_self = next(x for x in m if x.queryIdx == x.trainIdx)
            if not others or others[0].distance > 0.8 * max(1.0, others[-1].distance if len(others) > 1 else 1e9):
                keep.append(nearest_self.queryIdx)
        self.kp = [kp[i] for i in keep]
        self.des = des[keep]

    @staticmethod
    def _gray(img: Image.Image, scale: float):
        g = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
        if scale != 1.0:
            g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)  # flatten shadows

    def align(self, photo: Image.Image) -> tuple[Image.Image, dict]:
        """Return the photo warped into the blank form's frame, and quality info."""
        ps = min(1.0, 1400 / max(photo.size))
        kp, des = self.sift.detectAndCompute(self._gray(photo, ps), None)
        pairs = self.matcher.knnMatch(des, self.des, k=2)
        good = [m for m, n in (p for p in pairs if len(p) == 2) if m.distance < 0.75 * n.distance]
        if len(good) < 12:
            raise ValueError(f"page not recognised ({len(good)} matching points)")
        src = np.float32([kp[m.queryIdx].pt for m in good]) / ps
        dst = np.float32([self.kp[m.trainIdx].pt for m in good]) / self.scale
        info = {"matches": len(good)}
        # Repeated prints (a footer code written 8 times, identical boxes) can make plain RANSAC lock
        # onto one line and return a crazy warp: use MAGSAC, then check the page keeps a sane shape.
        Hm, mask = None, None
        for _ in range(4):
            if len(src) < 12:
                break
            Hm, mask = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 4.0, maxIters=5000, confidence=0.999)
            if Hm is not None and self._sane(Hm, photo.size) and self._spread(dst[mask.ravel() > 0]):
                break
            if Hm is None:
                break
            # these agreeing points were a degenerate cluster (one line of text): remove them, try again
            src, dst = src[mask.ravel() == 0], dst[mask.ravel() == 0]
            Hm = None
        if Hm is None or not self._sane(Hm, photo.size):
            Hm = self._from_paper_corners(photo)
            info["method"] = "paper corners"
            if Hm is None:
                raise ValueError("page not recognised: retake the photo with the whole page visible")
        else:
            info["inliers"] = int(mask.sum())
        warped = cv2.warpPerspective(np.array(photo.convert("RGB")), Hm, self.size, flags=cv2.INTER_CUBIC,
                                     borderValue=(255, 255, 255))
        return Image.fromarray(warped), info

    def _spread(self, pts) -> bool:
        """The points that agree must cover a real part of the page, not a single line."""
        if len(pts) < 12:
            return False
        hull = cv2.convexHull(np.float32(pts))
        return cv2.contourArea(hull) > 0.12 * self.size[0] * self.size[1]

    def _sane(self, Hm, photo_size) -> bool:
        """The blank page, seen in the photo, must be a convex quadrilateral of sensible size."""
        try:
            inv = np.linalg.inv(Hm)
        except np.linalg.LinAlgError:
            return False
        w, h = self.size
        quad = cv2.perspectiveTransform(np.float32([[[0, 0]], [[w, 0]], [[w, h]], [[0, h]]]), inv).reshape(4, 2)
        if not cv2.isContourConvex(quad.astype(np.float32)):
            return False
        area = cv2.contourArea(quad.astype(np.float32))
        pw, ph = photo_size
        if not 0.15 * pw * ph < area < 1.6 * pw * ph:
            return False
        sides = [np.linalg.norm(quad[i] - quad[(i + 1) % 4]) for i in range(4)]
        return min(sides) > 0.25 * max(sides)

    def _from_paper_corners(self, photo: Image.Image):
        """Fallback: find the sheet of paper (the biggest bright quadrilateral) and map its corners."""
        g = cv2.cvtColor(np.array(photo.convert("RGB")), cv2.COLOR_RGB2GRAY)
        g = cv2.GaussianBlur(g, (7, 7), 0)
        _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        cnts, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return None
        c = max(cnts, key=cv2.contourArea)
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(approx) != 4 or cv2.contourArea(approx) < 0.2 * g.size:
            return None
        pts = approx.reshape(4, 2).astype(np.float32)
        s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
        ordered = np.float32([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]])
        w, h = self.size
        return cv2.getPerspectiveTransform(ordered, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))


def crop_fields(aligned: Image.Image, template: dict, pad: int = 0) -> dict:
    out = {}
    for key, f in template["fields"].items():
        x0, y0, x1, y1 = f["box"]
        out[key] = aligned.crop((x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    return out


def trim_pad(img: Image.Image, min_h: int = 112, border: int = 24) -> Image.Image:
    """Trim, then give the writing a white margin and enough pixels: very small crops make the model
    see too little (it even answered in Cyrillic letters)."""
    t = trim(img)
    canvas = Image.new("RGB", (t.width + 2 * border, t.height + 2 * border), (255, 255, 255))
    canvas.paste(t.convert("RGB"), (border, border))
    if canvas.height < min_h:
        k = min_h / canvas.height
        canvas = canvas.resize((int(canvas.width * k), min_h), Image.LANCZOS)
    return canvas


def trim(img: Image.Image, margin: int = 12) -> Image.Image:
    """Cut the empty paper around the ink, so the model sees only the writing (fewer image tokens)."""
    g = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    g = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    # drop the printed underline: long thin horizontal runs
    lines = cv2.morphologyEx(g, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (g.shape[1] // 3, 1)))
    ink = cv2.subtract(g, lines)
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ys, xs = np.nonzero(ink)
    if len(xs) < 30:
        return img
    x0, x1 = max(0, xs.min() - margin), min(img.width, xs.max() + margin)
    y0, y1 = max(0, ys.min() - margin), min(img.height, ys.max() + margin)
    return img.crop((x0, y0, x1, y1))
