"""Check alignment on every form of a folder: the aligned page must look like the blank one.
Score = correlation of the printed lines (1.0 perfect, < 0.3 means a failed warp)."""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from align import Aligner

D = Path(sys.argv[1])
blank = Image.open(D / "blank.png")
al = Aligner(blank)


def edges(img):
    g = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    e = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 35, 18)
    return cv2.GaussianBlur(e.astype(np.float32), (9, 9), 0)


be = edges(blank)
for f in sorted(D.glob("form_*.jpg")):
    page, info = al.align(Image.open(f))
    pe = edges(page)
    score = float(np.corrcoef(be.ravel(), pe.ravel())[0, 1])
    print(f"{f.name}: score {score:.2f} {info}")
