"""Align every hard form and save a contact sheet of the cut fields, to check by eye."""
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from align import Aligner, crop_fields, trim

D = Path(sys.argv[1])
tpl = json.loads((D / "template.json").read_text(encoding="utf-8"))
al = Aligner(Image.open(D / "blank.png"))
rows = []
for f in sorted(D.glob("form_*.jpg")):
    t = time.perf_counter()
    page, info = al.align(Image.open(f))
    print(f.name, info, f"{time.perf_counter() - t:.2f}s")
    rows.append([trim(c) for c in crop_fields(page, tpl).values()])
    page.save(D / f"aligned_{f.stem}.jpg", quality=85)
sheet = Image.new("RGB", (1400, 70 * sum(len(r) for r in rows[:2])), "white")
y = 0
for r in rows[:2]:
    for c in r:
        c.thumbnail((1380, 66))
        sheet.paste(c, (10, y))
        y += 70
sheet.save(D / "crops_sheet.jpg")
