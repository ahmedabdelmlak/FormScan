"""Read printed invoices (factures) of a known layout, on the CPU, and check them with arithmetic.

A layout ("modèle") is a folder with model.json + exemple.png (one real invoice of that layout).
Steps for each page:
  1. align   - the photo/scan is put on top of the example (SIFT + homography; paper corners as fallback)
  2. boxes   - the ruled boxes are found with OpenCV, so a table with more or fewer rows still works:
               table = first very wide box, totals = next tall box below it, header = band above the table
  3. read    - Qwen3.5-2B reads 3 crops: header (JSON), lines table and totals table (markdown tables)
  4. check   - quantity x unit price = line total, sum of lines = total HT, FODEC 1%, TVA, TTC, date...
               every value that breaks a rule is flagged: the app shows it in yellow, with the reason.
Reference invoices (clean scans, Ryzen 5 5500, 6 threads): every value right; ~60 s for a 7-line invoice.
"""
import json
import os
import re
import unicodedata
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

TOTALS_PROMPT = ("Recopie les totaux écrits dans cette image, un par ligne, sous la forme « libellé : montant », "
                 "avec le libellé exactement comme il est écrit. Recopie les montants exactement. "
                 "S'il n'y a aucun total ni montant dans l'image, réponds seulement : AUCUN. "
                 "N'invente jamais un libellé ou un montant qui n'est pas écrit.")
NO_TOTALS_INK = 0.3  # % of dark pixels: under it the zone is empty and the model would invent totals


def ask_totals(reader, crop: Image.Image, **kw) -> str:
    """The totals of a zone, or "" when it holds none: an empty zone is not asked (the model copied the
    example of the question there), and an answer without any amount or saying AUCUN is dropped."""
    import numpy as np
    g = np.array(crop.convert("L"))
    if not g.size or float((g < 140).mean()) * 100 < NO_TOTALS_INK:
        return ""
    kw.setdefault("max_new_tokens", 250); kw.setdefault("max_side", 1200)
    text = reader._ask(crop, TOTALS_PROMPT, keep_lines=True, **kw)
    if re.search(r"(?<![A-Za-z])AUCUN(?![A-Za-z])", text, re.I) or not re.search(r"[0-9]", text):
        return ""
    return text


TABLE_PROMPT = ("Recopie ce tableau, une ligne par article, les colonnes séparées par | . "
                "Recopie les nombres exactement. N'ajoute rien d'autre.")
TABLE_RETRY_PROMPT = ("Recopie ce tableau ligne par ligne, les colonnes séparées par | . Recopie seulement les lignes "
                      "qui contiennent des valeurs, et n'écris jamais plusieurs cases vides à la suite. Ignore les petits "
                      "numéros de renvoi entre parenthèses, comme (11) ou (12). Recopie les nombres exactement. "
                      "N'ajoute rien d'autre.")
HEADER_PROMPT = ("Voici le haut d'une facture. Recopie exactement les informations demandées (nombres, dates, codes, "
                 "noms). Réponds uniquement avec un objet JSON qui a ces clés :\n{keys}\n"
                 "Une valeur écrite à la main peut dépasser de sa case ou continuer sur la ligne suivante : "
                 "recopie-la en entier. Si une information n'est pas sur l'image, mets \"\".")
FORM_PROMPT = HEADER_PROMPT.replace("Voici le haut d'une facture.", "Voici un document rempli (formulaire, fiche, attestation).")
ONE_FIELD_ANY = ("Sur cette image, trouve {label}. Recopie seulement cette valeur, exactement comme elle est écrite, "
                 "sans phrase. Si elle n'y est pas, réponds : aucune.")
ONE_FIELD_PROMPT = ("Sur cette image, trouve {label} (elle ressemble à « {shape} » : 9 = un chiffre, A = une lettre). "
                    "Recopie seulement cette valeur, exactement comme elle est écrite, sans phrase. Si elle n'y est pas, "
                    "réponds : aucune.")


def field_line(f) -> str:
    """One key of HEADER_PROMPT; a code learnt on the first document says its look (owner 2026-11-19)."""
    return (f'- "{f["key"]}": {f["label"]}'
            + (f" (elle ressemble à « {f['shape']} », 9 = un chiffre, A = une lettre)" if f.get("shape") else ""))


# ------------------------------------------------------------------ layouts
def load_models(folder) -> list[dict]:
    """Every layout in <folder>/*/model.json, in name order."""
    out = []
    for f in sorted(Path(folder).glob("*/model.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        m["_dir"] = f.parent
        out.append(m)
    return out


_ALIGN = {}


def aligner(model):
    from align import Aligner

    key = str(model["_dir"])
    if key not in _ALIGN:
        _ALIGN[key] = Aligner(Image.open(model["_dir"] / model["example"]).convert("RGB"))
    return _ALIGN[key]


def open_pages(path, dpi=200) -> list[Image.Image]:
    """An image file -> [image]; a PDF -> one image per page."""
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        from pdf_pages import pdf_pages

        return pdf_pages(p, dpi)
    from PIL import ImageOps

    return [enlarge(ImageOps.exif_transpose(Image.open(p)).convert("RGB"))]


SMALL_SIDE, TARGET_SIDE = 1600, 2000


def enlarge(img: Image.Image) -> Image.Image:
    """A small image (longest side under 1600 px: a screenshot, a picture sent by phone) is enlarged to about 2000 px.
    It adds no detail, but the model sees each letter with more pixels: STEG bill of 424 px, 2026-11-18 -> the
    header went from wrong names and dates to every value right."""
    side = max(img.size)
    if side >= SMALL_SIDE:
        return img
    k = min(4.0, TARGET_SIDE / side)
    return img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)


def open_page(path, page=0, dpi=200) -> Image.Image:
    """One page: page k of a PDF (only that page is rendered), or the image itself."""
    if Path(path).suffix.lower() == ".pdf":
        from pdf_pages import pdf_pages

        got = pdf_pages(Path(path), dpi, only={page})
        if not got:
            raise ValueError(f"page {page + 1} introuvable dans {Path(path).name}")
        return got[0]
    return open_pages(path)[0]


# ------------------------------------------------------------------ layout analysis
def find_boxes(page: Image.Image) -> list[tuple[int, int, int, int]]:
    """Ruled boxes of the page (x0, y0, x1, y1), top to bottom. Only lines count, not text."""
    g = cv2.cvtColor(np.array(page), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    W, H = page.size
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, W // 28), 1)))
    vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(30, H // 70))))
    grid = cv2.dilate(hl | vl, np.ones((5, 5), np.uint8), iterations=2)
    cnts, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if w > 0.12 * W and h > 0.012 * H:
            boxes.append((x, y, x + w, y + h))
    return sorted(boxes, key=lambda b: (b[1], b[0]))


def empty_above(page: Image.Image, y: int, most=0.004) -> bool:
    """Nothing printed above y (a continuation page, or a copy cut at the top): % of dark pixels under `most`."""
    if y <= 10:
        return True
    g = np.array(page.crop((0, 0, page.size[0], max(1, y - 6))).convert("L"))
    return float((g < 140).mean()) < most


def table_box(page: Image.Image, boxes, W, H):
    """The articles table: a wide ruled box under the header (12 % of the page down). A table at the very top is
    accepted when nothing is printed above it and it has columns: an invoice without header (2026-11-19)."""
    for b in boxes:
        if b[2] - b[0] > 0.6 * W and b[3] - b[1] > 0.06 * H:
            if b[1] > 0.12 * H or (empty_above(page, b[1]) and grid_lines(page, b)[0] >= 2):
                return b
    return None


def rule_cuts(page: Image.Image):
    """A table drawn without boxes: the long horizontal lines (under the column titles, at the end of the table).
    [top of the table, bottom of the table, bottom of the totals] as page fractions, or None."""
    g = cv2.cvtColor(np.array(page), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    W, H = page.size
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (int(W * 0.55), 1)))
    ys = np.flatnonzero(hl.any(axis=1))
    # a line in the top 12 % is the header's; it starts the table only when almost nothing is printed above it
    # (a page without header: only "Suite des articles", 2026-11-19)
    # (only when no line lower down: Azure's thin line under its logo is not a table, 2026-11-19)
    low = [y for y in ys if y > 0.12 * H]
    ys = low or [y for y in ys if empty_above(page, max(0, y - int(0.035 * H)), most=0.006)]
    rules = []
    for y in ys:
        if not rules or y - rules[-1] > 8:
            rules.append(y)
    if not rules or rules[0] > 0.7 * H:  # a line in the bottom of the page is the footer rule, not a table
        return None  # (scanned Azure: the pale table lines vanished, the footer line was taken for the table, 2026-11-19)
    # ink per row without the scanner dust / JPEG noise (a scan never has an "empty" row otherwise: 2026-11-19)
    clean = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)))
    ink_rows = (clean[:, int(0.05 * W):int(0.95 * W)] > 0).sum(axis=1) > max(3, int(0.015 * W))  # 1.5 %: a text row has far more
    top = max(0, rules[0] - int(0.035 * H))  # the column titles are just above the first line
    while top < rules[0] - 4 and ink_rows[top]:  # never cut a text row in half (Azure: the dates row): go down to a blank
        top += 1
    if len(rules) >= 2 and rules[-1] - rules[0] > 0.05 * H:
        bottom = rules[-1] + 6
    else:  # one line: the table ends at the first big empty band under it
        ink = ink_rows
        gap, y = 0, rules[0] + 10
        bottom = None
        while y < H:
            gap = gap + 1 if not ink[y] else 0
            if gap > 0.03 * H:
                bottom = y - gap + 6
                break
            y += 1
        if bottom is None:
            return None
    return [round(float(top) / H, 4), round(float(bottom) / H, 4), round(min(1.0, float(bottom) / H + 0.25), 4)]


def grid_lines(page: Image.Image, box) -> tuple:
    """(inner vertical lines, inner horizontal lines) of a ruled box: a table has columns AND a line under its titles."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 40 or h < 30:
        return 0, 0
    g = cv2.cvtColor(np.array(page.crop((x0, y0, x1, y1))), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, int(h * 0.6)))))
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, int(w * 0.6)), 1)))

    def count(profile, size):
        hits = np.where(profile > 0)[0]
        hits = hits[(hits > size * 0.03) & (hits < size * 0.97)]  # not the border
        return 0 if hits.size == 0 else 1 + int(np.sum(np.diff(hits) > 6))

    return count(vl.max(axis=0), w), count(hl.max(axis=1), h)


def is_grid(page: Image.Image, box) -> bool:
    """A ruled table: at least 2 column lines inside, and a line (titles / rows) across."""
    v, hz = grid_lines(page, box)
    return v >= 2 and hz >= 1


def another_table(page: Image.Image, b, table) -> bool:
    """A box under the articles table that is a second table, not the totals: as wide as the table, tall (rows), with
    columns and several lines across (Guérison's totals strip has columns too, but it is low: 2 rows)."""
    W, H = page.size
    # as wide as the articles table (a totals box is narrower: Guérison's strip 66 % for an 82 % table); no height rule:
    # a 3-row table is only 8.5 % of the page high
    if abs(b[0] - table[0]) > 0.03 * W or abs(b[2] - table[2]) > 0.03 * W or (b[3] - b[1]) < 0.035 * H:
        return False
    v, hz = grid_lines(page, b)
    return v >= 2 and hz >= 2  # 2 lines: titles + one row (energy bill "Consommation gaz", 2026-11-19; was 3)


_GRID_PAGE = {}


def grid_lines_cached(box):
    page = _GRID_PAGE.get("page")
    return grid_lines(page, box) if page is not None else (2, 2)


def totals_zone(page: Image.Image, y2: int, y3: int):
    """The totals zone (pixels). When other tables sit between the articles and the totals box (a big invoice), only
    the totals box itself is read: the whole zone made the model invent totals."""
    W, H = page.size
    box = next((b for b in find_boxes(page) if abs(b[3] + 12 - y3) < 0.012 * H and b[1] >= y2 - 4), None)
    if y3 - y2 < 0.15 * H:
        if box and box[0] > 0.35 * W:  # the totals box on the right: a tax / payment table on its left is not read
            return (max(0, box[0] - 12), max(y2, box[1] - 12), W, y3)  # with it (it gave "Taxe : 2 076,76", 2026-11-19)
        return (0, y2, W, y3)
    return (0, max(y2, box[1] - 12), W, y3) if box else (0, y2, W, y3)


def grow_table(table, boxes, W, H, page=None):
    """A ruled box that holds only the column titles, with the rows in the next box of the same width just under it
    (STEG bills): the table is both boxes. Each following box of the same width and close enough is added."""
    if table is None:
        return None
    _GRID_PAGE["page"] = page
    t = list(table)
    above = next((b for b in boxes if b[3] <= t[1] + 4 and t[1] - b[3] < 0.06 * H and abs(b[0] - t[0]) < 0.015 * W
                  and abs(b[2] - t[2]) < 0.015 * W and b[3] - b[1] < 0.08 * H), None)
    if above is not None and grid_lines_cached(above)[0] >= 2:  # column titles in their own box (not "Date : …")
        t[1] = above[1]
    while t[3] - t[1] < 0.12 * H:
        nxt = next((b for b in boxes if b[1] > t[3] - 4 and b[1] - t[3] < 0.06 * H and abs(b[0] - t[0]) < 0.015 * W
                    and abs(b[2] - t[2]) < 0.015 * W and b[3] - b[1] > 0.035 * H), None)
        if nxt is None:
            break
        # only a box of titles alone (no row line inside) or a box touching it: a short table with its own rows and a
        # title written between the two boxes is another table (energy bill: électricité, then gaz, 2026-11-19)
        if grid_lines_cached(tuple(t))[1] >= 2 and nxt[1] - t[3] > 0.012 * H:
            break
        t[3] = nxt[3]
    return tuple(t)


def regions(page: Image.Image, model: dict) -> dict:
    """header / lines / totals crop boxes for this page (found from its ruled boxes, else the model's defaults)."""
    W, H = page.size
    boxes = find_boxes(page)
    # the same rule as the first document (auto_layout.detect_cuts: a table may start at 12 % of the page)
    table = grow_table(table_box(page, boxes, W, H), boxes, W, H, page)
    pad = lambda b, p=8: (max(0, b[0] - p), max(0, b[1] - p), min(W, b[2] + p), min(H, b[3] + p))  # noqa: E731
    d = model["regions"]
    scale = lambda r: tuple(int(v * (W if i % 2 == 0 else H)) for i, v in enumerate(r))  # noqa: E731
    if model.get("fixed_regions"):  # automatic models (auto_layout.py): full-width bands, they follow the table's length
        if table is None:  # no ruled box: the long lines of a table without grid, else the cuts of the first invoice
            rc = rule_cuts(page)
            if rc:
                y1, y2, y3 = (int(v * H) for v in rc)
                return {"header": (0, 0, W, y1), "lines": (0, y1, W, y2), "totals": (0, y2, W, y3),
                        "footer": (0, y3, W, H), "found": True}
            return {k: scale(v) for k, v in d.items()} | {"found": False}
        below = [b for b in boxes if b[1] > table[3] - 4 and b[3] - b[1] > 0.035 * H
                 and not another_table(page, b, table)]  # a second table is not the totals box
        tot = below[0] if below else None
        if tot is not None:  # same rule as auto_layout.detect_cuts: side by side, the box nearest the right edge
            tot = min([b for b in below if abs(b[1] - tot[1]) < 0.02 * H], key=lambda b: abs(b[2] - table[2]))
        y1, y2 = max(0, table[1] - 8), min(H, table[3] + 8)
        y3 = min(H, tot[3] + 12) if tot else min(H, y2 + int(0.25 * H))
        y3 = max(y3, y2 + 60)
        return {"header": (0, 0, W, y1), "lines": (0, y1, W, y2), "totals": (0, y2, W, y3), "footer": (0, min(y3, H - 1), W, H),
                "found": True}
    if table is None:
        return {k: scale(v) for k, v in d.items()} | {"found": False}
    totals = next((b for b in boxes if b[1] > table[3] - 4 and b[3] - b[1] > 0.035 * H), None)
    head_top = int(d["header"][1] * H)
    out = {"header": (int(0.03 * W), head_top, int(0.97 * W), max(head_top + 60, table[1] - 6)),
           "lines": pad(table), "found": True}
    out["totals"] = pad(totals) if totals else (int(0.03 * W), table[3], int(0.97 * W), min(H, table[3] + int(0.16 * H)))
    return out


# ------------------------------------------------------------------ parsing
def num(s):
    """'2 410,200' -> 2410.2 ; '12,969' -> 12.969 ; '1 236' -> 1236 ; '' / junk -> None"""
    if s is None:
        return None
    t = str(s).replace(" ", " ").replace(" ", " ").strip()
    t = re.sub(r"[^\d,.\- ]", "", t).strip()
    if not re.search(r"\d", t):
        return None
    t = t.replace(" ", "")
    if "," in t and "." in t and t.rfind(".") > t.rfind(","):  # English style "1,980.00": comma thousands (2026-11-19)
        t = t.replace(",", "")
    elif "," in t:  # Tunisian style: comma decimals, dots or spaces as thousands
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def md_rows(text: str, _split: bool = False) -> list[list[str]]:
    """Markdown / pipe table -> rows of cells (separator rows dropped)."""
    rows = []
    for line in text.replace("<br>", " ; ").splitlines():
        line = line.strip().rstrip("\\").strip()  # "| BL-916 | … | Date courte |\" : a stray backslash ends some rows
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
        elif "	" in line:  # the model sometimes answers with tab-separated columns instead of a markdown table
            cells = [c.strip() for c in line.split("	")]
        else:
            continue
        if all(re.fullmatch(r":?-+:?", c) or c == "" for c in cells):  # "|---|---|-": a separator row, even ragged
            continue
        rows.append(cells)
    if len(rows) <= 1 and text.count("| |") > 1 and not _split:  # the model wrote everything on one line
        return md_rows(re.sub(r"\|\s+\|", "|\n|", text), True)  # once only: a run of empty cells "| | |…" looped forever
    return rows


EMPTY_RUN = re.compile(r"(?:\|\s*){12,}")  # 12 empty cells in a row: the model is stuck repeating "| | |"


NUMBER_CELL = re.compile(r"[+\-]?\d[\d\s.,]*%?")  # "70.400", "1 077,300", "19%" — not "Montant HT(4)"


def wordy(cell: str) -> bool:
    """A word, not a number: more letters than digits ("Montant HT(4)" is a title, "1 077,300 DT" is an amount)."""
    c = cell or ""
    return num(c) is None or sum(ch.isalpha() for ch in c) > sum(ch.isdigit() for ch in c)


def value_rows(text: str) -> int:
    """Rows that hold values (two numbers or more), not only column titles."""
    return sum(1 for r in md_rows(text or "") if sum(1 for c in r if NUMBER_CELL.fullmatch(c)) >= 2)


def table_ok(text: str) -> bool:
    """At least one row of values, and no endless run of empty cells (STEG bill: only the titles came out)."""
    return value_rows(text) > 0 and not EMPTY_RUN.search(text or "")


QTY_X_PRICE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*[x×X*]\s*(\d[\d  .,]*)\s*$")


def split_qty_price(text: str) -> str:
    """A column "Quantité x Prix" ("27 x 89,000") becomes two columns, Quantité and P.U., so both are read (2026-11-19).
    Only when most filled cells of that column have the "number x number" shape."""
    lines = text.splitlines()
    table = [(i, [c.strip() for c in ln.strip().strip("|").split("|")]) for i, ln in enumerate(lines) if "|" in ln]
    body = [(i, c) for i, c in table if not all(re.fullmatch(r":?-+:?", x) or x == "" for x in c)]
    if len(body) < 2:
        return text
    width = max(len(c) for _, c in body)
    for col in range(width):
        cells = [c[col] for _, c in body[1:] if col < len(c) and c[col]]
        if len(cells) < 1 or sum(1 for x in cells if QTY_X_PRICE.match(x)) < max(1, 0.6 * len(cells)):
            continue
        for i, c in table:
            if col >= len(c):
                continue
            m = QTY_X_PRICE.match(c[col])
            if m:
                parts = [m.group(1), m.group(2).strip()]
            elif re.fullmatch(r":?-+:?", c[col]):
                parts = [c[col], c[col]]
            elif i == body[0][0]:  # the titles row
                parts = ["Quantité", "P.U."]
            else:
                parts = [c[col], ""]
            c[col:col + 1] = parts
            lines[i] = "| " + " | ".join(c) + " |"
        return "\n".join(lines)
    return text


def ask_table(reader, image, max_new_tokens=1000, max_side=1400) -> str:
    """The article table. A broken answer (only empty cells, or stuck in a loop) is asked once more, with a stricter
    instruction and a penalty on repeating; the better of the two is kept, runs of empty cells removed."""
    txt = split_qty_price(reader._ask(image, TABLE_PROMPT, max_new_tokens=max_new_tokens, max_side=max_side, keep_lines=True))
    if table_ok(txt):
        return txt
    try:
        again = reader._ask(image, TABLE_RETRY_PROMPT, max_new_tokens=max_new_tokens, max_side=max_side, keep_lines=True,
                            repeat_penalty=1.15, dry_multiplier=0.8)
    except TypeError:  # a reader without sampling options
        again = reader._ask(image, TABLE_RETRY_PROMPT, max_new_tokens=max_new_tokens, max_side=max_side, keep_lines=True)
    best = again if value_rows(again) >= value_rows(txt) else txt
    return split_qty_price(EMPTY_RUN.sub("|", best))


def parse_lines(text: str, columns: list[dict]) -> list[dict]:
    keys = [c["key"] for c in columns]
    nums = {c["key"] for c in columns if c["type"] != "text"}
    out = []
    for cells in md_rows(text):
        if len(cells) > len(keys):  # an empty cell at the end, or a split designation
            cells = cells[:len(keys)] if all(not c for c in cells[len(keys):]) else cells
        if len(cells) != len(keys) and len([c for c in cells if c]) == len(keys):  # "BL-916|Ramette||4|…": doubled |
            cells = [c for c in cells if c]
        if len(cells) != len(keys):
            out.append({k: (cells[i] if i < len(cells) else "") for i, k in enumerate(keys)} | {"_bad": True})
            continue
        row = dict(zip(keys, cells))
        # the header row: its number columns hold words
        filled = [k for k in nums if row[k].strip()]
        # the titles row: its number columns hold words (an empty cell is not a word: "TVA 13 % | | | 11,922" is a row)
        if not filled or sum(1 for k in filled if wordy(row[k])) >= max(1, len(nums) - 1):
            continue
        out.append(row)
    return out


def text_pairs(text: str) -> list:
    """(label, value) from lines written without a table: 'Montant hors taxes : 3 410,100'."""
    out = []
    for line in text.replace("```", "").splitlines():
        if "|" in line:
            continue
        m = re.match(r"^\s*[-*•]*\s*(.*?[A-Za-zÀ-ÿ\u0621-\u064A%)].*?)\s*[:=]?\s+[€$£₹]?\s*(-?\d[\d \u00a0.,]*\d|\d)\s*"
                     r"(DT|TND|DTN|EUR|€|USD|\$|INR|₹|GBP|£|د|دت|دينار)?\s*$", line.strip())
        if m:
            out.append((m.group(1).strip(" :"), m.group(2).strip()))
            continue
        # an Arabic line written right to left: "3 563,086 : المبلغ الجملي" (the amount first, 2026-11-19)
        m = re.match(r"^\s*(-?\d[\d \u00a0.,]*\d|\d)\s*(?:DT|د|دت)?\s*[:=]?\s*([^\d|]*[\u0621-\u064A][^|]*?)\s*:?\s*$",
                     line.strip())
        if m:
            out.append((m.group(2).strip(" :"), m.group(1).strip()))
    return out


AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ـ": ""})
_KEY_DROP = re.compile(r"[^A-Z0-9%\u0621-\u064A]")


def key_text(s) -> str:
    """Upper-case letters, digits and % of a label, accents dropped; Arabic letters KEPT (alef forms, ة/ه, ى/ي folded).
    The old ASCII-only version turned every Arabic word into "" (all Arabic labels looked the same, 2026-11-19)."""
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).upper().translate(AR_FOLD)
    return _KEY_DROP.sub("", s)


TOTAL_NOT = {"tva": ("EXCL", "INCL", "SUBTOTAL", "ZWISCHEN", "NETTO", "BRUTTO", "OHNE", "HORS", "SANS"),
             "total_ht": ("INCL", "TTC", "BRUTTO"),
             "total_ttc": ("SOLDE", "RESTEAPAYER", "RESTEDU", "RESIDUAL")}  # left to pay after a deposit: auto_layout "solde"  # "Totaal excl. BTW" is the total without tax, not the tax
TOTAL_ROW = re.compile(r"(?i)\b(sous[- ]?total|subtotal|total|totaal|gesamt|summe|tva|vat|btw|mwst|ttc|net [àa] payer|"
                       r"montant (ht|ttc)|amount due|balance due)\b")


PLAIN_TOTAL = {"TOTAL", "TOTAAL", "GESAMT", "TOTALEUR", "TOTALUSD", "TOTALINR", "TOTALDT", "TOTALTND", "SUMME", "TOTAL€"}


def totals_in_rows(text: str) -> str:
    """Totals printed inside the articles table ("| | Total HT : | 46,68 € |"): as "label : amount" lines."""
    out = []
    for r in md_rows(text or ""):
        cells = [c for c in r if c]
        words = " ".join(c for c in cells if wordy(c))
        amounts = [c for c in cells if not wordy(c)]
        if words and amounts and TOTAL_ROW.search(words):
            out.append(f"{words.strip(' :')} : {amounts[-1]}")
    return "\n".join(out)


def parse_totals(text: str, totals: list[dict]) -> dict:
    rows = md_rows(text)
    pairs = []
    if len(rows) >= 2 and len(rows[0]) == len(rows[1]) and len(rows[0]) > 2:  # labels row + values row
        pairs = list(zip(rows[0], rows[1]))
    else:
        for r in rows:
            r = [c for c in r if c]
            if len(r) >= 2:
                pairs.append((r[0], r[-1]))
    pairs = [(lab, v) for lab, v in pairs if not re.search(r":\s*\d", lab)]  # 'Total HT : 12 | 3 | 4': labels lost
    pairs += text_pairs(text)
    out = {}
    for t in totals:
        for label, value in pairs:
            lab = key_text(label)
            if any(w in lab for w in t["match"]) and not any(w in lab for w in TOTAL_NOT.get(t["key"], ())):
                out[t["key"]] = value
                break
        out.setdefault(t["key"], "")
    if "total_ttc" in out and not out["total_ttc"]:  # a plain "Total" / "Totaal" / "Gesamt": the amount to pay
        out["total_ttc"] = next((v for lab, v in pairs if re.sub(r"[^A-Z]", "", lab.upper()) in PLAIN_TOTAL), "")
    rate = next((re.search(r"(\d+)\s*%", lab) for lab, _ in pairs if "TVA" in lab.upper().replace(".", "")), None)
    if rate:
        out["_tva_rate"] = float(rate.group(1)) / 100
    return out


def parse_header(text: str, fields: list[dict]) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:  # « "Oscar 12", } } », an answer cut short: every "key": "value" pair it holds
        data = {k: json.loads(f'"{v}"') if "\\" in v else v
                for k, v in re.findall(r'"([^"\n]+)"\s*:\s*"((?:[^"\\\n]|\\.)*)"', text or "")}

    def text(v):  # a value written on 2 lines may come as a list of lines: one value
        if isinstance(v, list):
            return " ".join(text(x) for x in v if text(x))
        return "" if v is None else str(v).strip()

    def bare(v, f):  # « Client : Clinique Essalem » for Client: the value only (its printed label left out)
        name = re.sub(r"\s*\(\d+\)$", "", str(f.get("name") or ""))
        if ":" in v and name:
            w = _drop_prefix(v, name)
            if w != v and w and v[:len(v) - len(w)].rstrip().endswith(":"):
                return w
        # « participer à la formation » read « la formation secourisme »: the end of its own printed label copied
        # in front of the value (2 words or more, a value left after it)
        ws, vs = name.lower().split(), v.split()
        for k in range(min(len(ws), len(vs) - 1), 1, -1):
            if [x.lower() for x in vs[:k]] == ws[-k:]:
                return " ".join(vs[k:])
        return v

    return {f["key"]: bare(text(data.get(f["key"], "")), f) for f in fields}


# ------------------------------------------------------------------ checks
def value_shape(v) -> str:
    """The look of a code: each digit -> 9, each letter -> A, the rest kept ('F-2026/1000' -> 'A-9999/9999').
    '' when the value is not a code (fewer than 3 digits, a date, words, too long)."""
    v = re.sub(r"\s*([/\-.])\s*", r"\1", str(v or "").strip())  # 'F-2026 / 1014' = 'F-2026/1014'
    if not (3 <= len(v) <= 30) or len(re.findall(r"\d", v)) < 3 or len(v.split()) > 2:
        return ""
    if re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", v):
        return ""
    return re.sub(r"[^\W\d_]", "A", re.sub(r"\d", "9", v))


def _shape_parts(s):
    """Letters and digits in order; signs and spaces left out ('F-2026/1014', 'F2026 / 1014' -> A 9): a dropped
    hyphen is not a wrong value, a code made of other parts is ('1593847R/A/M/000' -> 9 A 9)."""
    return [p[0] for p in re.findall(r"9+|A+", re.sub(r"[^9A]", "", s))]


def shape_like(value, shape: str) -> bool:
    """The value looks like the learnt shape: same order of letters / digits / signs, about the same length
    (an invoice number may gain a digit: 999 -> 1000). Owner 2026-11-19: on 3 scans of 100 the client MF
    '1593847R/A/M/000' was taken as the invoice number 'F-2026/1014' and nothing was yellow."""
    s = value_shape(value)
    if not shape or not str(value or "").strip():
        return True
    if not s:
        return False
    return _shape_parts(s) == _shape_parts(shape) and 0.6 <= len(s) / len(shape) <= 1.6


def parroted(value, shape: str) -> bool:
    """The AI copied the look it was shown instead of reading (« 7654321A/A/A/999 » for the shape 9999999A/A/A/999):
    4 places in a row or more hold the shape's own A / 9 letters. A real code rarely does (« 0987654B/A/M/000 »)."""
    v = re.sub(r"\s*([/\-.])\s*", r"", str(value or "").strip())
    run, letters, best = 0, 0, False  # with a letter A in the run: « 9999 » can be a real number
    for ch, sh in zip(v, shape or ""):
        if sh in "A9":
            run, letters = (run + 1, letters + (sh == "A")) if ch == sh else (0, 0)
            best = best or (run >= 4 and letters > 0)
    return best


def shape_part(value, shape: str) -> str:
    """« Facture FB-4557 », « e FB-4557 » (a word cut by the frame), « ° F31633 . »: the one word with the learnt look
    is the value, the rest is around it. Unchanged when no word or several words have that look."""
    v = str(value or "").strip()
    part = [w for w in (x.strip(" .,:;°\"'()[]") for x in v.split()) if w and shape_like(w, shape)]
    return part[0] if len(part) == 1 and shape else v


def fix_shapes(reader, header: dict, fields: list, image) -> list:
    """A code read with the wrong look (the client MF '1593847R/A/M/000' as the invoice number): 1. another field holds
    a value with the right look and its own value has the wrong look -> the model swapped them, put them back;
    2. else the field is asked alone (one short question). Still wrong -> left as read, check() marks it yellow.
    Returns the keys repaired. Owner 2026-11-19: 3 of 100 scans had this and nothing was yellow."""
    fixed = []
    shaped = [f for f in fields if f.get("shape")]
    for f in shaped:
        v = header.get(f["key"], "")
        if v:  # (empty: a code the 1st document had, read empty here — « VOTRE RÉF. » BC1836 given to another name —
            part = shape_part(v, f["shape"])  # is asked alone below)
            if part != str(v).strip():
                header[f["key"]] = part
                fixed.append(f["key"])
                continue
            if shape_like(v, f["shape"]):
                continue
        twin = None if not v else next((g for g in shaped if g is not f and header.get(g["key"])
                                        and shape_like(header[g["key"]], f["shape"])
                                        and not shape_like(header[g["key"]], g["shape"])), None)
        if twin:
            header[f["key"]], header[twin["key"]] = header[twin["key"]], v
            fixed += [f["key"], twin["key"]]
            continue
        try:
            ans = str(reader._ask(image, ONE_FIELD_PROMPT.format(label=f["label"], shape=f["shape"]), max_new_tokens=40,
                                  max_side=1400) or "")
        except Exception:  # noqa: BLE001 (only a second look)
            continue
        lines = [x.strip(" \"'`*:") for x in ans.replace("json", "").splitlines() if x.strip(" \"'`*:{}")]
        ans = lines[0] if lines else ""
        if ans and shape_like(ans, f["shape"]) and not parroted(ans, f["shape"]):
            header[f["key"]] = ans
            fixed.append(f["key"])
            # the field that had taken this code by mistake (« Sans libellé (2) » : « BC1836 ») is asked alone too
            for g in fields:
                if g is f or g.get("shape") or _fold(header.get(g["key"], "")) != _fold(ans):
                    continue
                try:
                    a2 = str(reader._ask(image, ONE_FIELD_ANY.format(label=g["label"]), max_new_tokens=60, max_side=1400) or "")
                except Exception:  # noqa: BLE001
                    continue
                rows = [x.strip(" \"'`*:") for x in a2.replace("json", "").splitlines() if x.strip(" \"'`*:{}")]
                a2 = rows[0] if rows else ""
                if a2 and _fold(a2) != _fold(ans) and _fold(a2) != "aucune":
                    header[g["key"]] = a2
                    fixed.append(g["key"])
    return fixed


def tidy_dates(inv: dict, model: dict):
    """A date read with words around it ('Le 22/03/2026', 'Date 05-12-2026') -> '22/03/2026'."""
    for fd in model.get("header", []):
        v = inv.get("header", {}).get(fd["key"])
        if fd.get("type") == "date" and v:
            m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d\d)\b", str(v))
            if m:
                inv["header"][fd["key"]] = f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
    return inv


def repair_lines(inv: dict, model: dict):
    """One line total misread (« 2 710,000 » for « 1 710,000 »): when quantity × unit price gives another amount AND the
    lines then add up exactly to the printed total before tax, the numbers prove the misread: the line takes
    quantity × unit price (written like the other amounts). Nothing is changed when the proof is missing."""
    rules = model.get("rules", {})
    q, pu, tot = rules.get("qty", "quantite"), rules.get("unit", "pu"), rules.get("total", "total")
    ht = num((inv.get("totals") or {}).get("total_ht"))
    lines = inv.get("lines") or []
    if ht is None or not lines:
        return
    vals = [num(ln.get(tot)) for ln in lines]
    if any(v is None for v in vals):
        return
    bad = []
    for i, ln in enumerate(lines):
        qv, pv = num(ln.get(q)), num(ln.get(pu))
        if None not in (qv, pv) and abs(qv * pv - vals[i]) > abs(qv) * 0.0006 + 0.003:
            bad.append((i, round(qv * pv, 3)))
    if len(bad) != 1:
        return
    i, good = bad[0]
    if abs(sum(vals) - vals[i] + good - ht) <= 0.002:
        old = str(lines[i].get(tot))
        s = f"{abs(good):,.3f}".replace(",", " ").replace(".", ",")
        if re.search(r"\d\.\d{3},", old):  # « 1.234,500 DT » kept in the page's own style
            s = s.replace(" ", ".")
        unit = re.sub(r"[-\d\s.,]+", "", old).strip()
        lines[i][tot] = ("-" if good < 0 else "") + s + (f" {unit}" if unit else "")


def check(inv: dict, model: dict) -> dict:
    """{cell id: reason} for every value that breaks a rule. Cell ids: header.<key>, lines.<i>.<key>, totals.<key>."""
    flags = {}
    rules = model.get("rules", {})
    f3 = lambda v: f"{v:,.3f}".replace(",", " ").replace(".", ",")  # noqa: E731
    for fd in model["header"]:
        v = inv["header"].get(fd["key"], "")
        if fd.get("required") and not v:
            flags[f"header.{fd['key']}"] = "Valeur non trouvée"
        elif fd.get("type") == "date" and v and not re.fullmatch(r"(0[1-9]|[12]\d|3[01])[/.-](0[1-9]|1[0-2])[/.-](19|20)\d\d", v):
            flags[f"header.{fd['key']}"] = "Date incomplète ou impossible"
        elif fd.get("type") == "tel" and v and len(re.sub(r"\D", "", v).removeprefix("216")) % 8:
            flags[f"header.{fd['key']}"] = "Numéro de téléphone incomplet (8 chiffres)"
        elif fd.get("type") == "num" and v and num(v) is None:
            flags[f"header.{fd['key']}"] = "Montant illisible"
        elif fd.get("shape") and v and (not shape_like(v, fd["shape"]) or parroted(v, fd["shape"])):
            flags[f"header.{fd['key']}"] = (f"Ne ressemble pas à « {fd['name']} » du modèle (forme attendue : {fd['shape']}, "
                                            "9 = chiffre, A = lettre) : vérifiez")
        elif fd.get("shape") and v and len(str(v)) >= 5:  # the same code under two names: one of them is wrong
            twin = next((g for g in model["header"] if g["key"] != fd["key"]
                         and str(inv["header"].get(g["key"], "")).replace(" ", "") == str(v).replace(" ", "")), None)
            if twin:
                flags[f"header.{fd['key']}"] = f"Même valeur que « {twin['name']} » : vérifiez"
    numeric = [c["key"] for c in model["columns"] if c["type"] != "text"]
    q, pu, tot = rules.get("qty", "quantite"), rules.get("unit", "pu"), rules.get("total", "total")
    lines_sum = 0.0
    for i, ln in enumerate(inv["lines"]):
        if ln.get("_bad"):
            for k in [c["key"] for c in model["columns"]]:
                flags[f"lines.{i}.{k}"] = "Ligne mal lue (colonnes)"
            continue
        qv, pv, tv = num(ln.get(q)), num(ln.get(pu)), num(ln.get(tot))
        fee = tv is not None and not str(ln.get(q, "")).strip() and not str(ln.get(pu, "")).strip()
        for k in numeric:  # a fixed fee line (only an amount: "Redevances fixes | | | 5,600") is not unreadable
            if num(ln.get(k)) is None and not (fee and not str(ln.get(k, "")).strip()):
                flags[f"lines.{i}.{k}"] = "Nombre illisible"
        if tv is not None:
            lines_sum += tv
        if None not in (qv, pv, tv) and abs(qv * pv - tv) > abs(qv) * 0.0006 + 0.003:  # (credit notes: qty < 0)
            for k in (q, pu, tot):
                qs = f"{qv:.0f}" if qv == int(qv) else f3(qv)
                flags.setdefault(f"lines.{i}.{k}", f"{qs} × {f3(pv)} = {f3(qv * pv)}, pas {f3(tv)}")
        gross, disc = rules.get("gross"), rules.get("discount")
        if gross and disc:
            gv, dv = num(ln.get(gross)), num(ln.get(disc))
            # the discount is an amount (brut − remise = net) or a rate « 5 % » (brut × (1 − 5 %) = net, the net rounded
            # to 3 decimals on the invoice): both are right (owner 2026-11-19: SIGMA, « Remise % » flagged on every line)
            rate = None not in (gv, dv, pv) and 0 <= dv <= 100 and abs(gv * (1 - dv / 100) - pv) <= 0.0015 + gv * 1e-5
            if None not in (gv, dv, pv) and abs(gv - dv - pv) > 0.0015 and not rate:
                pct = "%" in str(ln.get(disc, "")) or "%" in str(next((c["name"] for c in model["columns"] if c["key"] == disc), ""))
                for k in (gross, disc, pu):
                    flags.setdefault(f"lines.{i}.{k}", f"{f3(gv)} − {dv:g} % = {f3(gv * (1 - dv / 100))}, pas {f3(pv)}" if pct
                                     else f"{f3(gv)} − {f3(dv)} ≠ {f3(pv)}")
            if None not in (gv, dv) and not rate and rules.get("discount_rate") and abs(gv * rules["discount_rate"] - dv) > 0.0015:
                flags.setdefault(f"lines.{i}.{disc}", f"La remise devrait être {f3(gv * rules['discount_rate'])}")
    if not inv["lines"] and model["columns"]:  # an invoice always has articles: an empty table means the table was not read
        flags["totals.total_ht"] = "Aucun article lu : vérifiez le tableau de la facture"
    for k in ("total_ht", "total_ttc"):  # the model has this total but nothing was read: say it
        if inv["lines"] and any(x["key"] == k for x in model.get("totals", [])) and not inv["totals"].get(k):
            flags.setdefault(f"totals.{k}", "Total non trouvé : vérifiez la dernière page")
    t = {k: num(v) for k, v in inv["totals"].items() if not k.startswith("_")}
    for k, v in inv["totals"].items():
        if not k.startswith("_") and v and t.get(k) is None:
            flags[f"totals.{k}"] = "Nombre illisible"
    ht, fodec, tva, timbre, ttc = (t.get(k) for k in ("total_ht", "fodec", "tva", "timbre", "total_ttc"))
    if ht is not None and inv["lines"] and abs(lines_sum - ht) > 0.01 + 0.001 * len(inv["lines"]):
        flags["totals.total_ht"] = f"La somme des lignes fait {f3(lines_sum)}"
    if ht is not None and fodec is not None and abs(ht * 0.01 - fodec) > 0.002:
        flags["totals.fodec"] = f"1 % de {f3(ht)} = {f3(ht * 0.01)}"
    # the rate written next to « TVA » on this page, else the one learnt; a model whose label had no rate (several rates,
    # 19 % + 7 %, in a VAT table) only checks the VAT stays possible (0 to 19 %); the total TTC check still runs
    rate = inv["totals"].get("_tva_rate", rules.get("tva_rate", 0.19))
    if ht is not None and tva is not None:
        base = ht + (fodec or 0)
        if rate is None:
            if base > 0 and not (0 <= tva <= base * 0.19 + 0.003):
                flags["totals.tva"] = f"La TVA fait {tva / base * 100:.1f} % de {f3(base)} : vérifiez"
        elif abs(base * rate - tva) > 0.003:
            flags["totals.tva"] = f"{round(rate * 100)} % de {f3(base)} = {f3(base * rate)}"
    if None not in (ht, tva, ttc):
        calc = ht + (fodec or 0) + tva + (timbre or 0)
        if abs(calc - ttc) > 0.004:
            # a fee printed under its own name in any language (« Stamp duty », « Port », « Frais ») is part of the
            # sum when adding it makes the total right; no word list
            import itertools

            extra = [t[k] for k in t if k.startswith("t_") and isinstance(t.get(k), (int, float))][:6]
            fits = any(abs(calc + sum(c) - ttc) <= 0.004 for r in range(1, len(extra) + 1)
                       for c in itertools.combinations(extra, r))
            if not fits:
                flags["totals.total_ttc"] = f"La somme fait {f3(calc)}"
    for k, why in (inv.get("_stamped") or {}).items():  # a stamp / a signature on the value (stamp_flags)
        flags.setdefault(k, why)
    for k in inv.get("_unread") or []:  # empty, but something is written at its place (unread_flags)
        if not str(inv["header"].get(k.split(".", 1)[1], "")).strip():
            flags.setdefault(k, UNREAD_WHY)
    return flags


# ------------------------------------------------------------------ reading
AREA_PROMPT = "Recopie exactement le texte de cette image, ligne par ligne, de haut en bas. N'ajoute rien."


def line_values(reader, page, fields, header, max_rows=25):
    """Handwriting is misread on the whole page more than on its line alone (« Mehdi » read « Mendi »). Every printed
    line of the page is read alone, cut to its ink; a line « label : value » whose label is a field's name gives that
    field's value when it differs from the page reading by a few letters only (a misread, not another value).
    {key: better value}."""
    import difflib

    import numpy as np

    import auto_layout as al
    rows = al.text_rows(page, max_rows=max_rows)
    if not rows:
        return {}
    W, out = page.size[0], {}
    names = {_fold(re.sub(r"\s*\(\d+\)$", "", f["name"])): f for f in fields if not f.get("box") and not f.get("choices")}
    for y0, y1 in rows:
        c = page.crop((0, y0, W, y1))
        d = np.asarray(c.convert("L")) < 150
        xs = np.where(d.any(axis=0))[0]
        if not len(xs):
            continue
        c = c.crop((max(0, xs[0] - 12), 0, min(W, xs[-1] + 12), c.size[1]))
        line = reader._ask(c, al.TRANSCRIBE_PROMPT, max_new_tokens=80, max_side=1400, keep_lines=True)
        for part in [p for ln in line.replace("\\n", "\n").splitlines() for p in al._PAIR_SEP.split(ln.strip())]:
            if ":" not in part:
                continue
            lab, val = (x.strip(" |*") for x in part.split(":", 1))
            f = names.get(_fold(lab)) or next((g for k, g in names.items() if k and
                                               difflib.SequenceMatcher(None, k, _fold(lab)).ratio() >= 0.85), None)
            if not f or not val:
                continue
            old = str(header.get(f["key"]) or "")
            r = difflib.SequenceMatcher(None, _fold(old), _fold(val)).ratio() if old else 0
            if old and _fold(old) != _fold(val) and r >= 0.7 and (not f.get("shape") or shape_like(val, f["shape"])):
                out[f["key"]] = val
        for f in fields:  # a blank inside a sentence (« dans le cadre de une inscription universitaire. »): the words
            if not str(f.get("label", "")).startswith("la valeur écrite après"):  # after its printed words, to the
                continue                                                          # next comma or full stop
            name = re.sub(r"\s*\(\d+\)$", "", f["name"])
            m = re.search(r"(?<!\w)" + re.escape(name) + r"\s+([^,;.]+)", line, re.I)
            old = str(header.get(f["key"]) or out.get(f["key"]) or "")
            if not m or not old:
                continue
            val = m.group(1).strip()
            r = difflib.SequenceMatcher(None, _fold(old), _fold(val)).ratio()
            if _fold(old) != _fold(val) and r >= 0.8 and abs(len(val) - len(old)) <= 3:
                out[f["key"]] = val
    return out


def stripe_parts(crop, per=6):
    """A column stripe cut between its text rows into pieces of `per` rows (found from the ink, no AI)."""
    import numpy as np
    dark = np.asarray(crop.convert("L")) < 150
    dark[:, dark.mean(axis=0) > 0.6] = False  # the table's vertical lines (ink on every row) are not text
    ink = dark.sum(axis=1)
    on = (ink > 1) & (ink < 0.8 * dark.shape[1])  # nor its horizontal rules (ink across the whole stripe)
    rows, y = [], 0
    while y < len(on):
        if on[y]:
            y0 = y
            while y < len(on) and on[y]:
                y += 1
            if y - y0 >= 6:
                rows.append((y0, y))
        y += 1
    if len(rows) <= per + 2:
        return [crop]
    out = []
    for i in range(0, len(rows), per):
        a, b = rows[i][0], rows[min(i + per, len(rows)) - 1][1]
        top = (rows[i - 1][1] + a) // 2 if i else 0
        bot = (b + rows[i + per][0]) // 2 if i + per < len(rows) else crop.size[1]
        out.append(crop.crop((0, top, crop.size[0], bot)))
    return out


def read_area(reader, page, box, lines=False):
    """The text inside box (page fractions): one string, or the list of its lines (lines=True, a column stripe)."""
    W, H = page.size
    x1, y1, x2, y2 = box
    crop = page.crop((max(0, int(x1 * W) - 6), max(0, int(y1 * H) - 6), min(W, int(x2 * W) + 6), min(H, int(y2 * H) + 6)))
    parts = stripe_parts(crop) if lines else [crop]  # a long column read 6 rows at a time: the small AI loses its
    txt = "\n".join(reader._ask(c, AREA_PROMPT, max_new_tokens=400 if lines else 120,  # place in a long list
                                max_side=1000, keep_lines=True) for c in parts)  # (« Boîte » read « Bouteille »)
    txt = txt.replace("\\n", "\n")  # the AI sometimes writes the line breaks as the 2 letters « \n »
    rows = [r.strip(" |*`") for r in txt.replace("```", "").splitlines()]
    rows = [r for r in rows if r and not re.fullmatch(r"[|\-\s:]*", r)]
    return rows if lines else " ".join(rows)


def _fold(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _drop_prefix(text, label):
    """'Remise % 5 % 10 %' without its title 'Remise %' (spaces, accents and case ignored)."""
    want, k = _fold(label), 0
    if not want:
        return text
    for i, ch in enumerate(text):
        if _fold(ch):
            if k < len(want) and _fold(ch) == want[k:k + len(_fold(ch))]:
                k += len(_fold(ch))
                if k >= len(want):
                    return text[i + 1:].lstrip(" :.-–—|")
            else:
                return text
    return text


NUM_TOKEN = re.compile(r"-?\d{1,3}(?:[  .]\d{3})*(?:[,.]\d+)?\s*%?|-?\d+(?:[,.]\d+)?\s*%?")


def column_values(lines, col, n_rows=0) -> list:
    """Values read in a drawn column stripe of a page: the title is dropped when the page repeats it; a column the AI
    gave back on ONE line ('Remise % 5 % 10 % 0 %') is cut into one value per article (numbers only)."""
    if lines and any(_fold(lines[0]) == _fold(col.get(k, "")) for k in ("name", "title")):
        lines = lines[1:]
    elif lines:
        for k in ("title", "name"):
            rest = _drop_prefix(lines[0], col.get(k, ""))
            if rest != lines[0]:
                lines = ([rest] if rest.strip() else []) + lines[1:]
                break
    if lines and col.get("type") in ("num", "int") and num(lines[0]) is None and len(lines) > 1:
        lines = lines[1:]
    if n_rows > 1 and len(lines) < n_rows:  # fewer values than articles: some lines hold several numbers
        toks = [t.strip() for ln in lines for t in NUM_TOKEN.findall(ln)]
        if len(toks) == n_rows:
            return toks
    return lines


# ---------------------------------------------------------------- a box drawn around a label and its value
LABEL_WORDS = ["matricule fiscale", "matricule fiscal", "code client", "code tva", "n° client", "réf client", "référence",
               "date d'échéance", "échéance", "mode de paiement", "mode de règlement", "bon de commande", "bon de livraison",
               "client", "mf", "m.f", "tél", "tel", "téléphone", "fax", "gsm", "adresse", "email", "e-mail", "rib", "iban",
               "date", "réf", "ref", "bl", "bc", "nom", "prénom", "cin", "objet", "vendeur", "commercial", "devise"]


def label_pairs(text) -> list:
    """[(label, value)] in the text of a drawn box: 'MF : X — Tél : Y' -> two; 'FACTURE N° 123' / 'Le 01/02/2026'
    (no « : »); 'Client' on one line and the name below; 'MF 1234567A' (a known label word). (None, text) if none."""
    rows = [r.strip() for r in str(text).replace("\\n", "\n").splitlines() if r.strip()]
    one = " ".join(rows)
    # 1. « label : value » one or more times (the label: a few words without digits, before a colon)
    marks = list(re.finditer(r"(?:^|(?<=[\s—–|;,]))([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ°'’.\s/]{0,28}?)\s*:\s*", one))
    if marks:
        out = []
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(one)
            val = one[m.end():end].strip(" —–-|;,")
            if val:
                out.append((m.group(1).strip(" .—–-"), val))
        lead = one[:marks[0].start()].strip(" —–-|;,")
        if out and not lead:
            return out
    # 2. 'FACTURE N° 2026364', 'Le 20/11/2026'
    try:
        import auto_layout
        sp = auto_layout.split_line(one)
    except Exception:
        sp = []
    if sp:
        return sp
    # 3. the label alone on the first line, the value under it
    if len(rows) > 1 and not re.search(r"\d", rows[0]) and len(rows[0].split()) <= 4:
        return [(rows[0].strip(" :.-"), " ".join(rows[1:]))]
    # 4. a known label word then the value: 'MF 1234567A/M/000', 'Tél 71 000 000'
    low = one.lower()
    for w in sorted(LABEL_WORDS, key=len, reverse=True):
        if low.startswith(w + " ") or low.startswith(w + "."):
            rest = one[len(w):].strip(" .:-—–")
            if rest:
                return [(one[:len(w)], rest)]
    # 5. any short word in capitals (dots allowed) then a value starting with a digit: 'ICE 001234', 'R.C. B0123'
    m = re.match(r"^([A-ZÀ-Ý](?:[A-ZÀ-Ý.]){0,7})\s+(?=[\d+])(.+)$", one)
    if m and len(m.group(1).replace(".", "")) >= 2:
        return [(m.group(1), m.group(2).strip())]
    return [(None, one)]


def box_value(text, field) -> str:
    """The value of a drawn information in the text of its box on another invoice: the label read on the 1st
    invoice (and the other labels of the same box) are left out."""
    pairs = label_pairs(text)
    want = [_fold(x) for x in (field.get("box_label"), field.get("name")) if x]
    for lab, val in pairs:
        if lab and _fold(lab) in want:
            return val
    for lab, val in pairs:  # 'Facture N°' read 'N°' this time: same kind of label
        if lab and want and any(w and (w in _fold(lab) or _fold(lab) in w) for w in want):
            return val
    if len(pairs) == 1:
        lab, val = pairs[0]
        return val if (lab is None or not field.get("box_label")) else val
    return str(text).strip()


def read_invoice(reader, image: Image.Image, model: dict) -> dict:
    t0 = time.perf_counter()
    try:  # a sheet scanned crooked (up to 30° right or left) is made level before it is matched to the model
        import auto_layout
        image = auto_layout.deskew(image.convert("RGB"))
    except Exception:  # noqa: BLE001
        pass
    try:
        page, info = aligner(model).align(image)
    except ValueError:
        page, info = image.resize(Image.open(model["_dir"] / model["example"]).size), {"method": "none"}
    reg = regions(page, model)
    named = [f for f in model["header"] if not f.get("box") and f.get("zone") not in ("footer", "page", "ticks")]
    anywhere = [f for f in model["header"] if not f.get("box") and f.get("zone") == "page"]  # added by the AI page check
    below = [f for f in model["header"] if not f.get("box") and f.get("zone") == "footer"]  # under the totals
    pos_cols = [c for c in model["columns"] if not c.get("box")]
    keys = "\n".join(field_line(f) for f in named)
    raw_h, raw_l, raw_t = "{}", "", ""
    if model.get("kind") == "form":  # a form (fiche, demande): only "label : value" fields, the whole page, no table
        if named:
            raw_h = reader._ask(page, FORM_PROMPT.format(keys=keys), max_new_tokens=max(500, 45 * len(named)), max_side=1600)
    else:
        if named:  # a header zone under 15 % of the page (cut too high): the informations are looked for on the page
            hz = reg["header"] if (reg["header"][3] - reg["header"][1]) >= 0.15 * page.size[1] else (0, 0) + page.size
            raw_h = reader._ask(page.crop(hz), HEADER_PROMPT.format(keys=keys), max_new_tokens=400, max_side=1400)
        raw_l = ask_table(reader, page.crop(reg["lines"]), max_new_tokens=900, max_side=1400)
        tz = totals_zone(page, reg["totals"][1], reg["totals"][3])
        raw_t = ask_totals(reader, page.crop(tz), max_new_tokens=200)
        if not any(v for k, v in parse_totals(raw_t, model["totals"]).items() if not k.startswith("_")):
            raw_t = (raw_t + "\n" + totals_in_rows(raw_l)).strip()  # the totals are inside the table
    header = parse_header(raw_h, named)
    if model.get("kind") == "form" and len(named) > 15:  # a long form: the small AI stops before the end of the list;
        miss = [f for f in named if not header.get(f["key"])]  # the empty ones asked again, alone (owner 2026-11-20)
        if miss:
            more = parse_header(reader._ask(page, FORM_PROMPT.format(keys="\n".join(field_line(f) for f in miss)),
                                            max_new_tokens=max(300, 45 * len(miss)), max_side=1600), miss)
            header.update({k: v for k, v in more.items() if v})
    if model.get("kind") == "form" and named:  # each « label : value » line read alone, sharper (« Mendi » -> « Mehdi »)
        try:
            header.update(line_values(reader, page, named, header))
        except Exception:  # noqa: BLE001  (a help, never a reason to fail)
            pass
    if named:
        fix_shapes(reader, header, named, page if model.get("kind") == "form" else page.crop(hz))
    for f in model["header"]:  # tick boxes: looked at the same places, no AI (ticks.py)
        if f.get("choices"):
            import ticks

            header[f["key"]] = ticks.read_ticks(page, f)
    if anywhere:
        keys_p = "\n".join(field_line(f) for f in anywhere)
        header.update(parse_header(reader._ask(page, HEADER_PROMPT.format(keys=keys_p), max_new_tokens=400, max_side=1600),
                                   anywhere))
    if below:
        W, H = page.size
        zone = reg.get("footer") or (0, reg["totals"][3], W, H)
        keys_b = "\n".join(field_line(f) for f in below)
        header.update(parse_header(reader._ask(page.crop(zone), HEADER_PROMPT.format(keys=keys_b), max_new_tokens=400,
                                               max_side=1400), below))
    for f in model["header"]:
        if f.get("box") and f.get("box_lines"):  # printed without a label, found here on the 1st page: its line(s)
            header[f["key"]] = " ".join(read_area(reader, page, f["box"], lines=True)[:f["box_lines"]])
            if f.get("shape"):
                header[f["key"]] = shape_part(header[f["key"]], f["shape"])
        elif f.get("box"):  # drawn by the user: the label of the box is not part of the value
            header[f["key"]] = box_value(read_area(reader, page, f["box"]), f)
    for g in model["header"]:  # a field read in its box that holds exactly another field's code (« Sans libellé (2) » :
        v = header.get(g["key"], "")  # « BC1836 » of « VOTRE RÉF. »): the wrong place was read, it is asked alone
        twin = next((f for f in model["header"] if f is not g and f.get("shape") and not g.get("shape") and v
                     and _fold(header.get(f["key"], "")) == _fold(v) and shape_like(v, f["shape"])), None)
        if twin:
            try:
                a2 = str(reader._ask(page, ONE_FIELD_ANY.format(label=g["label"]), max_new_tokens=60, max_side=1400) or "")
                rows = [x.strip(" \"'`*:") for x in a2.replace("json", "").splitlines() if x.strip(" \"'`*:{}")]
                a2 = rows[0] if rows else ""
                header[g["key"]] = "" if not a2 or _fold(a2) in ("aucune", _fold(v)) else a2
            except Exception:  # noqa: BLE001
                pass
    seen = {}
    for g in model["header"]:  # two codes of the same look read with one value (the supplier's « MF » and the client's
        v = _fold(header.get(g["key"], ""))  # « MF (2) »): the later one is asked alone, by its own description
        if not v or not g.get("shape"):
            continue
        if v in seen and seen[v].get("shape") == g["shape"]:
            # the other code of this look printed on the page (« MF: 1593847R/A/M/000 » read inside another value)
            # that one of the two had on the 1st document goes back to it
            codes = {_fold(c): c for x in header.values() for c in re.findall(r"[\w/\-.]{5,}", str(x or ""))
                     if shape_like(c, g["shape"]) and _fold(c) != v}
            own = next((h for h in (seen[v], g) if h.get("first") and _fold(h["first"]) in codes), None)
            if own:
                header[own["key"]] = codes[_fold(own["first"])]
                seen.setdefault(v, g)
                continue
            try:
                a2 = str(reader._ask(page, ONE_FIELD_PROMPT.format(label=g["label"], shape=g["shape"]), max_new_tokens=40,
                                     max_side=1600) or "")
                rows = [x.strip(" \"'`*:") for x in a2.replace("json", "").splitlines() if x.strip(" \"'`*:{}")]
                a2 = rows[0] if rows else ""
                if a2 and shape_like(a2, g["shape"]) and _fold(a2) != v:
                    header[g["key"]] = a2
            except Exception:  # noqa: BLE001
                pass
        seen.setdefault(v, g)
    for g in model["header"]:  # a text field that read another field's line (« Adresse » : « MF: 1593847R/A/M/000 »)
        v = _fold(header.get(g["key"], ""))
        code = next((header[f["key"]] for f in model["header"] if f is not g and f.get("shape") and not g.get("shape")
                     and len(_fold(header.get(f["key"], ""))) >= 6 and _fold(header[f["key"]]) in v), None)
        if not code:
            continue
        try:
            a2 = str(reader._ask(page, ONE_FIELD_ANY.format(label=g["label"]), max_new_tokens=60, max_side=1400) or "")
            rows = [x.strip(" \"'`*:") for x in a2.replace("json", "").splitlines() if x.strip(" \"'`*:{}")]
            a2 = rows[0] if rows else ""
            if a2 and _fold(code) not in _fold(a2) and _fold(a2) != "aucune":
                header[g["key"]] = a2
        except Exception:  # noqa: BLE001
            pass
    lines = parse_lines(raw_l, pos_cols)
    for c in model["columns"]:
        if c.get("box"):  # a column chosen on the page: its stripe of this page's table, one value per article
            H = page.size[1]
            t = reg["lines"]
            vals = column_values(read_area(reader, page, [c["box"][0], t[1] / H, c["box"][1], t[3] / H], lines=True), c,
                                 len(lines))
            for i, ln in enumerate(lines):
                ln[c["key"]] = vals[i] if i < len(vals) else ""
    tables = read_tables(reader, page, model)
    inv = {"header": header, "lines": lines, "tables": tables,
           "totals": parse_totals(raw_t, model["totals"]),
           "raw": {"header": raw_h, "lines": raw_l, "totals": raw_t}, "align": info, "regions_found": reg["found"]}
    for ln in inv["lines"]:  # 'FIBROLAX 250ML ; Lot N ST26115 ; BL 579' stays one designation, cleaner separator
        for k, v in ln.items():
            if isinstance(v, str):
                ln[k] = re.sub(r"\s*;\s*", " ; ", v).strip(" ;")
    tidy_dates(inv, model)
    repair_lines(inv, model)  # a misread amount the numbers prove (q × pu and the printed total agree)
    try:  # a stamp or a signature on a value: the reading may be wrong without any rule seeing it -> checked by the user
        inv["_stamped"] = stamp_flags(page, model, reader)
    except Exception:  # noqa: BLE001  (a help, never a reason to fail)
        inv["_stamped"] = {}
    try:  # empty, but written at its place: the AI missed it (an empty box with nothing written is NOT flagged)
        where = {}
        inv["_unread"] = unread_flags(page, model, header, where)
        inv["_unread"] = reread_missed(reader, page, model, header, inv["_unread"], where)
    except Exception:  # noqa: BLE001
        inv["_unread"] = inv.get("_unread") or []
    inv["flags"] = check(inv, model)
    inv["seconds"] = time.perf_counter() - t0
    inv["page_image"] = page
    return inv


def colour_ink(im: Image.Image):
    """Coloured ink (a stamp, a signature, a pen) as a True/False array: a strong colour, not grey and not pale."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    paper = np.percentile(a.reshape(-1, 3), 90, axis=0).clip(60, 255)  # a yellow lamp / a phone photo: the paper
    a = (a * (255.0 / paper)).clip(0, 255)  # is made white again, so a grey text under that light is not « coloured »
    return ((a.max(2) - a.min(2)) > 35) & (a.min(2) < 225)


STAMP_PROMPT = ("Detect every stamp (rubber stamp, seal, round or rectangular ink stamp) and every handwritten "
                "signature on this page. Output JSON only: a list of {\"label\": \"stamp\" or \"signature\", "
                "\"bbox_2d\": [x1, y1, x2, y2]}. Output [] if there is none.")


def stamp_boxes(reader, page: Image.Image) -> list:
    """[[x1, y1, x2, y2] page fractions] of the stamps and signatures the AI sees on the page (tools/probe_stamps.py:
    47 of 50 dense stamps found, grey and black ones too; it sometimes boxes a table: never used alone)."""
    txt = reader._ask(page, STAMP_PROMPT, max_new_tokens=300, max_side=1400, keep_lines=True)
    out = []
    for m in re.finditer(r'"bbox_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]', txt or ""):
        x1, y1, x2, y2 = (int(v) / 1000 for v in m.groups())
        if x2 > x1 and y2 > y1 and (x2 - x1) * (y2 - y1) < 0.35:  # not « the whole page »
            out.append([x1, y1, x2, y2])
    return out


UNREAD_WHY = "Vide, mais quelque chose est écrit à sa place sur la page : vérifiez"


REREAD_PROMPT = ("Recopie exactement le texte écrit dans cette image (imprimé ou à la main), avec les accents. "
                 "Réponds seulement avec ce texte. S'il n'y a rien d'écrit, réponds : VIDE")


def reread_missed(reader, page, model, header, keys, where) -> list:
    """The AI left these informations empty but something is written at their place (unread_flags): ask it again on
    that small piece of the page only (2026-11-22: the supplier's name, written without a label, came back empty on
    every copy after the 1st). Read -> the value is filled, no yellow; still nothing -> stays yellow. Returns what is
    left to flag."""
    ask = getattr(reader, "_ask", None)
    if not keys or ask is None:
        return keys
    names = {f["key"]: f for f in model.get("header", [])}
    left = []
    for key in keys:
        k = key.split(".", 1)[1]
        r = where.get(k)
        if not r:
            left.append(key)
            continue
        x0, y0, x1, y1 = r
        crop = page.crop((max(0, x0 - 6), max(0, y0 - 6), min(page.width, x1 + 6), min(page.height, y1 + 6)))
        if crop.height < 80:  # a small line: bigger, the model reads small print badly
            z = 80 / crop.height
            crop = crop.resize((int(crop.width * z), 80), Image.LANCZOS)
        try:
            v = ask(crop, REREAD_PROMPT, 40, 1024)
        except Exception:  # noqa: BLE001
            v = ""
        v = " ".join(str(v or "").split()).strip(" \"'«»")
        f = names.get(k, {})
        lab = "" if f.get("no_label") else re.sub(r"\s*\(\d+\)$", "", f.get("name", "")).rstrip(" :")
        if lab:  # « Adresse : Rue … » -> « Rue … »
            v = re.sub(r"^\s*" + re.escape(lab) + r"\s*[:.\-]?\s*", "", v, flags=re.I)
        if not v or _fold(v) in ("vide", "rien", "none", "aucun", "n/a") or len(v) > 200:
            left.append(key)
            continue
        header[k] = v
    return left


def unread_flags(page: Image.Image, model: dict, header: dict, where: dict | None = None) -> list:
    """Flag keys of the EMPTY informations whose place holds writing (owner 2026-11-21). In real life many boxes stay
    empty (optional): an empty box is never flagged by itself. Only when this page has ink at the value's place that
    the 1st document did not have there (its printed label and rules are taken away) is the AI's empty answer doubted.
    The place comes from the 1st document (model["boxes"]), the page is aligned to it; the 1st document's line is
    matched on this page within 30 px (a straightened page sits a few pixels off)."""
    boxes = model.get("boxes") or {}
    if not boxes:
        return []
    try:
        first = Image.open(Path(model["_dir"]) / model["example"]).convert("RGB")
        first = first if first.size == page.size else first.resize(page.size)
    except Exception:  # noqa: BLE001
        return []
    W, H = page.size
    clean = lambda m: cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))  # noqa: E731 (dust)
    here = clean((np.asarray(page.convert("L")) < 160) | colour_ink(page))
    old = clean((np.asarray(first.convert("L")) < 160) | colour_ink(first))
    out = []
    for f in model["header"]:
        k, b = f["key"], boxes.get(f["key"])
        if f.get("hidden") or f.get("choices") or str(header.get(k, "")).strip() or not b:
            continue
        if (b[2] - b[0]) > 0.6 or (b[3] - b[1]) > 0.1:  # a real place, not a whole zone
            continue
        x0, y0 = max(0, int((b[0] - 0.005) * W)), max(0, int((b[1] - 0.003) * H))
        x1, y1 = min(W, int((b[2] + 0.04) * W)), min(H, int((b[3] + 0.003) * H))  # a longer value goes on to the right
        if x1 - x0 < 8 or y1 - y0 < 5:
            continue
        # where this line sits on this page: matched on the PRINTED part only (the label on the left, the rules; the
        # 1st document's value taken away), within 30 px (a straightened page sits a few pixels off)
        mx0, my0, my1 = max(0, x0 - int(0.3 * W)), max(0, y0 - int(0.01 * H)), min(H, y1 + int(0.01 * H))
        tm = old[my0:my1, mx0:x1].astype(np.float32)
        tm[y0 - my0:y1 - my0, x0 - mx0:] = 0
        dx = dy = 0
        pad = 30
        ya, yb, xa, xb = max(0, my0 - pad), min(H, my1 + pad), max(0, mx0 - pad), min(W, x1 + pad)
        img = here[ya:yb, xa:xb].astype(np.float32)
        if tm.sum() >= 50 and img.shape[0] > tm.shape[0] and img.shape[1] > tm.shape[1]:
            _, _, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(img, tm, cv2.TM_CCORR_NORMED))
            dx, dy = xa + bx - mx0, ya + by - my0
        sx0, sy0 = min(max(0, x0 + dx), W - 1), min(max(0, y0 + dy), H - 1)
        cur = here[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)] > 0
        if where is not None:  # the place on THIS page, for reread_missed
            where[k] = (sx0, sy0, sx0 + cur.shape[1], sy0 + cur.shape[0])
        ref = old[y0:y0 + cur.shape[0], x0:x0 + cur.shape[1]]
        # each stroke here: printed when it lies on the 1st document's ink almost pixel for pixel (a label letter that
        # spills into the place, a rule); a value written here is other strokes, even where the 1st document's was
        on_old = cv2.dilate(ref, np.ones((3, 3), np.uint8)).astype(bool)
        n, lab, stats, _ = cv2.connectedComponentsWithStats(cur.astype(np.uint8), 8)
        h, w = cur.shape
        strokes = printed = 0
        for c in range(1, n):
            st = stats[c]
            if st[4] < 12 or st[3] < 0.2 * h or st[2] >= 0.5 * w:  # a speck, a rule line of the scan
                continue
            if (((lab == c) & on_old).sum()) < 0.85 * st[4]:
                strokes += int(st[4])
            else:
                printed += int(st[4])
        # the 1st document's own value here (same filters): when this page holds almost all of it again, the SAME
        # text is printed here (a supplier's address on every invoice) and the AI's empty answer missed it (seen
        # 2026-11-22 on the 100-invoice test: « Zone Industrielle, Rue 7 » read empty). Printed guides inside the place
        # (dots, a « DT », « /  / ») are a small part of a value, so an empty optional box stays white.
        n2, _, st2, _ = cv2.connectedComponentsWithStats(ref.astype(np.uint8), 8)
        first_ink = sum(int(s[4]) for s in st2[1:] if not (s[4] < 12 or s[3] < 0.2 * h or s[2] >= 0.5 * w))
        same = bool(f.get("filled")) and first_ink >= 120 and printed >= 0.8 * first_ink  # a logo, never read: no
        if os.environ.get("SCAN_DEBUG_UNREAD"):
            print("unread", k, strokes, printed, first_ink, (dx, dy))
        if strokes >= 40 or same:  # one small written figure (« 2 ») is about 100 px of ink at 150 dpi
            out.append("header." + k)
    return out


def stamp_flags(page: Image.Image, model: dict, reader=None) -> dict:
    """{flag key: reason} for the values a stamp or a signature covers. Ink on the value's line that also spills into
    the blank space just above and below it: a typed or written value stays on its line, a stamp or a signature
    crosses the lines. The value's place comes from the 1st document (page aligned to it), stretched right to the
    end of the written line.
    - coloured ink (blue, red, violet…): enough by itself, unless it lies on ink of the 1st document (a logo);
    - grey or black ink (a grey scan, a black stamp): only ink that was not on the 1st document, and only where the
      AI also sees a stamp (asked once, and only when such ink is found: a clean page costs nothing more)."""
    boxes = model.get("boxes") or {}
    if not boxes:
        return {}
    first = None
    try:
        first = Image.open(Path(model["_dir"]) / model["example"]).convert("RGB")
        first = first if first.size == page.size else first.resize(page.size)
    except Exception:  # noqa: BLE001
        pass
    now = colour_ink(page)
    dark = np.asarray(page.convert("L")) < 160
    old = new_dark = raw_old = None
    if first is not None:  # every ink of the 1st document, a little wider (a scan is never exactly on it)
        raw_old = (colour_ink(first) | (np.asarray(first.convert("L")) < 160)).astype(np.uint8)
        old = cv2.dilate(raw_old, np.ones((11, 11), np.uint8)).astype(bool)
        new_dark = (dark | now) & ~old
    W, H = page.size
    keys = {f["key"]: "header." + f["key"] for f in model["header"]}
    keys.update({"tot." + t["key"]: "totals." + t["key"] for t in model["totals"]})
    out, maybe, h, gap = {}, {}, max(3, int(0.015 * H)), int(0.05 * W)
    why = "Un tampon ou une signature couvre cette valeur : vérifiez-la sur la page"
    for k, b in boxes.items():
        if k not in keys or not b or (b[2] - b[0]) > 0.6 or (b[3] - b[1]) > 0.1:  # a real place, not a whole zone
            continue
        x0, y0 = max(0, int((b[0] - 0.01) * W)), max(h, int((b[1] - 0.005) * H))
        x1, y1 = min(W, int((b[2] + 0.01) * W)), min(H - h, int((b[3] + 0.005) * H))
        if x1 - x0 < 5 or y1 - y0 < 5:
            continue
        cols, last, x = (dark[y0:y1] | now[y0:y1]).any(0), x1, x1  # the written line goes on to the right
        while x < W and x - last < gap:
            last = x if cols[x] else last
            x += 1
        x1 = min(W, last + 5)

        def crossing(ink):  # the side bands' ink (0 when the value's line has too little ink)
            a = float(ink[y0:y1, x0:x1].mean())
            side = (float(ink[y0 - h:y0, x0:x1].mean()) + float(ink[y1:y1 + h, x0:x1].mean())) / 2
            return side if a >= 0.02 and side >= 0.015 else 0.0

        if crossing(now):
            m1 = now[y0 - h:y1 + h, x0:x1]  # on ink of the 1st document (a logo in colour here, grey there): printed
            if old is None or (m1 & old[y0 - h:y1 + h, x0:x1]).sum() <= 0.8 * max(1, m1.sum()):
                out[keys[k]] = why
                continue
        # grey path: the informations at fixed places only; the totals move up and down with the number of
        # articles (a longer table where the 1st document had blank paper is not a stamp; they have the sums check)
        side = crossing(new_dark) if new_dark is not None and not k.startswith("tot.") else 0.0
        if side:  # a page straightened from a tilt sits a few pixels off the 1st document here: the 1st document's
            # line (label, rules) is matched on this page within 30 px, and the new ink is measured at that place.
            # A misplacement goes; a stamp stays (it is not on the 1st document, and it does not drive the match).
            pad = 30
            ya, yb, xa, xb = max(0, y0 - h - pad), min(H, y1 + h + pad), max(0, x0 - pad), min(W, x1 + pad)
            tmpl = raw_old[y0 - h:y1 + h, x0:x1].astype(np.float32)
            img = (dark | now)[ya:yb, xa:xb].astype(np.float32)
            if tmpl.sum() > 0 and img.shape[0] > tmpl.shape[0] and img.shape[1] > tmpl.shape[1]:
                _, _, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(img, tmpl, cv2.TM_CCORR_NORMED))
                cur = img[by:by + tmpl.shape[0], bx:bx + tmpl.shape[1]] > 0
                nd = cur & ~cv2.dilate(tmpl.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
                th = tmpl.shape[0]
                a2 = float(nd[h:th - h].mean())
                # only a band that was blank on the 1st document (rows packed one under the other, like totals,
                # have the next row's changing amount there, not a stamp)
                bands = [nd[sl].mean() for sl in (slice(0, h), slice(th - h, th)) if tmpl[sl].mean() < 0.006]
                s2 = float(np.mean(bands)) if bands else 0.0
                side = s2 if a2 >= 0.02 and s2 >= 0.015 else 0.0
                if not bands and a2 >= 0.03:  # lines packed with no blank space around (MF, RC, phone one under
                    side = -a2  # the other): much new ink on the line itself; only the AI's stamp next to it decides
        if side:
            maybe[keys[k]] = (x0 / W, (y0 - h) / H, x1 / W, (y1 + h) / H, side)
    if maybe:
        try:
            seen = stamp_boxes(reader, page) if reader is not None else []
        except Exception:  # noqa: BLE001
            seen = []
        m = 0.05  # the AI's boxes are rough: a stamp near the value counts
        for key, (a0, b0, a1, b1, side) in maybe.items():
            near = any(min(a1, s[2] + m) > max(a0, s[0] - m) and min(b1, s[3] + m) > max(b0, s[1] - m) for s in seen)
            # strong crossing ink (stamps 2-20 %, handwriting 0-0.1 %) on a page where the AI sees stamps at all:
            # its box may be elsewhere or it may count one stamp less (tools/probe_stamps.py: 47/50)
            if near or (side > 0 and ((seen and side >= 0.03) or side >= 0.04)):
                out[key] = why
    return out


def match_table(page: Image.Image, box, boxes=None):
    """On this page, the ruled box of a table the model learnt at `box` (fractions): same left / right edges, top
    near the learnt top (its height may differ: more or fewer rows). None: not found (the learnt box is used)."""
    W, H = page.size
    boxes = boxes if boxes is not None else find_boxes(page)
    bx = (box[0] * W, box[1] * H, box[2] * W, box[3] * H)
    near = [b for b in boxes if abs(b[0] - bx[0]) < 0.03 * W and abs(b[2] - bx[2]) < 0.03 * W
            and abs(b[1] - bx[1]) < 0.06 * H]
    return min(near, key=lambda b: abs(b[1] - bx[1])) if near else None


def read_rows(reader, crop, columns) -> list:
    """The rows of a table with known columns. Broken rows (wrong number of cells) or none at all: read once more with
    the stricter instruction, keep the better answer (more good rows)."""
    rows = parse_lines(ask_table(reader, crop, max_new_tokens=900, max_side=1400), columns)
    good = lambda rs: sum(1 for r in rs if not r.get("_bad"))  # noqa: E731
    if rows and good(rows) == len(rows):
        return rows
    try:
        again = reader._ask(crop, TABLE_RETRY_PROMPT, max_new_tokens=900, max_side=1400, keep_lines=True,
                            repeat_penalty=1.1)
    except TypeError:
        again = reader._ask(crop, TABLE_RETRY_PROMPT, max_new_tokens=900, max_side=1400, keep_lines=True)
    rows2 = parse_lines(EMPTY_RUN.sub("|", again), columns)
    return rows2 if good(rows2) > good(rows) else rows


def read_tables(reader, page: Image.Image, model: dict) -> dict:
    """{table key: [rows]} for the other tables of the model (stage 2: several tables on one page)."""
    out = {}
    tabs = [t for t in model.get("tables", []) if not t.get("hidden")]
    if not tabs:
        return out
    W, H = page.size
    boxes = find_boxes(page)
    for t in tabs:
        b = match_table(page, t["box"], boxes)
        if b is None:
            b = (int(t["box"][0] * W), int(t["box"][1] * H), int(t["box"][2] * W), int(t["box"][3] * H))
        crop = page.crop((max(0, b[0] - 8), max(0, b[1] - 8), min(W, b[2] + 8), min(H, b[3] + 8)))
        cols = [c for c in t["columns"] if not c.get("hidden")]
        out[t["key"]] = read_rows(reader, crop, t["columns"])
        if len(cols) != len(t["columns"]):
            keep = {c["key"] for c in cols}
            out[t["key"]] = [{k: v for k, v in r.items() if k in keep or k == "_bad"} for r in out[t["key"]]]
    return out


# ------------------------------------------------------------------ one invoice on several pages
def read_more_page(reader, image: Image.Image, model: dict, want: list) -> dict:
    """A page after the first one: its articles and its totals, and the header fields still missing (want).
    The page is not aligned on the example (page 2 does not look like page 1): its own ruled table is used."""
    W, H = image.size
    named = [f for f in want if not f.get("box")]
    raw_h, raw_l, raw_t = "{}", "", ""
    if model.get("kind") == "form":
        if named:
            keys = "\n".join(f'- "{f["key"]}": {f["label"]}' for f in named)
            raw_h = reader._ask(image, FORM_PROMPT.format(keys=keys), max_new_tokens=max(500, 45 * len(named)), max_side=1600)
        return {"header": parse_header(raw_h, named), "lines": [], "totals": {}, "raw": {"header": raw_h}}
    reg = regions(image, model)
    if not reg["found"]:  # no ruled table: the articles go on from the top of the page
        reg["lines"] = (0, 0, W, max(reg["lines"][3], int(0.5 * H)))
    if named and reg["header"][3] - reg["header"][1] > 0.06 * H:
        keys = "\n".join(f'- "{f["key"]}": {f["label"]}' for f in named)
        raw_h = reader._ask(image.crop(reg["header"]), HEADER_PROMPT.format(keys=keys), max_new_tokens=300, max_side=1400)
    pos_cols = [c for c in model["columns"] if not c.get("box")]
    raw_l = reader._ask(image.crop(reg["lines"]), TABLE_PROMPT, max_new_tokens=900, max_side=1400, keep_lines=True)
    raw_t = ask_totals(reader, image.crop(reg["totals"]), max_new_tokens=200)
    lines = parse_lines(raw_l, pos_cols)
    for c in model["columns"]:
        if c.get("box"):
            t = reg["lines"]
            vals = column_values(read_area(reader, image, [c["box"][0], t[1] / H, c["box"][1], t[3] / H], lines=True), c)
            for i, ln in enumerate(lines):
                ln[c["key"]] = vals[i] if i < len(vals) else ""
    return {"header": parse_header(raw_h, named), "lines": lines, "totals": parse_totals(raw_t, model["totals"]),
            "raw": {"header": raw_h, "lines": raw_l, "totals": raw_t}}


def merge_pages(parts: list, model: dict) -> dict:
    """One invoice from its pages: header of page 1 (an empty field taken from a later page), the articles of every
    page one after the other, each total from the LAST page that shows it (page 1 may only carry a sub-total)."""
    first = parts[0]
    header = dict(first["header"])
    for p in parts[1:]:
        for k, v in p["header"].items():
            if v and not header.get(k):
                header[k] = v
    lines = [ln for p in parts for ln in p["lines"]]
    totals = {}
    for p in parts:
        for k, v in p["totals"].items():
            if v not in ("", None):
                totals[k] = v
    for t in model.get("totals", []):
        totals.setdefault(t["key"], "")
    inv = dict(first, header=header, lines=lines, totals=totals,
               raw={"pages": [p.get("raw", {}) for p in parts]})
    for ln in inv["lines"]:
        for k, v in ln.items():
            if isinstance(v, str):
                ln[k] = re.sub(r"\s*;\s*", " ; ", v).strip(" ;")
    repair_lines(inv, model)  # a misread amount the numbers prove (q × pu and the printed total agree)
    inv["flags"] = check(inv, model)
    return inv


def stack_pages(pages: list) -> tuple:
    """The pages one under the other (same width), for the review screen; + where each page starts (fractions)."""
    W = pages[0].width
    scaled = [p if p.width == W else p.resize((W, max(1, round(p.height * W / p.width)))) for p in pages]
    H = sum(p.height for p in scaled)
    out = Image.new("RGB", (W, H), "white")
    y, starts = 0, []
    for p in scaled:
        out.paste(p.convert("RGB"), (0, y))
        starts.append(y / H)
        y += p.height
    return out, starts


def read_document(reader, images: list, model: dict) -> dict:
    """An invoice of one page or more. Page 1 is read like a one-page invoice (aligned on the example)."""
    if len(images) == 1:
        return read_invoice(reader, images[0], model)
    t0 = time.perf_counter()
    first = read_invoice(reader, images[0], model)
    parts, shown = [first], [first.pop("page_image")]
    for img in images[1:]:
        have = {k for p in parts for k, v in p["header"].items() if v}
        want = [f for f in model["header"] if f["key"] not in have]
        parts.append(read_more_page(reader, img, model, want))
        shown.append(img)
    inv = merge_pages(parts, model)
    inv["page_image"], inv["page_starts"] = stack_pages(shown)
    inv["n_pages"] = len(images)
    inv["seconds"] = time.perf_counter() - t0
    return inv


if __name__ == "__main__":  # python invoice.py <models folder> <model id> <file> [threads]
    import sys

    from engine import LlamaReader

    models = {m["id"]: m for m in load_models(sys.argv[1])}
    m = models[sys.argv[2]]
    r = LlamaReader("qwen35", threads=int(sys.argv[4]) if len(sys.argv) > 4 else 6)
    for pg in open_pages(sys.argv[3]):
        inv = read_invoice(r, pg, m)
        inv.pop("page_image")
        print(json.dumps(inv, ensure_ascii=False, indent=1))
    r.close()
