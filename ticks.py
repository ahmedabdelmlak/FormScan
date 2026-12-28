"""Tick boxes on forms (□ ☑ ☒ ○ ●): found and checked by the program itself, not guessed by the AI.

first document: tick_fields(reader, page) -> one information per question: {"name": question, "value": "Option A, Option C",
                "choices": [{"label", "box"}], "zone": "ticks"}; the AI only reads the printed words (question, options).
next documents: read_ticks(page, field) -> the ticked options at the same places (the page is aligned on the first one),
                no AI at all.
Measured on demo/boxes (squares and circles, ✓ X dot or pen stroke, scanned copy).
"""
import re

import cv2
import numpy as np
from PIL import Image

INK_LEVEL = 140      # a pixel darker than this is ink
TICKED = 0.06        # share of ink inside the box (border excluded) from which it is ticked (empty: ~0 %, scan: ~1 %)
AREA_PROMPT = ("Recopie exactement le texte imprimé de cette image. Ignore les coches, les croix et les traits de stylo. "
               "N'ajoute rien.")


def find(page: Image.Image) -> list:
    """Small empty-or-marked square or round boxes: [(x0, y0, x1, y1, "square" | "round")], top to bottom."""
    W, H = page.size
    g = cv2.cvtColor(np.array(page.convert("RGB")), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    lo, hi = 0.013 * W, 0.04 * W
    cnts, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if not (lo <= w <= hi and lo <= h <= hi and 0.8 <= w / h <= 1.25):
            continue
        area, per = cv2.contourArea(c), cv2.arcLength(c, True)
        if per == 0 or area < 0.5 * w * h:
            continue
        circ = 4 * np.pi * area / (per * per)
        poly = cv2.approxPolyDP(c, 0.06 * per, True)
        shape = "square" if (len(poly) == 4 and area > 0.8 * w * h) else ("round" if circ > 0.78 else None)
        if not shape:
            continue
        ring = border_ink(bw, (x, y, x + w, y + h))
        if ring < 0.55:  # a box has a drawn border all around (a letter "O" or a blob does not)
            continue
        out.append((x, y, x + w, y + h, shape))
    # second way, for squares: only the straight lines of the page (a ✓, an X or a pen stroke that crosses the border
    # breaks the outline of the box but not its four sides)
    k = max(8, int(lo * 0.6))
    lines = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1))) |         cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k)))
    cnts2, _ = cv2.findContours(lines, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for c in cnts2:
        x, y, w, h = cv2.boundingRect(c)
        if lo <= w <= hi and lo <= h <= hi and 0.8 <= w / h <= 1.25 and cv2.contourArea(c) > 0.7 * w * h                 and border_ink(lines, (x, y, x + w, y + h)) >= 0.75:
            out.append((x, y, x + w, y + h, "square"))
    keep = []  # the outer and inner edges of one border: keep the outer one
    for b in sorted(out, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
        if not any(b[0] >= k[0] - 3 and b[1] >= k[1] - 3 and b[2] <= k[2] + 3 and b[3] <= k[3] + 3 for k in keep):
            keep.append(b)
    sizes = [b[2] - b[0] for b in keep]
    if len(keep) >= 2:  # boxes of one form have about the same size: drop the odd ones (letters, table corners)
        med = float(np.median(sizes))
        keep = [b for b in keep if 0.7 * med <= b[2] - b[0] <= 1.4 * med]
    # a letter "O" or "D" inside a word has ink right next to it (a ticked box may have a stroke going out: not checked)
    # a letter of a word ("O", "D", "B" in a title) has ink right next to it: an empty box needs blank space on both sides,
    # a marked box (its pen stroke may go out) only must not sit between dense letters
    keep = [b for b in keep if (alone(bw, b) if fill_bw(bw, b) < TICKED else not in_word(bw, b, 0.25))]
    keep = [b for b in keep if not twin_letter(bw, b)]  # bold title letters with ink inside looked « ticked »
    keep = drop_combs(keep)  # "one letter per box" fields are not tick boxes
    keep += from_grid(bw, keep)  # a box whose border a pen stroke crossed (its outline is broken)
    return sorted(keep, key=lambda b: (b[1], b[0]))


def fill_bw(bw, b) -> float:
    x0, y0, x1, y1 = b[:4]
    m = int(round((x1 - x0) * 0.24))
    sub = bw[y0 + m:y1 - m, x0 + m:x1 - m]
    return float((sub > 0).mean()) if sub.size else 0.0


def drop_combs(boxes) -> list:
    """Boxes stuck together in a row (gap under half a box, 4 or more): a field written one letter per box."""
    if not boxes:
        return boxes
    size = float(np.median([b[2] - b[0] for b in boxes]))
    rows = {}
    for b in boxes:
        rows.setdefault(round((b[1] + b[3]) / 2 / (0.6 * size)), []).append(b)
    comb = set()
    for rb in rows.values():
        rb = sorted(rb, key=lambda b: b[0])
        run = [rb[0]]
        for b in rb[1:]:
            if b[0] - run[-1][2] < 0.5 * size:
                run.append(b)
            else:
                if len(run) >= 4:
                    comb.update(run)
                run = [b]
        if len(run) >= 4:
            comb.update(run)
    return [b for b in boxes if b not in comb]


def in_word(bw, b, dense=0.12) -> bool:
    """A letter of a word: its neighbour letters fill the strips just left AND right of it (a pen stroke going out of a
    ticked box is a thin line: little ink there)."""
    x0, y0, x1, y1 = b[:4]
    gap = max(3, int((x1 - x0) * 0.3))
    left = bw[y0:y1, max(0, x0 - gap - 1):max(0, x0 - 1)]
    right = bw[y0:y1, x1 + 1:x1 + gap + 1]
    dens = lambda a: float((a > 0).mean()) if a.size else 0.0  # noqa: E731
    return dens(left) > dense and dens(right) > dense


def twin_letter(bw, b) -> bool:
    """A letter of a word in a big bold title (« D », « O », « B » of DISTRIBUTION): right next to it, another shape of
    the SAME height on the same top line (the next letter, same font). A real box is followed by its label after a
    gap, in smaller letters; a pen stroke leaving a ticked box is part of the box or thin, not a twin. (2026-11-20)"""
    x0, y0, x1, y1 = b[:4]
    w, h = x1 - x0, y1 - y0
    for a, z in ((x1 + 1, x1 + int(1.0 * w)), (max(0, x0 - int(1.0 * w)), x0 - 1)):  # right, then left neighbour
        if z <= a:
            continue
        strip = bw[max(0, y0 - h // 4):y1 + h // 4, a:z]
        if not strip.size:
            continue
        n, _, st, _ = cv2.connectedComponentsWithStats((strip > 0).astype(np.uint8), 8)
        top = y0 - max(0, y0 - h // 4)
        for i in range(1, n):
            cx, cy, cw, ch, area = st[i]
            if 0.85 * h <= ch <= 1.15 * h and abs(cy - top) <= 0.15 * h and cw >= 0.12 * w and area >= 0.08 * w * h:
                return True
    return False


def alone(bw, b) -> bool:
    """Blank space just left and right of the box (a box is followed by its label after a gap, a letter is not)."""
    x0, y0, x1, y1 = b[:4]
    gap = max(3, int((x1 - x0) * 0.22))
    h0, h1 = y0 + (y1 - y0) // 5, y1 - (y1 - y0) // 5
    left = bw[h0:h1, max(0, x0 - gap - 2):max(0, x0 - 2)]
    right = bw[h0:h1, x1 + 2:x1 + gap + 2]
    return (left.size == 0 or (left > 0).mean() < 0.02) and (right.size == 0 or (right > 0).mean() < 0.02)


def from_grid(bw, boxes) -> list:
    """Options laid out in columns (two per line): a row that has a box in one column but not in another column used by
    the other rows gets a box there when a border is drawn at that place (the pen stroke broke its outline)."""
    if len(boxes) < 4:
        return []
    size = int(np.median([b[2] - b[0] for b in boxes]))
    cols = []
    for b in sorted(boxes, key=lambda b: b[0]):
        if cols and abs(b[0] - cols[-1][-1]) <= 0.3 * size:
            cols[-1].append(b[0])
        else:
            cols.append([b[0]])
    cols = [int(np.median(c)) for c in cols if len(c) >= 3]  # a column = at least 3 boxes at that x
    if len(cols) < 2:
        return []
    rows = {}
    for b in boxes:
        rows.setdefault(round((b[1] + b[3]) / 2 / (0.6 * size)), []).append(b)
    found = []
    for rb in rows.values():
        if not all(any(abs(b[0] - c) <= 0.3 * size for c in cols) for b in rb):
            continue  # a row written as a sentence ("Question : □ A □ B"): no columns to rely on
        y0, y1 = min(b[1] for b in rb), max(b[3] for b in rb)
        for c in cols:
            if any(abs(b[0] - c) <= 0.3 * size for b in rb):
                continue
            cand = (c, y0, c + size, y1)
            if border_ink(bw, cand) >= 0.45:
                found.append((*cand, rb[0][4]))
    return found


def border_ink(bw, box) -> float:
    x0, y0, x1, y1 = box
    t = max(2, (x1 - x0) // 8)
    sub = bw[y0:y1, x0:x1] > 0
    if sub.size == 0:
        return 0.0
    rows = np.r_[sub[:t].any(axis=0), sub[-t:].any(axis=0)]
    cols = np.r_[sub[:, :t].any(axis=1), sub[:, -t:].any(axis=1)]
    return float(np.r_[rows, cols].mean())


def fill(page: Image.Image, box) -> float:
    """Share of ink inside the box, its border left out."""
    x0, y0, x1, y1 = box[:4]
    m = int(round((x1 - x0) * 0.24))
    g = np.array(page.convert("L").crop((x0 + m, y0 + m, x1 - m, y1 - m)))
    return float((g < INK_LEVEL).mean()) if g.size else 0.0


def groups(boxes) -> list:
    """Boxes of one question: rows close together (options under the question, or one line "Question : □ A □ B")."""
    if not boxes:
        return []
    size = float(np.median([b[3] - b[1] for b in boxes]))
    rows = []
    for b in boxes:
        cy = (b[1] + b[3]) / 2
        if rows and abs(cy - rows[-1]["cy"]) < 0.6 * size:
            rows[-1]["boxes"].append(b)
        else:
            rows.append({"cy": cy, "boxes": [b]})
    out = []
    for r in rows:
        r["boxes"].sort(key=lambda b: b[0])
        if out and r["cy"] - out[-1][-1]["cy"] <= 2.6 * size:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def ink_band(bw, y0, y1, x0, x1):
    sub = bw[max(0, y0):max(0, y1), max(0, x0):max(0, x1)]
    return sub.size and (sub > 0).sum() > 0.004 * sub.size


def line_above(bw, top, reach, x0, x1):
    """(top, bottom) of the text line just above y=top (searching up to `reach` pixels), or None."""
    rows = (bw[:, x0:x1] > 0).sum(axis=1) > 2
    y = top - 4
    while y > max(0, top - reach) and not rows[y]:
        y -= 1
    if y <= max(0, top - reach):
        return None
    bottom = y
    while y > 0 and (rows[y] or rows[max(0, y - 1)] or rows[max(0, y - 2)]):
        y -= 1
    return (y, bottom)


def read_text(reader, page, box) -> str:
    """The words in box (pixels), cropped to the ink first (a small picture is read fast and well)."""
    W, H = page.size
    x0, y0, x1, y1 = (max(0, int(box[0])), max(0, int(box[1])), min(W, int(box[2])), min(H, int(box[3])))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return ""
    crop = page.crop((x0, y0, x1, y1)).convert("RGB")
    hsv = np.array(crop.convert("HSV"))
    if (hsv[..., 1] > 90).mean() > 0.002:  # pen ink (blue…) over the printed word: keep only the black print
        arr = np.array(crop)
        arr[(hsv[..., 1] > 90) & (hsv[..., 2] < 230)] = 255
        crop = Image.fromarray(arr)
    g = np.array(crop.convert("L")) < INK_LEVEL
    ys, xs = np.where(g)
    if xs.size < 10:
        return ""
    crop = crop.crop((max(0, xs.min() - 8), max(0, ys.min() - 6), min(crop.width, xs.max() + 8), min(crop.height, ys.max() + 6)))
    # a short label is a tiny picture (~60 x 30 px): a 1-pixel shift lost its last letter ("CD" for "CDI", 2026-11-19).
    # Enlarged to 72 px high on a white margin, it is read the same every time.
    if crop.height < 72:
        k = min(3.0, 72 / max(1, crop.height))
        crop = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
    pad = Image.new("RGB", (crop.width + 32, crop.height + 32), "white")
    pad.paste(crop, (16, 16))
    txt = reader._ask(pad, AREA_PROMPT, max_new_tokens=40, max_side=900, keep_lines=True)
    txt = re.sub(r"(?<=[A-Za-zÀ-ÿ])\|", "I", txt)  # "CD|": the model wrote the capital I as a bar (2026-11-19)
    line = " ".join(x.strip(" *#|") for x in txt.splitlines() if x.strip(" *#|"))
    return re.sub(r"^[□■☐☑☒○●◯✓✔xX]\s+", "", line).strip(" :.;")


def right_to_left(bw, boxes, size) -> bool:
    """Arabic: each label is written on the LEFT of its box ("السباحة ☒"). Ink right next to each box, left side vs
    right side (2026-11-19: the labels were looked for on the right only, Arabic options came back empty)."""
    def near(x0, x1, b):
        sub = bw[max(0, b[1]):max(0, b[3]), max(0, x0):max(0, x1)]
        return float((sub > 0).mean()) if sub.size else 0.0
    left = sum(near(b[0] - 4 - size, b[0] - 4, b) for b in boxes)
    right = sum(near(b[2] + 4, b[2] + 4 + size, b) for b in boxes)
    return left > 1.5 * right + 0.01


def tick_fields(reader, page: Image.Image, most=12) -> list:
    """One information per question of tick boxes (first document)."""
    W, H = page.size
    boxes = find(page)
    if len(boxes) < 2:
        return []
    g = cv2.cvtColor(np.array(page.convert("RGB")), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    out = []
    for grp in groups(boxes)[:most]:
        first = grp[0]["boxes"][0]
        size = first[3] - first[1]
        if sum(len(r["boxes"]) for r in grp) == 1:  # a lone box: only at the start of a line ("☐ J'accepte…")
            lb = bw[first[1]:first[3], max(0, first[0] - int(1.5 * size)):max(0, first[0] - 2)]
            if lb.size and (lb > 0).mean() > 0.01:
                continue
        choices = []
        rtl = right_to_left(bw, [b for r in grp for b in r["boxes"]], size)
        for r in grp:
            for i, b in enumerate(r["boxes"]):
                if rtl:  # the label between the box on its left and this box
                    left = r["boxes"][i - 1][2] + 6 if i > 0 else max(10, b[0] - int(0.38 * W))
                    zone = (left, b[1] - size * 0.35, b[0] - 4, b[3] + size * 0.35)
                else:
                    right = r["boxes"][i + 1][0] - 6 if i + 1 < len(r["boxes"]) else min(W - 10, b[2] + int(0.38 * W))
                    zone = (b[2] + 4, b[1] - size * 0.35, right, b[3] + size * 0.35)
                label = read_text(reader, page, zone)
                choices.append({"label": label, "box": [b[0] / W, b[1] / H, b[2] / W, b[3] / H], "ticked": fill(page, b) >= TICKED})
        # the question: on the same line before the first box (after the last one in Arabic), else the line above
        q = ""
        last = grp[0]["boxes"][-1]
        if rtl and ink_band(bw, last[1], last[3], last[2] + 10, int(0.96 * W)):
            q = read_text(reader, page, (last[2] + 6, last[1] - size * 0.4, int(0.96 * W), last[3] + size * 0.4))
        elif not rtl and ink_band(bw, first[1], first[3], int(0.04 * W), first[0] - 10):
            q = read_text(reader, page, (int(0.04 * W), first[1] - size * 0.4, first[0] - 6, first[3] + size * 0.4))
        if not q:
            # start above the boxes: a pen stroke of a ticked box rises over its top (it was read as the question)
            band = line_above(bw, int(grp[0]["boxes"][0][1] - 0.5 * size), int(0.05 * H), int(0.04 * W), int(0.96 * W))
            if band:  # the whole text line (a cut line lost its "g" and "p": "Langues parlées" read "L'usage pratique")
                q = read_text(reader, page, (int(0.04 * W), band[0] - 6, int(0.96 * W), band[1] + 6))
        choices = [c for c in choices if c["label"]]
        if len(choices) < 2 and not q:
            continue
        if len(choices) > 12 or (choices and np.median([len(c["label"]) for c in choices]) < 3):
            continue  # boxes for one letter or digit each (a name, a number), not a choice
        name = q or "Cases cochées"
        out.append({"name": name, "value": ", ".join(c["label"] for c in choices if c["ticked"]),
                    "choices": [{"label": c["label"], "box": c["box"]} for c in choices], "zone": "ticks"})
    return out


def read_ticks(page: Image.Image, field) -> str:
    """Next documents: the ticked options of this question, looked at the same places (no AI)."""
    W, H = page.size
    got = []
    for c in field.get("choices", []):
        b = c["box"]
        if fill(page, (int(b[0] * W), int(b[1] * H), int(b[2] * W), int(b[3] * H))) >= TICKED:
            got.append(c["label"])
    return ", ".join(got)
