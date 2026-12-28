"""Checkboxes and empty cells, without any AI: compare the aligned photo with the blank form.

Ink = dark in the photo but not printed on the blank form. A ticked box has a lot of new ink in and
just around it; an empty table cell has almost none (so the model is not even called for it).
"""
import cv2
import numpy as np
from PIL import Image


def _dark(img: Image.Image) -> np.ndarray:
    g = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 35, 18) > 0


class InkMeter:
    def __init__(self, blank: Image.Image):
        printed = _dark(blank).astype(np.uint8)
        # the alignment is good to a few pixels: widen what is printed so it never counts as ink
        self.printed = cv2.dilate(printed, np.ones((9, 9), np.uint8)) > 0

    def ink_map(self, aligned: Image.Image) -> np.ndarray:
        ink = _dark(aligned) & ~self.printed
        return cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0

    @staticmethod
    def ratio(ink: np.ndarray, box, grow: int = 0) -> float:
        x0, y0, x1, y1 = box
        x0, y0, x1, y1 = max(0, x0 - grow), max(0, y0 - grow), x1 + grow, y1 + grow
        region = ink[y0:y1, x0:x1]
        return float(region.mean()) if region.size else 0.0

    def choice(self, ink: np.ndarray, options: dict):
        """Return (chosen option or None, scores). None = nothing ticked, or two boxes ticked."""
        scores = {k: self.ratio(ink, b, grow=10) for k, b in options.items()}
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best, second = ranked[0][1], (ranked[1][1] if len(ranked) > 1 else 0.0)
        if best < 0.03 or best < 2.0 * second:
            return None, scores
        return ranked[0][0], scores

    def empty(self, ink: np.ndarray, box) -> bool:
        return self.ratio(ink, box) < 0.004
