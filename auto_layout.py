"""Automatic layout: the FIRST document of a batch becomes the modèle, the user checks it, the rest follow it.

Two kinds, chosen automatically (the user can switch):
  invoice  a page with a ruled table of articles: information zone (above the table) + articles + totals
  form     a fiche / demande / bon with no article table: only "label : value" fields, the whole page
1. propose(): straighten the first page (photos), find the table (if any) and where to cut, let Qwen list EVERY
   "label : value" it sees in the information zone, copy the articles table and the totals.
2. the window shows the cut lines (draggable), the fields (keep / remove / add / rename) and the article columns
   (keep / remove / add / rename / move), with a live preview.
3. build_model(): the checked layout becomes a normal model.json + exemple.png (saved, recognised next time), and
   the other documents are read with it by invoice.read_invoice (aligned on the first page, same fields, same columns).
"""
import json
import re
import time
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import invoice
from invoice import find_boxes, md_rows, num

A4 = (1654, 2339)  # 200 dpi
DISCOVER_PROMPT = ("Recopie toutes les informations écrites sur cette image, y compris l'écriture à la main. "
                   "Réponds uniquement avec un objet JSON. Chaque clé est le libellé recopié exactement comme il est "
                   "imprimé : mêmes mots, mêmes abréviations, mêmes majuscules, même langue (« TEL » reste « TEL », "
                   "« M.F. » reste « M.F. »). Ne traduis pas, ne complète pas, n'invente pas de libellé. Chaque valeur "
                   "est exactement ce qui est écrit à côté de son libellé. Une ligne qui a plusieurs libellés donne "
                   "plusieurs clés. Ne recopie pas les tableaux d'articles ni les logos.")
TRANSCRIBE_PROMPT = ("Recopie tout le texte de cette image, ligne par ligne, sans rien oublier, y compris l'écriture à la main. "
                     "N'utilise pas de tableau ni de |. N'ajoute rien.")
TOTAL_KEYS = [  # order matters for invoice.parse_totals: the first total whose words match a label takes it
    # what is left to pay after a deposit ("Solde à payer" 470,15 under "Total TTC" 671,15): its own total, it
    # overwrote the TTC as "à payer" (Factur-X examples, 2026-11-19)
    ("solde", "Solde à payer", ["SOLDE", "RESTEAPAYER", "RESTEDU", "RESIDUAL"]),
    ("total_ttc", "Total TTC", ["الجملي", "للدفع", "للخلاص", "TTC", "PAYER", "AMOUNTDUE", "TOTALDUE", "BALANCEDUE", "GRANDTOTAL", "INCLBTW", "INCLVAT",
                                "INCLMWST", "INCLTAX", "BRUTTO", "GESAMTBETRAG", "RECHNUNGSBETRAG", "FACTUURTOTAAL", "TOTAALBEDRAG",
                                "TOTALAMOUNT", "GROSSWORTH", "GROSSAMOUNT"]),
    ("tva", "TVA", ["TVA", "VAT", "BTW", "MWST", "USTBETRAG", "TAX", "المضافه", "القيمهالمضاف"]),
    ("timbre", "Timbre", ["TIMBRE", "الطابع"]),
    ("fodec", "FODEC", ["FODEC"]),
    ("remise", "Remise", ["REMISE"]),
    ("total_ht", "Total HT", ["دوناعتبار", "دوناحتساب", "خارجالاداء", "دونالاداء", "TOTALHT", "MONTANTHT", "HORSTAXE", "NETHT", "TOTALH", "HT", "SUBTOTAL", "SOUSTOTAL",
                              "EXCLBTW", "EXCLVAT", "EXCLTAX", "NETTO", "NETWORTH", "NETAMOUNT", "ZWISCHENSUMME", "EXCLMWST"]),
]
FORM_REGIONS = {"header": [0, 0, 1, 1], "lines": [0, 0, 1, 0.01], "totals": [0, 0, 1, 0.01]}


def norm(s):
    return invoice.key_text(s)  # Arabic letters kept (they all became "" before, 2026-11-19)


def slug(s):
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().translate(invoice.AR_FOLD)
    return re.sub(r"[^a-z0-9\u0621-\u064a]+", "_", s).strip("_")  # an Arabic title keeps its letters as its key


# ------------------------------------------------------------------ page
def skew_angle(page: Image.Image) -> float:
    """Degrees to turn a scanned page (positive = counter-clockwise) so its lines are level, 0 when already level.
    Long printed lines (Hough) give the angle exactly; a page without lines: the angle where the text rows are sharpest.
    A scan tilted 0.7 degree broke every long-line test (table not found, 2026-11-19)."""
    g = np.array(page.convert("L"))
    W = g.shape[1]
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    seg = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, W // 12), 1)))
    lines = cv2.HoughLinesP(seg, 1, np.pi / 1800, 200, minLineLength=int(W * 0.3), maxLineGap=40)
    if lines is not None:
        ang = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in np.array(lines).reshape(-1, 4)]
        ang = [a for a in ang if abs(a) <= 5]
        if ang:
            return float(np.median(ang))
    k = 1200 / max(g.shape)
    s = cv2.resize(bw, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    s = (s > 127).astype(np.uint8) * 255
    # only marks the size of letters: a stamp's thick frame, its barcode bars, a signature, a logo are much taller
    # than a letter and, turned, they made a level page look tilted (owner 2026-11-21: dense stamps on forms)
    n, lab, st, _ = cv2.connectedComponentsWithStats(s, connectivity=8)
    hs = st[1:, cv2.CC_STAT_HEIGHT][st[1:, cv2.CC_STAT_AREA] >= 4]
    if len(hs) > 50:
        mh = float(np.median(hs))
        big = (st[:, cv2.CC_STAT_HEIGHT] > 2.2 * mh) | (st[:, cv2.CC_STAT_WIDTH] > 12 * mh)
        big[0] = False
        s = np.where(big[lab], 0, s).astype(np.uint8)
    h, w = s.shape
    d = int(np.hypot(h, w)) + 2  # turned inside a square: a big angle does not cut the text off
    pad = cv2.copyMakeBorder(s, (d - h) // 2, d - h - (d - h) // 2, (d - w) // 2, d - w - (d - w) // 2, cv2.BORDER_CONSTANT, 0)

    def sharp(a):  # the text rows are sharpest when they are level
        r = cv2.warpAffine(pad, cv2.getRotationMatrix2D((d / 2, d / 2), -a, 1), (d, d), flags=cv2.INTER_NEAREST)
        p = r.sum(1).astype(np.float64)
        return float(((p[1:] - p[:-1]) ** 2).sum())

    # owner 2026-11-21: sheets put crooked in the scanner, up to 30° to the right or the left: the whole range, by
    # degree, then by tenth of a degree around the best
    coarse = max(np.arange(-45, 45.01, 1.0), key=sharp)
    # a real tilt makes the rows much sharper once levelled (x4 and more measured, 7° to 30°); the letters of a
    # stamp printed crooked on a level page only a little (x1.2): such a page stays as it is
    if abs(coarse) > 3 and sharp(coarse) < 2 * sharp(0):
        return 0.0
    # sharp(a) levels the rows when the picture is turned by -a: the page must be turned by -a too (the old ±3°
    # search returned +a and doubled the tilt of pages without long lines)
    return -float(max(np.arange(coarse - 1, coarse + 1.01, 0.1), key=sharp))


def deskew(page: Image.Image) -> Image.Image:
    a = skew_angle(page)
    if abs(a) < 0.15 or abs(a) > 45:
        return page
    if abs(a) <= 5:
        return page.rotate(a, resample=Image.BICUBIC, fillcolor=(255, 255, 255))
    # a big angle: turned on a bigger sheet (nothing cut), then the white margins around the writing cut away
    big = page.convert("RGB").rotate(a, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255))
    ink = np.where(np.asarray(big.convert("L")) < 200)
    if not len(ink[0]):
        return big
    m = 40
    return big.crop((max(0, int(ink[1].min()) - m), max(0, int(ink[0].min()) - m),
                     min(big.width, int(ink[1].max()) + m), min(big.height, int(ink[0].max()) + m)))


def straighten(img: Image.Image) -> Image.Image:
    """A phone photo: find the sheet (biggest bright quadrilateral) and flatten it to an A4 page; then a scan tilted by
    a degree or two is turned level (deskew). Else unchanged."""
    return deskew(_flatten(img))


def _flatten(img: Image.Image) -> Image.Image:
    g = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    k = 1000 / max(g.shape)
    small = cv2.GaussianBlur(cv2.resize(g, None, fx=k, fy=k), (7, 7), 0)
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    cnts, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return img.convert("RGB")
    c = max(cnts, key=cv2.contourArea)
    approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    if len(approx) != 4 or cv2.contourArea(approx) < 0.2 * small.size:
        return img.convert("RGB")
    if cv2.contourArea(approx) >= 0.9 * small.size:  # the paper fills the image: a scan, not a photo (deskew turns it).
        return img.convert("RGB")  # A coloured band at the top was taken for the sheet edge and warped the page (2026-11-19)
    pts = approx.reshape(4, 2).astype(np.float32) / k
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    q = np.float32([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]])
    w = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2
    h = (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
    ratio = min(w, h) / max(w, h)
    if 0.6 <= ratio <= 0.8:  # a sheet of paper (A4 / letter): the A4 page
        size = A4 if h >= w else A4[::-1]
    else:  # a narrow till receipt or a wide slip keeps its own shape, long side = A4 height (2026-11-19)
        big = A4[1]
        size = (int(big * w / h), big) if h >= w else (big, int(big * h / w))
    M = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [size[0], 0], [size[0], size[1]], [0, size[1]]]))
    out = cv2.warpPerspective(np.array(img.convert("RGB")), M, size, flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    return Image.fromarray(out)


def info_boxes(page: Image.Image, y_end: int, most=4):
    """Ruled boxes inside the information zone (above the articles table), biggest first, at most `most`."""
    W, H = page.size
    out = []
    for b in find_boxes(page):
        w, h = b[2] - b[0], b[3] - b[1]
        if b[3] <= y_end + 12 and h > 0.025 * H and w > 0.15 * W and w * h < 0.5 * W * max(y_end, 1):
            if not any(b[0] >= o[0] - 4 and b[1] >= o[1] - 4 and b[2] <= o[2] + 4 and b[3] <= o[3] + 4 for o in out):
                out.append(b)
    return sorted(sorted(out, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))[:most], key=lambda b: (b[1], b[0]))


def footer_boxes(page: Image.Image, y0: int, most=5):
    """Ruled boxes under the totals (amount to pay, taxes, payment slip), biggest first, at most `most`."""
    W, H = page.size
    out = []
    for b in find_boxes(page):
        w, h = b[2] - b[0], b[3] - b[1]
        if b[1] >= y0 - 12 and 0.02 * H < h < 0.3 * H and w > 0.12 * W and not invoice.is_grid(page, b):
            if not any(b[0] >= o[0] - 4 and b[1] >= o[1] - 4 and b[2] <= o[2] + 4 and b[3] <= o[3] + 4 for o in out):
                out.append(b)
    return sorted(sorted(out, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))[:most], key=lambda b: (b[1], b[0]))


def detect_cuts(page: Image.Image):
    """[top of the articles, bottom of the articles, bottom of the totals] as page fractions, or None (no ruled table)."""
    W, H = page.size
    boxes = find_boxes(page)
    table = invoice.table_box(page, boxes, W, H)
    if table is None:
        return invoice.rule_cuts(page)
    table = invoice.grow_table(table, boxes, W, H, page)  # titles in one box, rows in the next one (or the box above)
    below = [b for b in boxes if b[1] > table[3] - 4 and b[3] - b[1] > 0.035 * H
             and not invoice.another_table(page, b, table)]  # a second table is not the totals box
    totals = below[0] if below else None
    if totals is not None:  # side by side under the table (tax table left, totals right): the totals box is the one
        row = [b for b in below if abs(b[1] - totals[1]) < 0.02 * H]  # nearest the table's right edge (Factur-X, 2026-11-19)
        totals = min(row, key=lambda b: abs(b[2] - table[2]))
    y1, y2 = max(0, table[1] - 8) / H, min(H, table[3] + 8) / H
    y3 = min(H, totals[3] + 12) / H if totals else min(1.0, y2 + 0.25)
    return [round(y1, 4), round(y2, 4), round(min(1.0, max(y3, y2 + 0.03)), 4)]


def bands(cuts):
    y1, y2, y3 = cuts
    return {"header": [0, 0, 1, y1], "lines": [0, y1, 1, y2], "totals": [0, y2, 1, y3], "footer": [0, y3, 1, 1]}


FOOTER_MIN = 0.08  # the zone under the totals is read only when it is at least 8 % of the page high
FOOTER_INK = 0.3  # ... and holds printed text: % of dark pixels (empty zones measured 0.0 %, STEG 4.5 %, Guérison 2.9 %)


def ink_pct(page: Image.Image, box) -> float:
    """% of dark pixels in box (page fractions): 0 for an empty zone."""
    W, H = page.size
    g = np.array(page.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H))).convert("L"))
    return float((g < 140).mean()) * 100 if g.size else 0.0


def seen_in(value, text) -> bool:
    """The value is really written in the zone: found in the word-for-word copy (letters, or its digits)."""
    v, t = norm(value or ""), norm(text or "")
    if not v:
        return False
    if v in t:
        return True
    d = re.sub(r"\D", "", str(value))
    return len(d) >= 3 and d in re.sub(r"\D", "", text or "")


def keyed_prompt(fields):
    # a code learnt on the first document: its look helps the model take the right one when two codes are near
    # ("FACTURE N° F-2026/1014" and "MF : 1593847R/A/M/000"), owner 2026-11-19
    keys = "\n".join(invoice.field_line(f) for f in fields)
    return invoice.HEADER_PROMPT.format(keys=keys)


def read_bands(reader, page, cuts, kind, fields=None, whole_header=False) -> dict:
    """Qwen reads the zones. fields=None: list every field it sees (discovery); else read exactly these fields."""
    W, H = page.size
    crop = lambda b: page.crop((int(b[0] * W), int(b[1] * H), int(b[2] * W), int(b[3] * H)))  # noqa: E731
    small = kind == "invoice" and bands(cuts)["header"][3] < 0.15  # cut too high (Saeco: the line under the logo)
    small = small or whole_header  # no table found: the fixed cut at 32 % lost a receipt's date and number (2026-11-19)
    info = page if (kind == "form" or small) else crop(bands(cuts)["header"])
    side, tok = (1600, 1100) if kind == "form" else (1400, 450)  # form 600 -> 1100: a 2-part Cerfa was cut (2026-11-19)
    if whole_header and kind == "invoice":
        tok = 900  # the whole page has more to write: 450 tokens cut the answer
    below = [f for f in (fields or []) if f.get("zone") == "footer"]
    anywhere = [f for f in (fields or []) if f.get("zone") == "page"]
    top = [f for f in (fields or []) if f.get("zone") not in ("footer", "page", "ticks")]
    if anywhere:  # added by the whole-page AI check: read on the whole page
        raw_page = reader._ask(page, keyed_prompt(anywhere), max_new_tokens=400, max_side=1600, keep_lines=True)
    prompt = keyed_prompt(top) if fields else DISCOVER_PROMPT
    raw = {"header": reader._ask(info, prompt, max_new_tokens=tok, max_side=side, keep_lines=True) if (top or not fields) else "{}",
           "header_mode": "keyed" if fields else "discover", "lines": "", "totals": ""}
    if anywhere:
        raw["page_fields"] = raw_page
    if (kind == "invoice" and 1 - bands(cuts)["footer"][1] >= FOOTER_MIN and (below or not fields)
            and ink_pct(page, bands(cuts)["footer"]) >= FOOTER_INK):  # an empty zone made the model invent a client
        # what is printed under the totals (amount to pay, taxes, due date, payment slip): never left unread
        foot = crop(bands(cuts)["footer"])
        raw["footer"] = reader._ask(foot, keyed_prompt(below) if below else DISCOVER_PROMPT, max_new_tokens=450,
                                    max_side=1400, keep_lines=True)
        if not fields:  # the word-for-word copy: what the model "finds" down there must really be written
            raw["footer_text"] = reader._ask(foot, TRANSCRIBE_PROMPT, max_new_tokens=500, max_side=1400, keep_lines=True)
        if not fields:  # each ruled box down there read alone: a small picture is read completely ("Montant à payer")
            raw["footer_boxes"] = []
            y0 = int(bands(cuts)["footer"][1] * H)
            for b in footer_boxes(page, y0):
                pad = (max(0, b[0] - 10), max(0, b[1] - 10), min(W, b[2] + 10), min(H, b[3] + 10))
                raw["footer_boxes"].append(reader._ask(page.crop(pad), DISCOVER_PROMPT, max_new_tokens=300, max_side=900,
                                                       keep_lines=True))
    if not fields:
        # layer 1: the JSON list sometimes skips lines: a plain copy of the text catches the forgotten "label : value"
        raw["transcript"] = reader._ask(info, TRANSCRIBE_PROMPT, max_new_tokens=900 if kind == "form" else 450, max_side=side,
                                        keep_lines=True)
        # layer 2: each ruled box of the information zone read alone: a small picture with few things is read completely
        y_end = H if kind == "form" else int(bands(cuts)["header"][3] * H)
        raw["boxes"] = []
        for b in info_boxes(page, y_end):
            pad = (max(0, b[0] - 10), max(0, b[1] - 10), min(W, b[2] + 10), min(H, b[3] + 10))
            raw["boxes"].append({"box": [pad[0] / W, pad[1] / H, pad[2] / W, pad[3] / H],
                                 "json": reader._ask(page.crop(pad), DISCOVER_PROMPT, max_new_tokens=300, max_side=900, keep_lines=True)})
    if kind == "invoice":
        b = bands(cuts)
        raw["lines"] = invoice.ask_table(reader, crop(b["lines"]), max_new_tokens=1000, max_side=1400)
        tz = invoice.totals_zone(page, int(b["totals"][1] * H), int(b["totals"][3] * H))  # only the totals box (big invoice)
        raw["totals"] = invoice.ask_totals(reader, page.crop(tz))
    return raw


# ------------------------------------------------------------------ the whole page read by the AI (check button)
WHOLE_PAGE_PROMPT = """Analyse ce document (facture ou formulaire). Trouve TOUS les blocs de la page, de haut en bas.
Réponds seulement en JSON, sans commentaire :
{"type": "facture" ou "formulaire",
 "blocs": [
   {"genre": "champs", "titre": "...", "valeurs": {"libellé": "valeur", ...}},
   {"genre": "tableau", "titre": "...", "colonnes": ["...", ...], "lignes": [["...", ...], ...]}
 ]}
Recopie les valeurs exactement. Mets TOUTES les lignes de chaque tableau."""


def whole_page_missing(text, fields, raw, tables):
    """What the AI sees on the whole page that FormScan did not take: ([(name, value)], [(table title, rows)])."""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        blocs = json.loads(m.group(0)).get("blocs", []) if m else []
    except json.JSONDecodeError:
        return [], []
    known = {norm(f.get("value") or "") for f in fields} - {""}
    taken = norm(" ".join([raw.get("lines", ""), raw.get("totals", "")] + [t.get("raw", "") for t in tables]))
    miss_f, miss_t, seen = [], [], set()
    for b in blocs:
        if b.get("genre") == "tableau":
            rows = [r for r in b.get("lignes", []) if isinstance(r, list) and any(str(c).strip() for c in r)]
            cells = [norm(c) for r in rows[:3] for c in r if len(norm(c)) >= 3]
            if rows and cells and sum(c in taken for c in cells) < len(cells) / 2:
                miss_t.append((str(b.get("titre") or "Tableau"), len(rows)))
            continue
        for k, v in (b.get("valeurs") or {}).items():
            if isinstance(v, (dict, list)):
                continue
            nv = norm(v)
            if (len(nv) < 2 or nv in seen or known_value(nv, known) or near_value(nv, known) or nv in taken
                    or norm(k) == "LIBELLE"):
                continue
            seen.add(nv)
            miss_f.append((str(k).strip(" :"), str(v).strip()))
    return miss_f, miss_t


# ------------------------------------------------------------------ other tables of the page (stage 2)
TABLE_TITLE_PROMPT = ("Recopie le titre écrit sur cette image (quelques mots). S'il n'y a pas de titre, réponds : aucun.")


def table_like(rows, columns) -> bool:
    """Rows of a real table: 2 rows or more, 2 columns or more, and one column holding numbers on every row
    (a grid of "label | value" boxes on a form is not a table)."""
    if len(rows) < 1 or len(columns) < 2:
        return False
    for c in columns:
        vals = [r.get(c["key"], "") for r in rows if not r.get("_bad")]
        if vals and all(v and not invoice.wordy(v) for v in vals):
            return True
    return False


def other_tables(reader, page: Image.Image, skip=(), kind="invoice") -> list:
    """Every ruled table of the page except the boxes in `skip` (the articles table, the totals): read, named from
    the words printed just above it, columns found from its titles. [{key, title, box (fractions), columns, raw}]"""
    W, H = page.size
    out, used = [], set()
    every = find_boxes(page)
    for b in every:
        if (b[2] - b[0]) < 0.35 * W or (b[3] - b[1]) < 0.028 * H:  # a 1-row tax / payment table is 3 % high (was 5 %)
            continue
        if any(min(b[2], s[2]) - max(b[0], s[0]) > 0 and min(b[3], s[3]) - max(b[1], s[1]) > 0.01 * H for s in skip):
            continue  # overlaps the articles table or the totals (a box starting in the 8-px margin of the table zone
            # does not: the Factur-X tax table, 2026-11-19)
        if not invoice.is_grid(page, b):
            continue
        crop = page.crop((max(0, b[0] - 8), max(0, b[1] - 8), min(W, b[2] + 8), min(H, b[3] + 8)))
        raw = invoice.ask_table(reader, crop, max_new_tokens=900, max_side=1400)
        cols = columns_from_raw(raw, titles_row=True)
        rows = invoice.parse_lines(raw, cols)
        if not table_like(rows, cols):
            continue
        title = ""
        # the strip just above, never higher than the box above it (its last row is not this table's title)
        roof = max([x[3] for x in every if x[3] <= b[1] - 2 and min(x[2], b[2]) - max(x[0], b[0]) > 0] + [0])
        above = (b[0], max(0, b[1] - int(0.045 * H), roof + 4), b[2], b[1] - 2)
        if above[3] - above[1] > 10 and ink_pct(page, [above[0] / W, above[1] / H, above[2] / W, above[3] / H]) > 0.3:
            strip = page.crop(above)
            g = np.array(strip.convert("L")) < 140
            ys, xs = np.where(g)
            if xs.size:  # only the written words: a wide white strip made the model answer "no title"
                strip = strip.crop((max(0, xs.min() - 12), max(0, ys.min() - 8), min(strip.width, xs.max() + 12),
                                    min(strip.height, ys.max() + 8)))
            got = reader._ask(strip, invoice.AREA_PROMPT, max_new_tokens=30, max_side=900, keep_lines=True)
            lines = [x.strip(" .:*#|") for x in got.splitlines() if x.strip(" .:*#|")]
            title = lines[-1] if lines else ""
            title = "" if len(title) > 60 else title
        title = title or f"Tableau {len(out) + 2}"
        key = slug(title)[:30] or f"tableau_{len(out) + 2}"
        while key in used:
            key += "_"
        used.add(key)
        out.append({"key": key, "title": title, "box": [b[0] / W, b[1] / H, b[2] / W, b[3] / H], "columns": cols,
                    "raw": raw, "n_rows": len(rows)})
    return out


# ------------------------------------------------------------------ fields (information zone)
def field_type(name):
    n = norm(name)
    if "DATE" in n or "NAISSANCE" in n or n.startswith("NELE") or n == "LE":
        return "date"
    if any(w in n for w in ("TEL", "PHONE", "GSM", "MOBILE", "FAX", "PORTABLE")):
        return "tel"
    if any(w in n for w in ("MONTANT", "SOMME", "TOTAL", "PRIX")):
        return "num"
    return "text"


def std_key(name):
    """numero / date / client: the keys the review list and the Excel 'Lignes' sheet use."""
    n = norm(name)
    if "FACTURE" in n and "DATE" not in n or n in ("N", "NO", "NUMERO", "NUM"):
        return "numero"
    if n in ("DATE", "DATEFACTURE", "DATEDEFACTURE", "LE"):
        return "date"
    if n in ("CLIENT", "NOMDUCLIENT", "CLIENTNOM", "DESTINATAIRE"):
        return "client"
    return None


COMB = re.compile(r"^\s*[\w]{1,3}(?:\s*[,|]\s*[\w]{1,3}){3,}\s*$")


def comb_value(value):
    """A value written one letter per box, read with the box lines as commas or bars ("A,B,1,2,3,C,D", "1|2|0|5"):
    the letters joined (2026-11-19, Cerfa). A real list ("Arabe, Français") has longer words and is left alone."""
    v = str(value)
    return re.sub(r"\s*[,|]\s*", "", v) if COMB.match(v) and not re.search(r"\d,\d{3}\b", v) else value


def make_field(name, value, used, kind):
    name = re.sub(r"\s+", " ", str(name)).strip(" :-_*")
    name = re.sub(r"^\.+|\s*\.{2,}$", "", name).strip(" :-_*")  # dotted leaders go, a printed abbreviation dot stays (« Matr. »)
    value = comb_value(value) if value is not None else value
    if value and len(invoice._fold(name)) >= 2:  # « TEL 71 234 567 » for TEL: its own printed name copied in front
        sv0 = str(value).strip()  # of the value (a stamp beside it made the AI copy the whole line): the value alone
        w = invoice._drop_prefix(sv0, re.sub(r"\s*\(\d+\)$", "", name))
        if w and w != sv0 and re.search(r"[\s:.\-]$", sv0[:len(sv0) - len(w)]) and re.search(r"\d", w.split()[0]):
            value = w
    k = std_key(name) if kind == "invoice" else None
    if not k or k in used:
        k = slug(name)[:30] or "champ"
        base, i = k, 2
        while k in used:
            k, i = f"{base}_{i}", i + 1
    used.add(k)
    dup = re.fullmatch(r"(.+) \((\d)\)", name)  # the same label printed twice (supplier and client): say which one
    label = (f"la valeur écrite à côté de la {dup.group(2)}e mention « {dup.group(1)} » (de haut en bas)" if dup
             else f"la valeur écrite à côté de « {name} »")
    if k == "numero" and value:  # « Facture FB-6076 », « N° 2026364 »: the number alone (its look is learnt from it)
        value = re.sub(r"^(?:facture|bon de livraison|bl|devis|avoir|commande)?\s*(?:n°|nº|n °|no\.?|num[ée]ro)?\s*[:.]?\s*"
                       r"(?=[A-Za-z0-9][\w/\-.]*\d)", "", str(value).strip(), flags=re.I) or value
    typ = field_type(dup.group(1) if dup else name)
    if typ == "num" and value and invoice.wordy(str(value)):  # "Somme : Deux mille … 510millimes" (in words)
        typ = "text"
    sv = str(value or "").strip()  # the value printed on the 1st document decides, not a word of the name:
    if sv and typ == "date" and not re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", sv):
        typ = "text"  # « Lieu de naissance : Sfax », « le 12 mars 2026 »
    if sv and typ == "tel" and len(re.sub(r"\D", "", sv)) < 6:
        typ = "text"
    return {"key": k, "name": name, "label": label, "type": typ, "value": None if value is None else str(value).strip()}


NUM_RE = re.compile(r"\b([^\W\d_][\w.'’]*(?:\s+[^\W\d_][\w.'’]*)?)?\s*(N°|Nº|n°|N °|No\.?|num[ée]ro|Num[ée]ro)"
                    r"\s*[:.]?\s*([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)")
DATE_RE = re.compile(r"(?:^|\b)(le|du|date(?:\s+de\s+\w+)?|en date du)\s*[:.]?\s*(\d{1,2}[/.-]\d{1,2}[/.-](?:19|20)\d\d"
                     r"|\d{1,2}(?:er)?\s+[^\W\d_]{3,10}\.?\s+(?:19|20)\d\d)", re.I)  # « le 17 janvier 2026 »


def split_line(line):
    """A line written without ':' that still holds a label and a value: 'FACTURE N° 2026238', 'Le 22/03/2026',
    'Facture n° FC-9518 du 09/03/2026'. [(label, value)]"""
    out = []
    # the label is written as printed (« FACT. N° », « LE », « Date de facture »): the key (numero / date) says what it is
    m = NUM_RE.search(line)
    if m:
        out.append((line[m.start(1) if m.group(1) else m.start(2):m.end(2)].strip(), m.group(3).rstrip(".,")))
    else:  # 'Facture FA-670/26': the number right after the word, without N°
        m = re.search(r"\b(Facture|FACTURE|Devis|DEVIS|Avoir|AVOIR)\s+(?!du\b|de\b|des\b)([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)", line)
        if m:
            out.append((m.group(1), m.group(2).rstrip(".,")))
    d = DATE_RE.search(line)
    if d and len(line.split()) <= 8:  # a short line: in a sentence ('né le 12/03/1985') it is not "the date"
        out.append((d.group(1), d.group(2)))
    return out


# a printed label inside a value: 1 to 4 words of letters (no digits), then « : » and a value
_PAIR = re.compile(r"^\s*([^\W\d_][^:\d]{0,38}?)\s*:\s*(\S.*)$", re.S)
_PAIR_SEP = re.compile(r"\s*[—–|•·;]\s*|\s+-\s+|\s{3,}|\s*/\s+(?=[^\W\d_][^:\d]{0,38}:)")


def printed_pairs(value):
    """« MF : 1234567A/M/000 — Tél : 71 000 000 » -> [("", ""), ("MF", "1234567A/M/000"), ("Tél", "71 000 000")]:
    the labels PRINTED inside a value. First item: the text before the first label ("" if none). [] = no label inside."""
    if not isinstance(value, str) or ":" not in value:
        return []
    parts = [p for p in _PAIR_SEP.split(value.strip()) if p and p.strip()]
    head, pairs = [], []
    for p in parts:
        m = _PAIR.match(p)
        if m and len(m.group(1).split()) <= 4 and not re.match(r"^(https?|www)$", m.group(1).strip(), re.I):
            pairs.append((m.group(1).strip(" .-"), m.group(2).strip()))
        elif pairs:
            lab, val = pairs[-1]
            pairs[-1] = (lab, f"{val} {p.strip()}")  # « Adresse : 12 rue X — Sfax »: the rest of the same value
        else:
            head.append(p.strip())
    return [(" ".join(head), "")] + pairs if pairs else []


def printed_label(value, text, others=()):
    """The label printed just before value on the page (« MF : 1234567A/M/000 » -> « MF »), from the word-for-word copy;
    None when the value has no « label : » in front of it."""
    v = str(value or "").strip()
    if len(norm(v)) < 2 or not text:
        return None
    for line in str(text).splitlines():
        i = line.lower().find(v.lower())
        if i <= 0:
            continue
        bi = re.search(r"(?:^|[—–|•·;]\s*)([^\W\d_][^:\d—–|•·;/]{0,40}?\s/\s[^:\d—–|•·;/]{1,40}?)\s*:\s*$", line[:i])
        if bi and len(bi.group(1).split("/")[0].split()) <= 4:  # one label in two languages
            return bi.group(1).strip(" -—–")
        seg = _PAIR_SEP.split(line[:i])[-1]
        m = re.search(r"([^\W\d_][^:\d]{0,60}?)\s*:\s*$", seg)
        if m and len(m.group(1).split()) <= 8:
            return m.group(1).strip(" -—–")
        # printed without « : » (« TEL 71 234 567 », « Client   Pharmacie X »): the words starting the line, no digit;
        # after another information's value on the same line (« Fait à Gabès le 05/08/2026 » -> « le »)
        head = line[:i]
        for o in others:
            o = str(o or "").strip()
            j = head.lower().rfind(o.lower()) if len(norm(o)) >= 3 else -1
            if j >= 0 and head[j + len(o):].strip():  # (printed words right before the value are its label, even when
                head = head[j + len(o):]               # the AI also listed them: « Je soussigné(e) Karim Jaziri »)
        m = re.fullmatch(r"\s*([^\W\d_][^\d:,—–|•·;]{0,30}?)\s+", head)
        if m and len(m.group(1).split()) <= 4:
            return m.group(1).strip(" -")
    return None


def words_before(value, text, others=()):
    """A value inside a sentence (« né le 16/05/1989 à Béja », « Fait à Béja, le 26/10/2026 »): the words printed just
    before it, after the previous punctuation or the previous information (at most 4 words, no digit)."""
    v = str(value or "").strip()
    if len(norm(v)) < 2 or not text:
        return None
    for line in str(text).splitlines():
        i = line.lower().find(v.lower())
        if i <= 0:
            continue
        head = line[:i]
        for o in others:
            o = str(o or "").strip()
            j = head.lower().rfind(o.lower()) if len(norm(o)) >= 3 else -1
            if j >= 0:
                head = head[j + len(o):]
        head = re.split(r"[,;:«»]|\.(?=\s)", head)[-1]
        words = head.split()[-4:]
        lab = " ".join(words).strip(" -—–")
        if lab and re.search(r"[^\W\d_]", lab) and not re.search(r"\d", lab):
            return lab
        return None
    return None


LEFT_RE = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|(?<![\w/])\d[\d ]{3,}\d(?![\w/])")


def leftovers(fields, text, kind):
    """Dates and numbers the AI copied word for word but left out of its list (owner 2026-11-20: « the AI has to take
    everything it sees »): added, named by the words printed just before them (« Fait à Béja, le 26/10/2026 » -> « le »)."""
    vals = [f.get("value") or "" for f in fields if len(str(f.get("value") or "").split()) < 8]  # a whole paragraph
    used, names = {f["key"] for f in fields}, {norm(f["name"]) for f in fields}          # hides nothing
    for m in LEFT_RE.finditer(str(text or "")):
        v = m.group(0).strip()
        if len(norm(v)) < 4 or any(norm(v) in norm(x) for x in vals if x):
            continue
        lab = printed_label(v, text, vals) or words_before(v, text, vals)
        if not lab or norm(lab) in names:
            continue
        fields.append(make_field(lab, v, used, kind))
        vals.append(v)
        names.add(norm(lab))
    return fields


def repeated_values(fields, text, kind):
    """The same value printed again under other words (born in Sfax, « Fait à Sfax, le … »; one phone for home and
    work): each place with its own printed words is its own information."""
    vals = [f.get("value") or "" for f in fields]
    used, names = {f["key"] for f in fields}, {norm(base_name(f["name"])) for f in fields}
    for f in list(fields):
        v = str(f.get("value") or "").strip()
        if len(norm(v)) < 3 or f.get("box") or f.get("choices"):
            continue
        for line in str(text or "").splitlines():
            if v.lower() not in line.lower():
                continue
            others = [x for x in vals if norm(x) != norm(v)]
            lab = printed_label(v, line, others)
            if not lab:  # words in a sentence: short and not the end of another sentence (« claire. MARTIN »)
                lab = words_before(v, line, others)
                lab = lab if lab and len(lab.split()) <= 3 and not lab.endswith(".") else None
            if lab and norm(base_name(f["name"])).endswith(norm(lab)):
                continue  # its own place (« Fait à Nabeul, le » -> « le »): not a second information
            if lab and norm(lab) not in names and len(lab.split()) <= 6:
                fields.append(make_field(lab, v, used, kind))
                names.add(norm(lab))
    return fields


def blanks_from_copies(fields, text_a, text_b, kind):
    """The blanks filled inside sentences (« dans le cadre de une inscription universitaire »): one copy alone cannot
    tell a filled word from a printed one, two copies can: the words that change between them are written by hand
    or by the user. Each new one is named by the words printed just before it."""
    import difflib
    a, b = re.findall(r"\S+", str(text_a or "")), re.findall(r"\S+", str(text_b or ""))
    if not a or not b:
        return fields
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if sm.ratio() < 0.6:  # the 2nd document is another kind of page: nothing to compare
        return fields
    vals = [f.get("value") or "" for f in fields if len(str(f.get("value") or "").split()) < 8]  # a whole paragraph
    used, names = {f["key"] for f in fields}, {norm(f["name"]) for f in fields}          # hides nothing
    spans = []  # changed parts; two of them around ONE same word are one value (« 43 Rue | de | la Liberté »),
    for op, i1, i2, j1, j2 in sm.get_opcodes():  # unless one is a date or a number (« 13/10/1970 | à | Gabès »)
        if op != "replace":
            continue
        if spans:
            p1, p2, q1, q2 = spans[-1]
            plain = lambda t: not LEFT_RE.fullmatch(" ".join(t).strip(" ,.;:"))  # noqa: E731
            if i1 - p2 == 1 and j1 - q2 == 1 and not re.search(r"[,.;:]$", a[p2 - 1]) and not re.search(r"[,.;:]$", a[p2])                     and plain(a[p1:p2]) and plain(a[i1:i2]):
                spans[-1] = (p1, i2, q1, j2)
                continue
        spans.append((i1, i2, j1, j2))
    for i1, i2, j1, j2 in spans:
        if i2 - i1 > 8:
            continue
        sa, sb = " ".join(a[i1:i2]).strip(" ,.;:"), " ".join(b[j1:j2]).strip(" ,.;:")
        na, nb = norm(sa), norm(sb)
        if len(na) < 2 or len(nb) < 2 or difflib.SequenceMatcher(None, na, nb).ratio() >= 0.8:
            continue  # the same printed word read a little differently
        if any(na in norm(x) or norm(x) in na for x in vals if len(norm(x)) >= 2):
            continue  # already an information
        line = next((x for x in str(text_a).splitlines() if sa.lower() in x.lower()), "")
        if len(line.split()) < 5 or ":" in line:
            continue  # only blanks inside sentences (a value running onto the next line is not a new information)
        lab = printed_label(sa, text_a, vals) or words_before(sa, text_a, vals)
        if not lab or norm(lab) in names:
            continue
        fields.append(make_field(lab, sa, used, kind))
        vals.append(sa)
        names.add(norm(lab))
    return fields


def sentence_labels(fields, text):
    """A value inside a sentence is read on the next documents with its sentence, the values hidden (« la valeur écrite
    après « le » dans la phrase « Fait à …, le … » »): « le » or « à » alone is too vague for the AI."""
    vals = sorted({str(f.get("value") or "").strip() for f in fields if len(norm(f.get("value") or "")) >= 2}, key=len, reverse=True)
    for f in fields:
        v, name = str(f.get("value") or "").strip(), base_name(f["name"])
        if len(norm(v)) < 2 or f.get("no_label") or f.get("box"):
            continue
        line = next((x.strip() for x in str(text or "").splitlines() if v.lower() in x.lower()), "")
        if len(line.split()) < 5 or ":" in line[:line.lower().find(v.lower())]:
            continue  # « label : value » lines keep their label
        i = line.lower().find(v.lower())
        if norm(name) not in norm(line[max(0, i - 60):i]):
            continue
        ctx = line[:i] + "⟦?⟧" + line[i + len(v):]  # its own blank marked [?], the other values hidden
        for x in vals:
            ctx = re.sub(re.escape(x), "…", ctx, flags=re.I)
        k = ctx.find("⟦?⟧")
        ctx = ctx[max(0, k - 70):k + 50].replace("⟦?⟧", "…").strip()
        f["label"] = f"la valeur écrite après « {name} » dans la phrase « {ctx} »"
    flat = re.sub(r"\s+", " ", str(text or "")).lower()  # asked in the order of the page: the small AI follows it
    where = lambda f: flat.find(re.sub(r"\s+", " ", str(f.get("value") or "")).lower()) % (len(flat) + 1)  # noqa: E731
    return sorted(fields, key=lambda f: (f.get("box") is not None, where(f) if f.get("value") else len(flat) + 1))


def unlabeled(name, value, text, fields=()) -> bool:
    """True: the value is printed without any label naming it (no « label : » before it, and the field's name is not
    on its line): a company name, a title, « Le 19/09/2026 ». False when unsure (the value is not in the copy)."""
    v = str(value or "").strip()
    if len(norm(v)) < 3 or not text or label_above(v, text, fields) or             printed_label(v, text, [f.get("value") for f in fields if norm(f.get("value") or "") != norm(v)]):
        return False
    base = norm(re.sub(r"\s*\(\d+\)$", "", str(name)))
    lines = str(text).splitlines()
    for i, line in enumerate(lines):
        if v.lower() in line.lower():  # its name on its line, or alone on the line above (« Facturé à : » / name)
            above = norm(lines[i - 1]) if i else ""
            return not (base and (base in norm(line) or (above and base == above)))
    return False


def as_label(name):
    """« numero_mf » -> « Numero mf », « entreprise » -> « Entreprise »: a made-up key written like a label."""
    n = str(name).replace("_", " ").strip()
    return n[:1].upper() + n[1:] if n and n == n.lower() else n


NO_LABEL = "Sans libellé"


def page_spelling(name, text):
    """The name as it is written on the page (« Tel client » -> « TÉL. CLIENT », « Votre ref » -> « VOTRE RÉF. »):
    the same letters (case, accents, dots and spaces ignored) found as whole words in the word-for-word copy."""
    want = norm(re.sub(r"\s*\(\d+\)$", "", str(name)))
    t = str(text or "")
    if len(want) < 2 or not t:
        return None
    letters, where = [], []
    for i, ch in enumerate(t):
        c = norm(ch)
        for x in c:
            letters.append(x)
            where.append(i)
    flat = "".join(letters)
    start = flat.find(want)
    while start >= 0:
        a, b = where[start], where[start + len(want) - 1]
        if (a == 0 or not t[a - 1].isalnum()) and (b + 1 >= len(t) or not t[b + 1].isalnum()):
            got = t[a:b + 1].strip()
            if b + 1 < len(t) and t[b + 1] == "." and len(got) <= 12:  # « RÉF. », « M.F. »: the printed dot
                got += "."
            return got
        start = flat.find(want, start + 1)
    return None


def honest_names(fields, used, kind):
    """A field printed without a label keeps no invented name (« Adresse », « Nom »): « Sans libellé », « Sans libellé (2) »…
    (the AI's guess stays only as the hint used to find it). The number and the date are found from printed words
    (« N° », « Le », « du ») and keep their names."""
    out, n = [], 0
    for f in fields:
        if not f.get("no_label") or f.get("key") in ("numero", "date"):
            out.append(f)
            continue
        n += 1
        g = make_field(NO_LABEL if n == 1 else f"{NO_LABEL} ({n})", f.get("value"), used, kind)
        for k in ("zone", "shape", "no_label", "label"):
            if f.get(k):
                g[k] = f[k]
        out.append(g)
    # the same label printed twice (« MF » of the supplier and « Mf » / « M.F » of the client): « MF », « MF (2) »,
    # so that each one is read at its own mention, top to bottom
    first, res = {}, []
    for f in out:
        b = norm(re.sub(r"\s*\(\d+\)$", "", f["name"]))
        if f.get("no_label") or f.get("zone") == "ticks" or f.get("choices") or f.get("box") or not b:
            res.append(f)
            continue
        if b not in first:
            first[b] = [re.sub(r"\s*\(\d+\)$", "", f["name"]), 1]
            res.append(f)
            continue
        first[b][1] += 1
        if first[b][1] == 2:  # the first one says « the 1st mention » too: two keys asking the same words read the same
            j = next((i for i, x in enumerate(res) if x.get("name") == first[b][0]), None)
            if j is not None:
                res[j] = dict(res[j], label=f"la valeur écrite à côté de la 1re mention « {first[b][0]} » (de haut en bas)")
        g = make_field(f"{first[b][0]} ({first[b][1]})", f.get("value"), used, kind)
        used.discard(f["key"])
        for k in ("zone", "shape"):
            if f.get(k):
                g[k] = f[k]
        res.append(g)
    return res


def text_rows(img, max_rows=30):
    """The printed text lines of a zone, from the ink alone (no AI): [(y0, y1)], top to bottom."""
    g = np.asarray(img.convert("L"))
    ink = (g < 150).sum(axis=1)
    on = ink > max(3, g.shape[1] * 0.004)
    rows, y = [], 0
    while y < len(on):
        if on[y]:
            y0 = y
            while y < len(on) and (on[y] or (y + 6 < len(on) and on[y:y + 7].any())):
                y += 1
            if 12 <= y - y0 <= 140:
                rows.append((max(0, y0 - 6), min(len(on), y + 6)))
        y += 1
    return rows if len(rows) <= max_rows else []


def check_label_spelling(reader, zone, fields, raw_json=""):
    """The small AI misreads a word of a label now and then (« Fracture N° » for « Facture N° » on the whole page,
    « Matiel » for « Matériel », « Affection » for « Affectation » on a line alone): no single reading is always right.
    The spellings of a label VOTE: the page copy (the current name), the AI's own list (its JSON key for that value) and
    the line read alone in 4 ways (cut to its ink or with a margin, at 2 sizes) — the extra readings only for a line
    where the sources disagree. Only spellings a few letters apart with the same words count; a tie keeps the name."""
    import difflib
    from collections import Counter
    todo = [f for f in fields if f.get("value") and not f.get("no_label") and not f.get("box") and not f.get("choices")
            and len(norm(f.get("value") or "")) >= 2]
    rows = text_rows(zone)
    if not todo or not rows:
        return fields
    W = zone.size[0]
    keys = {}  # the AI's own JSON key for each value
    m = re.search(r"\{.*\}", raw_json or "", re.S)
    if m:
        for k, v in re.findall(r'"([^"\n]+)"\s*:\s*"([^"\n]*)"', m.group(0)):
            keys.setdefault(norm(v), k)

    def cut(c, pad):  # the line cut to its ink (pad 12) or with a margin around it
        d = np.asarray(c.convert("L")) < 150
        xs = np.where(d.any(axis=0))[0]
        return c.crop((max(0, xs[0] - pad), 0, min(c.size[0], xs[-1] + pad), c.size[1])) if len(xs) else c

    def similar(lab, name):
        return lab and len(lab.split()) == len(name.split()) and difflib.SequenceMatcher(None, norm(lab), norm(name)).ratio() >= 0.8

    calib, disputes = [], []  # (printed label, measured width) agreed by every source; labels to decide
    for y0, y1 in rows:
        strip = zone.crop((0, y0, W, y1))
        first = reader._ask(cut(strip, 12), TRANSCRIBE_PROMPT, max_new_tokens=80, max_side=1400, keep_lines=True)
        mine = [f for f in todo if str(f["value"]).lower() in first.lower()]
        if not mine:
            continue
        width = label_width(strip)
        readings = [first]
        for f in mine:
            v, name = str(f["value"]), base_name(f["name"])
            others = [x.get("value") for x in fields if x is not f]
            lab = printed_label(v, first, others)
            key = keys.get(norm(v), "")
            if not (similar(lab, name) and norm(lab) != norm(name)) and not (similar(key, name) and norm(key) != norm(name)):
                if width and page_labels(first)[:1] and norm(page_labels(first)[0]) == norm(name):
                    calib.append((name, width))  # every source agrees: a measure of this font
                continue
            if len(readings) == 1:
                readings += [reader._ask(cut(strip, p), TRANSCRIBE_PROMPT, max_new_tokens=80, max_side=s, keep_lines=True)
                             for p, s in ((12, 1100), (160, 1400), (160, 1100))]
            votes = Counter({name: 1})
            if similar(key, name):
                votes[key] += 1
            for rd in readings:
                lb = printed_label(v, rd, others) if v.lower() in rd.lower() else None
                if similar(lb, name):
                    votes[lb] += 1
            first_lab = page_labels(first)[:1]
            disputes.append((f, name, votes, width if first_lab and similar(first_lab[0], name) else None))
    for f, name, votes, width in disputes:
        best = None
        if width and len(calib) >= 2:  # the printed width decides: « Matériel : » and « Matiel : » are not as long
            guess = {c: w for c in votes if (w := text_width(c, calib))}
            if len(guess) >= 2:
                ranked = sorted(guess, key=lambda c: abs(guess[c] - width))
                d0, d1 = abs(guess[ranked[0]] - width), abs(guess[ranked[1]] - width)
                if d0 < 0.6 * d1:
                    best = ranked[0]
        if best is None:  # no measure: the readings vote (a tie keeps the name)
            (b, n), *rest = votes.most_common() + [(None, 0)]
            if b and n > (rest[0][1] if rest else 0) and n > votes[name]:
                best = b
        if __import__("os").environ.get("DEBUG_VOTE"):
            print("VOTE", name, dict(votes), "width", width, "calib", calib[:4], "->", best, flush=True)
        if best and norm(best) != norm(name) and not any(norm(base_name(x["name"])) == norm(best) for x in fields if x is not f):
            f["name"] = f["name"].replace(name, best, 1)
            f["label"] = f["label"].replace(f"« {name} »", f"« {best} »")
    return fields


def cell_labels(reader, page, fields, max_cells=40):
    """Values found without a label (« Sans libellé ») inside a ruled cell of a form: the cell is read alone; when its
    first line is a short printed text before the value (« Ville | Kairouan »), that text is the label."""
    cells = ruled_cells(page)
    if not cells or len(cells) > max_cells:
        return fields
    W, H = page.size
    names = {norm(base_name(f["name"])) for f in fields if not f.get("no_label")}
    todo = [f for f in fields if f.get("no_label") and len(norm(f.get("value") or "")) >= 3
            and not any(norm(f["value"]) in n for n in names)]  # (a piece of a printed label is not a value)
    used = {f["key"] for f in fields}
    for box in cells:
        if not todo:
            break
        x0, y0, x1, y1 = (int(v / 1000 * (W if i % 2 == 0 else H)) for i, v in enumerate(box))
        if x1 - x0 < 20 or y1 - y0 < 20:
            continue
        text = reader._ask(page.crop((x0, y0, x1, y1)), TRANSCRIBE_PROMPT, max_new_tokens=60, max_side=900, keep_lines=True)
        parts = [p.strip(" |:*") for p in re.split(r"\n|\|", text) if p.strip(" |:*")]
        for f in list(todo):
            v = norm(f["value"])
            hit = next((i for i, p in enumerate(parts) if v and (v in norm(p) or norm(p) in v and len(norm(p)) >= 3)), None)
            if not hit:  # (hit 0: the value is the first line, no label above it)
                continue
            lab = parts[0]
            if re.search(r"\d", lab) or not 1 <= len(lab.split()) <= 4 or norm(lab) in names:
                continue
            g = make_field(lab, f["value"], used, "form")
            for k in ("zone", "shape"):
                if f.get(k):
                    g[k] = f[k]
            fields[fields.index(f)] = g
            names.add(norm(lab))
            todo.remove(f)
    return fields


def label_width(strip):
    """Width in pixels from the start of the printed line to its first « : » (two small dots one above the other),
    None when the line has no colon."""
    g = np.asarray(strip.convert("L"))
    bw = (g < 150).astype(np.uint8)
    xs = np.where(bw.any(axis=0))[0]
    if not len(xs):
        return None
    n, _, st, cen = cv2.connectedComponentsWithStats(bw, 8)
    h = strip.size[1]
    small = [i for i in range(1, n) if st[i, 2] <= 0.25 * h and st[i, 3] <= 0.25 * h and st[i, 4] >= 3]
    xs_colon = [min(st[i, 0], st[j, 0]) for i in small for j in small if j > i
                and abs(cen[i][0] - cen[j][0]) <= max(2, 0.06 * h) and abs(cen[i][1] - cen[j][1]) >= 0.18 * h
                and abs(st[i, 2] - st[j, 2]) <= 3]
    return int(min(xs_colon) - xs[0]) if xs_colon else None


def text_width(label, calib):
    """The width « label : » should take on this page: its width in a reference font, scaled by the labels of the same
    page every reading agrees on (same printing)."""
    try:
        from PIL import ImageFont
        f = ImageFont.truetype("arial.ttf", 100)
    except OSError:
        return None
    scale = [w / f.getlength(f"{t} :") for t, w in calib if f.getlength(f"{t} :") > 0]
    return f.getlength(f"{label} :") * float(np.median(scale)) if scale else None


def page_labels(text):
    """Every whole « label : » printed on the page (one line may hold several: « MF : … — Tél : … »)."""
    out = []
    for line in str(text or "").splitlines():
        for part in _PAIR_SEP.split(line):
            m = re.match(r"\s*([^\W\d_][^:\d]{0,60}?)\s*:", part)
            if m:
                out.append(m.group(1))
    return out


def printed_fields(fields, text, kind, raws=()):
    """The last pass on the fields found on a first document (see the rules above: printed names, printed values)."""
    keep_as_is = lambda f: f.get("zone") == "ticks" or f.get("choices") or f.get("box")  # noqa: E731
    used = {f["key"] for f in fields if keep_as_is(f)}
    out = []

    def add(f, name, value):
        g = make_field(name, value, used, kind)
        for k in ("zone", "shape"):
            if f.get(k):
                g[k] = f[k]
        if unlabeled(g["name"], value, text, fields):
            wb = words_before(value, text, [x.get("value") for x in fields if norm(x.get("value") or "") != norm(value or "")])                 if kind == "form" else None
            if wb and not any(norm(x["name"]) == norm(wb) for x in out):  # a form in sentences: the words printed
                h = make_field(wb, value, used, kind)                           # before the value name it (« né le »)
                g = dict(g, key=h["key"], name=h["name"], label=h["label"])
            else:
                g["no_label"] = True
        if not any(norm(x["name"]) == norm(g["name"]) and norm(x.get("value") or "") == norm(g.get("value") or "")
                   for x in out):
            out.append(g)

    for f in fields:
        if keep_as_is(f):
            out.append(f)
            continue
        v = f.get("value") or ""
        after = re.fullmatch(r"(.*?[\w.])\s+\(([^\W\d_][^()\d:]{1,25})\)", str(v))  # (« soussigné(e) » is no label)
        if after and re.search(re.escape(str(v)), str(text)):  # « 98 929 974 (Tél.) »: its label printed AFTER it
            add(f, after.group(2).strip(), after.group(1).strip())
            continue
        pp = printed_pairs(v)
        if pp:
            (head, _), pairs = pp[0], pp[1:]
            if head:
                add(f, printed_label(head, text) or as_label(f["name"]), head)
            for lab, val in pairs:
                add(f, f["name"] if norm(lab) == norm(f["name"]) else lab, val)
            continue
        top = next((x for x in str(text).splitlines() if norm(x)), "")
        if norm(f["name"]) == norm(top) and norm(v) and norm(v) not in norm(top):
            # the first line of the page (a title, a company name) is a heading, never the label of the line under it
            add(f, NO_LABEL, f["name"])
            sp = split_line(v) if isinstance(v, str) else []
            if len(sp) == 1 and norm(sp[0][1]) != norm(v):  # « LAMBDA MÉDICAL » : « Facture FB-6076 »
                add(f, sp[0][0], sp[0][1])
            else:
                add(dict(f, no_label=True), NO_LABEL, v)
            continue
        sp = split_line(v) if isinstance(v, str) else []
        if sp and norm(sp[0][1]) != norm(v) and not any(norm(lab) == norm(f["name"]) for lab, _ in sp):
            # « OMEGA DISTRIBUTION » : « Facture FA-501/26 », « FACTURE » : « N° F17606 · Date 05-12-2026 »: the value
            # has its own printed label(s); the key is a text of the page by itself, or nothing
            if any(norm(x) == norm(f["name"]) for x in str(text).splitlines()):
                add(f, NO_LABEL, f["name"])
            for lab, val in sp:
                add(f, lab, val)
            continue
        lab = printed_label(v, text, [x.get("value") for x in fields if x is not f])
        if lab and norm(lab) != norm(f["name"]) and re.search(r"(?<!\w)" + re.escape(base_name(f["name"])) + r"\s*[:.]?\s*"
                                                             + re.escape(str(v)), str(text), re.I):
            lab = f["name"]  # « Tél. domicile : 25 811 936 », « Tél. travail : 25 811 936 »: both printed, both kept
        clash = lab and any(norm(x["name"]) == norm(lab) and norm(x.get("value") or "") != norm(v)
                            and not printed_pairs(x.get("value") or "") for x in fields if x is not f) or             any(norm(x["name"]) == norm(lab) and norm(x.get("value") or "") != norm(v) for x in out) or             (lab and sum(norm(x) == norm(lab) for x in page_labels(text)) >= 2)  # whole labels: « Tél. client » ≠ « Client »
        # (a label printed twice, « MF » of the supplier and of the client: it does not say which one, the AI's
        # precise name « MF client » is kept)
        if lab and norm(lab) != norm(f["name"]) and not clash:  # same printed label and value: one information
            add(f, lab, v)
        elif as_label(f["name"]) != f["name"]:
            add(f, as_label(f["name"]), v)
        else:
            used.add(f["key"])
            if unlabeled(f["name"], v, text, fields):
                wb = words_before(v, text, [x.get("value") for x in fields if x is not f]) if kind == "form" else None
                if wb and norm(wb) != norm(f["name"]) and not any(norm(x["name"]) == norm(wb) for x in out):
                    used.discard(f["key"])  # a form in sentences: the printed words before the value name it
                    add(f, wb, v)
                    continue
                f = dict(f, no_label=True)
            out.append(f)
    if kind == "invoice":
        cells = set()
        for raw in raws:
            for ln in (raw or "").splitlines():
                for c in re.split(r"\||\s:\s|:\s", ln):
                    n = norm(c)
                    if len(n) >= 2 and not set(n) <= set("-_"):
                        cells.add(n)
        if cells:
            small = lambda v: len(norm(v)) < 2 or num(v) is not None  # noqa: E731

            def cell_list(v):  # « Ramette papier A4 ; Calculatrice ; Agenda 2027 »: a column of the table
                parts = [p for p in str(v).split(" ; ") if norm(p)]
                return len(parts) >= 2 and sum(norm(p) in cells or num(p) is not None for p in parts) * 2 >= len(parts)

            def header_proof(f):  # its printed name right before its value in the header copy: a header information,
                v, nm = str(f.get("value") or "").strip(), base_name(f["name"])  # even if the table text holds that
                return (len(nm) >= 3 and v and norm(nm) not in cells  # (a table row's first cell is no header name)
                        and re.search(re.escape(nm) + r"\s*[:.]?\s*" + re.escape(v), str(text), re.I))  # line too

            kept = [f for f in out if keep_as_is(f) or header_proof(f) or not (
                norm(f.get("value") or "") in cells or cell_list(f.get("value") or "")
                or (norm(f["name"]) in cells and small(f.get("value") or "")))]
            out = kept or out
    for i, f in enumerate(out):  # a name not written so on the page: the page's own spelling (« TÉL. CLIENT »)
        base = re.sub(r"\s*\(\d+\)$", "", f["name"])
        digits = re.search(r"\d", str(f.get("value") or ""))
        if keep_as_is(f) or (f.get("no_label") and not digits) or \
                re.search(r"(?<!\w)" + re.escape(base) + r"(?!\w)", str(text)):
            continue
        sp = None if f.get("no_label") else page_spelling(base, text) or label_above(f.get("value"), text, out)
        if not sp and digits:  # « Sfax, le 12 mars 2026 » named « Date » by the AI: the printed « le »
            sp = words_before(f.get("value"), text, [x.get("value") for x in out if x is not f])
            sp = sp if sp and len(sp.split()) <= 4 and not any(norm(x["name"]) == norm(sp) for x in out) else None
        if sp and sp != base:
            out[i] = dict(f, name=f["name"].replace(base, sp, 1), label=f["label"].replace(f"« {base} »", f"« {sp} »"))
            out[i].pop("no_label", None)
    if kind == "form":  # the heading of a form (« FICHE PATIENT », its subtitle): printed above every labelled
        lines = [norm(x) for x in str(text).splitlines() if norm(x)]  # information, part of the form, not data
        first_lab = min([j for f in out if not f.get("no_label") and not keep_as_is(f) and f.get("value")
                         for j, x in enumerate(lines) if norm(f["value"]) and norm(f["value"]) in x] + [len(lines)])
        heading = lambda f: f.get("no_label") and any(norm(f.get("value") or "") == x for x in lines[:first_lab])  # noqa: E731
        out = [f for f in out if not heading(f)] or out
        # and its printed captions under every labelled information (« Signature », « Signature et cachet »):
        # short words with no digit, where the signature goes, not data
        last_lab = max([j for f in out if not f.get("no_label") and not keep_as_is(f) and f.get("value")
                        for j, x in enumerate(lines) if norm(f["value"]) and norm(f["value"]) in x], default=len(lines))
        caption = lambda f: (f.get("no_label") and not re.search(r"\d", f.get("value") or "")  # noqa: E731
                             and len(str(f.get("value") or "").split()) <= 4
                             and any(norm(f.get("value") or "") == x for x in lines[last_lab + 1:]))
        out = [f for f in out if not caption(f)] or out
    # a text without label that is in fact the printed label of another information (« Je soussigné(e) »): not data
    names_now = {norm(base_name(f["name"])) for f in out if not f.get("no_label")}
    # (or a piece of one printed on 2 lines: « Nom et prénom du / demandeur » -> « Demandeur » alone is not data)
    part_of = lambda v: len(v) >= 4 and any(v in n and v != n for n in names_now)  # noqa: E731
    out = [f for f in out if not (f.get("no_label") and norm(f.get("value") or "") in names_now)
           and not (not re.search(r"\d", f.get("value") or "") and part_of(norm(f.get("value") or ""))
                    and not keep_as_is(f))] or out
    return honest_names(out, used, kind)


def label_above(value, text, fields):
    """A label printed alone on the line ABOVE its value (« N° FACTURE » / « 2026-556 », boxes with small titles):
    that line, when it is short, has no digit, and is not itself the value of another information."""
    v = norm(value or "")
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip()]
    if len(v) < 2:
        return None
    for i, line in enumerate(lines):
        if norm(line) == v and i:
            up = lines[i - 1].rstrip(" :")
            if ":" in up:  # « Client : Pharmacie X » is a label with its own value, not the label of the next line
                return None
            if up and not re.search(r"\d", up) and len(up.split()) <= 4 and i - 1 > 0 and                     not any(norm(f.get("value") or "") == norm(up) for f in fields):
                return up
    return None


PROSE_PROMPT = ("Ce document est rédigé en phrases (attestation, déclaration, certificat, contrat…). Relève chaque "
                "information propre à la personne ou au cas. Réponds uniquement avec un objet JSON : chaque clé est faite des "
                "mots du texte écrits juste avant la valeur (« né le », « demeurant à », « titulaire de la CIN n° »), "
                "chaque valeur est exactement ce qui est écrit dans le texte. N'invente aucun mot.")


def looks_prose(fields, transcript):
    """Mostly sentences (an attestation): the values are inside the text, not after printed labels."""
    long = [x for x in (transcript or "").splitlines() if len(x.split()) >= 7 and ":" not in x]
    return len(long) >= 2 and len(long) >= len(fields)


def fields_from_json(text, kind):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:  # keep every pair: the supplier and the client both have an "Adresse" and an "MF"
        if not m:  # an answer cut before its closing "}" was thrown away whole (2026-11-19)
            raise json.JSONDecodeError("cut", text or "", 0)
        pairs = json.loads(m.group(0), object_pairs_hook=lambda p: p)
    except json.JSONDecodeError:
        # a cut or broken answer: keep the pairs it has (a "\n" written inside a value is a line break, not text);
        # a string alone ("Facturé à:",) is a label for the text after it, or a text printed without label
        pairs, label = [], None
        for m in re.finditer(r'"([^"]+)"\s*:\s*"([^"]*)"|"([^"]+)"\s*(?=,|\n|\})', text or ""):
            if m.group(3) is not None:
                lone = m.group(3).strip()
                if lone.endswith(":"):
                    label = lone.rstrip(" :")
                elif lone:
                    pairs.append((label, lone) if label else (lone, lone))
                    label = None
                continue
            k, v = m.group(1), m.group(2).replace("\\n", " ")
            if label and norm(k) == norm(v):
                k, label = label, None
            elif label:  # "Facturé à:", "Boulangerie X": "Rue Y": the client under the label, then its next line
                pairs += [(label, k), (v, v)]
                label = None
                continue
            pairs.append((k, v))
    data, seen = [], {}
    for k, v in pairs:
        if isinstance(v, list) and v and isinstance(v[0], tuple):
            v = dict(v)
        seen[k] = seen.get(k, 0) + 1
        data.append((k if seen[k] == 1 else f"{k} ({seen[k]})", v))
    items = []
    for k, v in data:
        if isinstance(v, dict):
            items += [(f"{k} {k2}", v2) for k2, v2 in v.items()]
        elif isinstance(v, list):
            if any(isinstance(x, (list, dict, tuple)) for x in v):
                continue  # a list of rows (« tableau_désignations »: [{…}, {…}]) is a table, not an information
            items.append((k, " ; ".join(str(x) for x in v)))
        else:
            items.append((k, v))
    used, out = set(), []
    for k, v in items:
        if norm(k) == norm(v) or (isinstance(v, str) and len(norm(v)) > 6 and norm(v) in norm(k)):
            # the model wrote the whole line as "line": "line": the label and the value may still be inside it
            lab, sep, val = str(k).partition(":")
            if sep and lab.strip() and val.strip() and len(lab) <= 40:  # 'Client : Clinique Essalem'
                out.append(make_field(lab, val.strip(), used, kind))
            else:
                sp = split_line(str(k))
                for lab, val in sp:
                    out.append(make_field(lab, val, used, kind))
                if not sp and len(norm(k)) >= 3:  # a text printed without label (a name, an address): kept as is
                    g = make_field(NO_LABEL, str(k).strip(), used, kind)
                    g["no_label"] = True
                    out.append(g)
            continue
        if str(k).strip(" :.-_*") and str(v).strip():
            pp = printed_pairs(str(v))
            if pp:  # the value holds its own printed labels: the fields are those labels, as written on the page
                (head, _), pairs = pp[0], pp[1:]
                if head:
                    out.append(make_field(k, head, used, kind))
                for lab, val in pairs:
                    lab = k if norm(lab) == norm(k) else lab  # « Client » : « Client : X » -> Client = X
                    if not any(norm(f["name"]) == norm(lab) and norm(f.get("value") or "") == norm(val) for f in out):
                        out.append(make_field(lab, val, used, kind))
                continue
            if any(norm(f["name"]) == norm(str(k)) and norm(f.get("value") or "") == norm(str(v)) for f in out):
                continue  # the same label and value twice (also given alone by the AI)
            sp = split_line(str(v))
            if len(sp) >= 2 and not any(norm(lab) == norm(k) for lab, _ in sp):
                # « FACTURE » : « N° F17606 · Date 05-12-2026 »: several printed labels in the value -> those fields;
                # the key is a text of the page by itself
                g = make_field(NO_LABEL, str(k).strip(), used, kind)
                g["no_label"] = True
                out.append(g)
                out += [make_field(lab, val, used, kind) for lab, val in sp]
                continue
            out.append(make_field(k, v, used, kind))
    return out


# ------------------------------------------------------------------ forms in boxes, filled by hand
_ITEM_RE = re.compile(r'\{[^{}]*?"bbox_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\][^{}]*?"text"\s*:\s*"([^"]*)"'
                      r'|\{[^{}]*?"text"\s*:\s*"([^"]*)"[^{}]*?"bbox_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]')


def text_boxes(text):
    """The model sometimes answers with every text of the page and where it is ({"bbox_2d": [...], "text": ...}),
    without saying which text is the label of which value. [(x1, y1, x2, y2, text)] in 0..1000 of the page."""
    out = []
    for m in _ITEM_RE.finditer(text or ""):
        if m.group(1) is not None:
            x1, y1, x2, y2, t = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)
        else:
            t, x1, y1, x2, y2 = m.group(6), int(m.group(7)), int(m.group(8)), int(m.group(9)), int(m.group(10))
        if t.strip() and x2 > x1 and y2 > y1:
            out.append((x1, y1, x2, y2, t.strip()))
    return out


def ruled_cells(page):
    """The boxes drawn on the page (cells of a form), [(x1, y1, x2, y2)] in 0..1000."""
    g = cv2.cvtColor(np.array(page.convert("RGB")), cv2.COLOR_RGB2GRAY)
    H, W = g.shape
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    # a page scanned a bit crooked: thicken the strokes first, so a slanted line stays one long line
    h = cv2.morphologyEx(cv2.dilate(bw, np.ones((7, 1), np.uint8)), cv2.MORPH_OPEN,
                         cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, W // 12), 1)))
    v = cv2.morphologyEx(cv2.dilate(bw, np.ones((1, 7), np.uint8)), cv2.MORPH_OPEN,
                         cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, H // 40))))
    grid = cv2.dilate(h | v, np.ones((5, 5), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(255 - grid, connectivity=4)
    cells = []
    for i in range(1, n):
        x, y, w, hh, area = stats[i]
        if x <= 2 or y <= 2 or x + w >= W - 2 or y + hh >= H - 2:  # the page around the boxes
            continue
        if w < 0.08 * W or hh < 0.025 * H or w * hh > 0.5 * W * H or area < 0.6 * w * hh:
            continue
        cells.append((x * 1000 / W, y * 1000 / H, (x + w) * 1000 / W, (y + hh) * 1000 / H))
    return cells


def fields_from_cells(items, cells, kind):
    """A form made of boxes, each with a small printed label in its corner, filled by hand. Each text goes to the box
    that holds its middle; a text written across a line (an address on 2 lines going into the next box) goes to the
    box that has no other value. In each box: the label is the small text at the top, the rest is the value."""
    def cell_of(x, y):
        for k, (a, b, c, d) in enumerate(cells):
            if a <= x <= c and b <= y <= d:
                return k
        return None

    home = {}
    for i, (x1, y1, x2, y2, t) in enumerate(items):
        home[i] = cell_of((x1 + x2) / 2, (y1 + y2) / 2)
    # who is a label: the small text at the top of its box
    def label_of(k):
        a, b, c, d = cells[k]
        cand = [i for i, h in home.items() if h == k and items[i][1] - b < 0.45 * (d - b)
                and len(re.findall(r"\d", items[i][4])) <= 2 and len(items[i][4]) <= 40]
        return min(cand, key=lambda i: (items[i][3] - items[i][1], items[i][1], items[i][0])) if cand else None

    labels = {k: label_of(k) for k in set(home.values()) if k is not None}
    # a value written across the line between two boxes (above / below): to the box that has no other value
    for i, (x1, y1, x2, y2, t) in enumerate(items):
        k = home[i]
        if k is None or i in labels.values():
            continue
        hgt = y2 - y1
        a, b, c, d = cells[k]
        for other in (cell_of((x1 + x2) / 2, b - 0.02 * 1000), cell_of((x1 + x2) / 2, d + 0.02 * 1000)):
            if other is None or other == k:
                continue
            ob = cells[other]
            crosses = (y1 < b - 0.25 * hgt) if ob[3] <= b + 5 else (y2 > d + 0.25 * hgt)
            if not crosses:
                continue
            mine = [j for j, h in home.items() if h == k and j != i and j not in labels.values()]
            theirs = [j for j, h in home.items() if h == other and j not in labels.values()]
            if mine and theirs:
                home[i] = other if ob[3] <= b + 5 else k  # both full: a second line belongs to the line above
            elif mine and not theirs:
                home[i] = other
    def right_of(k):  # a grid: the label in one box, the value in the box on its right
        a, b, c, d = cells[k]
        return next((r for r, (a2, b2, c2, d2) in enumerate(cells)
                     if r != k and abs(a2 - c) < 15 and min(d, d2) - max(b, b2) > 0.6 * (d - b)), None)

    used, out, taken = set(), [], set()
    for k in sorted(labels, key=lambda k: (round(cells[k][1] / 20), cells[k][0])):
        li = labels[k]
        if li is None or k in taken:
            continue
        vals = sorted((j for j, h in home.items() if h == k and j != li), key=lambda j: (items[j][1], items[j][0]))
        r = right_of(k)
        if not vals and r is not None and r in labels and sum(1 for h in home.values() if h == r) == 1:
            vals = sorted((j for j, h in home.items() if h == r), key=lambda j: (items[j][1], items[j][0]))
            taken.add(r)
        value = " ".join(items[j][4] for j in vals)
        f = make_field(items[li][4], value, used, kind)
        f["label"] = f"la valeur écrite dans la case « {f['name']} » (même si l'écriture dépasse de la case)"
        if len(vals) >= 2 and items[vals[-1]][1] >= items[vals[0]][3] - 3:  # the value was written on 2 lines or more
            f["label"] = (f"la valeur écrite dans la case « {f['name']} », sur plusieurs lignes : recopie toutes les "
                          "lignes (même si l'écriture dépasse de la case)")
        out.append(f)
    return out


def fill_from_transcript(fields, text):
    """A long list of texts may be cut before its end: a field still empty takes the line under its label in the
    plain copy of the page (when that line is not another label)."""
    lines = [x.strip(" |*-#	") for x in (text or "").splitlines() if x.strip(" |*-#	")]
    names = {norm(f["name"]) for f in fields}
    for f in fields:
        if f.get("value"):
            continue
        for i, x in enumerate(lines[:-1]):
            if norm(x) == norm(f["name"]) and norm(lines[i + 1]) not in names:
                f["value"] = lines[i + 1]
                break
    return fields


def known_value(v, values):
    """v is already the value of a field (same, or one contains the other: "BL N° 321/324" and "321/324")."""
    return bool(v) and any(v == x or (len(x) >= 3 and x in v) or (len(v) >= 3 and v in x) for x in values)


def near_value(v, values, least=0.8):
    """v is almost a value already read (a stamp repeating the client's MF / phone / address, read with one or two
    characters different: "1234561AAM000" for "1234567AAM000", "VILLENEUFE" inside "ZONENORDVILLENEUVEFRANCE")."""
    import difflib

    if len(v) < 5:
        return False
    for x in values:
        if len(x) < 5:
            continue
        if len(v) <= len(x):  # the new value is (almost) a piece of a known one
            best = max(difflib.SequenceMatcher(None, v, x[i:i + len(v)]).ratio() for i in range(0, len(x) - len(v) + 1))
        else:  # longer: almost the same whole value only (an e-mail "dupont2016@…" is not the name "DUPONT SARL")
            best = difflib.SequenceMatcher(None, v, x).ratio()
        if best >= least:
            return True
    return False


def merge_ticks(fields, tick_fields, kind):
    """Tick-box questions replace what the AI wrote about them (a field named like the question or an option, or valued
    with an option's label)."""
    import difflib

    used = {f["key"] for f in fields}
    names, labels = set(), set()
    for t in tick_fields:
        names.add(norm(t["name"]))
        labels |= {norm(c["label"]) for c in t["choices"]}
    def about(f):
        n, v = norm(base_name(f["name"])), norm(f.get("value") or "")
        return any(difflib.SequenceMatcher(None, n, q).ratio() >= 0.8 for q in names) or n in labels
    kept = [f for f in fields if not about(f)]
    used = {f["key"] for f in kept}
    for t in tick_fields:
        nf = make_field(t["name"], t["value"], used, kind)
        nf.update(type="text", choices=t["choices"], zone="ticks",
                  label=f"les cases cochées pour « {t['name']} »")
        kept.append(nf)
    return kept


def merge_fields(fields, more, kind, zone=None):
    """Add the fields of `more` whose label and value are both new (zone: where they are read on the next documents)."""
    names = {norm(base_name(f["name"])) for f in fields}
    values = {norm(f.get("value") or "") for f in fields} - {""}
    used = {f["key"] for f in fields}
    for f in more:
        n, v = norm(base_name(f["name"])), norm(f.get("value") or "")
        if v and n not in names and not known_value(v, values) and not (zone == "footer" and near_value(v, values)):
            fields.append(make_field(f["name"], f["value"], used, kind) | ({"zone": zone} if zone else {}))
            names.add(n)
            values.add(v)
    return fields


def unused_lines(fields, text):
    """Layer 3: lines of the plain copy that no information uses (shown to the user, nothing is lost silently)."""
    vals = [norm(f.get("value") or "") for f in fields if not f.get("hidden")]
    vals = [v for v in vals if len(v) >= 2]
    names = {norm(base_name(f["name"])) for f in fields}
    out = []
    for line in (text or "").splitlines():
        line = line.strip(" |*#	-")
        n = norm(line)
        if len(n) < 2 or re.fullmatch(r"[|\-\s:=_.]*", line):
            continue
        lab, _, rest = line.partition(":")
        if any(v in n or n in v for v in vals) or (norm(lab) in names and not norm(rest)) or n in names:
            continue
        if line not in out:
            out.append(line)
    return out


def rtl_line(line):
    """A line holding Arabic script is copied by the AI in the right-to-left order: « 08/12/2026 : التاريخ Date : »,
    « F-2026-077 °FACTURE N فاتورة عدد » (value first, label after, « N° » turned « °… N »). Put back as
    « label : value ». Lines without Arabic script are left as they are."""
    if not re.search(r"[؀-ۿ]", line or ""):
        return line
    m = re.fullmatch(r"\s*([^:]*\d[^:]*?)\s*:\s*([^\d:]*[^\W\d_][^\d:]*?)\s*:?\s*", line)
    if m:  # « value : label(s) : »
        return f"{m.group(2).strip()} : {m.group(1).strip()}"
    m = re.fullmatch(r"\s*([^:]+?)\s*:\s*([^:]+?)\s*:\s*", line)
    if m:  # « مقهى الياسمين : Client : »: the line ends with the label's colon
        return f"{m.group(2).strip()} : {m.group(1).strip()}"
    m = re.fullmatch(r"\s*([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)\s+([^\d:]*[^\W\d_][^\d:]*)", line)
    if m:  # « F-2026-077 °FACTURE N فاتورة عدد »
        lab = re.sub(r"°\s*(\S+)\s+N\b", r"N° \1", m.group(2).strip())
        return f"{lab} : {m.group(1)}"
    return line


def merge_transcript(fields, text, kind):
    """Add the "label : value" lines of the plain copy that the JSON list forgot (same label or same value = already there)."""
    # « Ref. BC » : « Réf. BC », « Client » : « Client »: a printed LABEL taken for a value, not an information
    labels = {norm(m.group(1)) for m in re.finditer(r"(?m)^[\s|*-]*([^\W\d_][^:\d\n]{0,40}?)\s*:", text or "")}
    fields[:] = [f for f in fields if not (norm(f.get("value") or "") in labels and len(norm(f.get("value") or "")) >= 2
                                           and not (f.get("zone") == "ticks" or f.get("choices") or f.get("box")))] or fields
    names = {norm(base_name(f["name"])) for f in fields}
    values = {norm(f.get("value") or "") for f in fields} - {""}
    used = {f["key"] for f in fields}
    for line in (text or "").splitlines():
        line = rtl_line(line.strip(" |*-#	"))
        if ":" not in line:  # 'FACTURE N° 2026238', 'Le 22/03/2026'
            for lab, val in split_line(line):
                if norm(lab) not in names and not known_value(norm(val), values):
                    fields.append(make_field(lab, val, used, kind))
                    names.add(norm(lab))
                    values.add(norm(val))
            continue
        if re.fullmatch(r"[|\-\s:]*", line):
            continue
        lab, val = (x.strip(" |*") for x in line.split(":", 1))
        n, v = norm(lab), norm(val)
        if n and not v and n not in names and len(lab.split()) <= 5 and not re.search(r"\d", lab):
            fields.append(make_field(lab, "", used, kind))  # « Réf. BC : » empty on this copy, filled on the next ones
            names.add(n)
            continue
        if not n or not v or len(lab) > 40 or n in names or known_value(v, values):
            continue
        fields.append(make_field(lab, val, used, kind))
        names.add(n)
        values.add(v)
    return fields


def add_field(fields, name, kind):
    f = make_field(name, None, {x["key"] for x in fields}, kind)
    f["label"] = f"« {f['name']} »"
    f["new"] = True
    return f


def rename_field(fields, i, name):
    f = fields[i]
    f["name"] = name
    f["type"] = field_type(name) if f.get("type", "text") == "text" else f["type"]
    if f.get("new"):  # a field the user added: Qwen looks for what the user typed
        f["label"] = f"« {name} »"


# ------------------------------------------------------------------ columns (articles table)
AR_COLS = [("remise", ("التخفيض", "الخصم")), ("quantite", ("الكميه", "العدد")),
           ("pu", ("سعرالوحده", "ثمنالوحده", "السعرالفردي", "سعرالفرد")),
           ("total", ("المبلغ", "المجموع", "الثمنالجملي")), ("designation", ("البيان", "التسميه", "الوصف", "المنتوج", "المنتج", "الماده")),
           ("ref", ("المرجع", "الرمز"))]


def col_key(title):
    n = norm(title)
    if not n:
        return None
    for key, words in AR_COLS:  # Arabic column titles (2026-11-19)
        if any(w in n for w in words):
            return key
    if "REMISE" in n or "RISTOURNE" in n:
        return "remise"
    if "BRUT" in n:
        return "pu_brut"
    if n.startswith("QT") or "QUANT" in n or n in ("Q", "NB", "NOMBRE"):
        return "quantite"
    if any(w in n for w in ("DESIGN", "LIBEL", "DESCRIP", "PRODUIT")):
        return "designation"
    if any(w in n for w in ("TOTAL", "MONTANT", "VENTE", "VALEUR")) or n in ("PT", "PTHT"):
        return "total"
    c = re.sub(r"[^A-Z0-9]", "", n)  # 'P.U. HT' -> 'PUHT'
    if c.startswith("UNITE") or c in ("UNITES", "UM", "U", "CONDITIONNEMENT", "COND"):  # 'Unité' is a text, not a price
        return "unite"
    if c.startswith("PU") or c.startswith("PRIX") or "UNITAIRE" in c or "NET" in c:
        return "pu"
    if n.startswith("REF") or "CODE" in n:
        return "ref"
    if "ARTICLE" in n:
        return "designation"
    return None


def guess_types(columns, raw_lines):
    """num / int / text for each column, from the values the first invoice shows."""
    pos = [c for c in columns if not c.get("box")]  # columns chosen on the page carry their own values
    n = len(pos)
    fix = lambda r: [c for c in r if c] if (len(r) != n and len([c for c in r if c]) == n) else r  # noqa: E731 doubled |
    all_rows = [fix(r) for r in md_rows(raw_lines)]
    rows = [r for r in all_rows if sum(not invoice.wordy(c) for c in r) >= 2]  # not the titles row
    if not rows:  # a table with one number per row (a form's "Article | Quantité | Observation")
        rows = [r for r in all_rows[1:] if sum(not invoice.wordy(c) for c in r) >= 1]
    for c in columns:
        if c.get("box"):
            vals = [v for v in c.get("values", []) if v]
        else:
            i = pos.index(c)
            vals = [r[i] for r in rows if i < len(r) and r[i]]
        nums = [num(v) for v in vals if num(v) is not None and not re.search(r"[A-Za-zء-ي]{2}", v)]  # Arabic words too
        if vals and len(nums) >= 0.7 * len(vals):
            c["type"] = "int" if all(float(x).is_integer() and "," not in v for x, v in zip(nums, vals)) else "num"
        else:
            c["type"] = "text"
    return columns


def roles_from_numbers(cols, rows):
    """Titles in any language (« Qty | Unit price | Amount », « Menge | Preis | Betrag »): the quantity, unit price and
    line total are the three number columns where quantity x price = total on the rows; their printed names stay."""
    keys = {c["key"] for c in cols}
    if {"quantite", "pu", "total"} <= keys:
        return
    data = [r for r in rows if len(r) == len(cols) and sum(num(c) is not None for c in r) >= 3]
    if len(data) < 1:
        return
    n = len(cols)
    best = None
    for t in range(n):
        for a in range(n):
            for b in range(n):
                if len({a, b, t}) < 3:
                    continue
                ok = 0
                for r in data:
                    q, p, s = num(r[a]), num(r[b]), num(r[t])
                    if q is not None and p is not None and s is not None and float(q).is_integer() and s and \
                            abs(q * p - s) <= max(0.011, abs(s) * 0.001):
                        ok += 1
                if ok >= max(1, 0.7 * len(data)) and (best is None or ok > best[0]):
                    best = (ok, a, b, t)
    if not best:
        return
    for i, role in zip(best[1:], ("quantite", "pu", "total")):
        if role not in keys and cols[i]["key"] not in ("quantite", "pu", "total"):
            cols[i]["key"] = role
            keys.add(role)
    if "designation" not in keys:  # the article: the column of the longest words
        texts = [i for i in range(n) if cols[i]["key"] not in ("quantite", "pu", "total")
                 and all(num(r[i]) is None for r in data)]
        if texts:
            i = max(texts, key=lambda j: sum(len(r[j]) for r in data))
            cols[i]["key"] = "designation"


def columns_from_raw(raw_lines, titles_row=False) -> list[dict]:
    """titles_row: another table of the page (not the articles): a first row of words is its titles even when FormScan
    does not know them (« Taux | Base HT | Montant TVA »). The articles keep their guess from the numbers (the checks)."""
    rows = md_rows(raw_lines)
    titles = None
    for r in rows[:3]:
        if sum(col_key(c) is not None for c in r) >= 2 and sum(not invoice.wordy(c) for c in r) <= 1:
            titles = r
            break
    if not titles and len(rows) > 1 and len(rows[0]) >= 2 and all(c.strip() and invoice.wordy(c) for c in rows[0]) and \
            any(len(x) == len(rows[0]) and sum(num(c) is not None for c in x) >= 2 for x in rows[1:]):
        titles = rows[0]  # a first row of words in any language (« Artikel | Menge | Preis | Betrag »): the printed titles
    cols, used = [], set()
    if titles and sum(1 for t in titles if not t.strip()) >= 2 and sum(1 for t in titles if t.strip()) >= 2:
        titles = [t for t in titles if t.strip()]  # "N° BL||Article||Qté": the doubled | made empty titles
    if titles:
        for i, t in enumerate(titles):
            k = col_key(t)
            if not k or k in used:
                k = slug(t) or f"col{i + 1}"
                while k in used:
                    k += "_"
            used.add(k)
            name = re.sub(r"\s*\(\d{1,2}\)", "", t).strip()  # "Montant HT(4)": the (4) is a note number of the bill
            cols.append({"key": k, "name": name or f"Colonne {i + 1}"})
        if not titles_row:
            roles_from_numbers(cols, rows)
    else:  # no titles: one column per cell of the first article row, guessed from the content
        first = next((r for r in rows if sum(num(c) is not None for c in r) >= 2), [])
        if (not first or titles_row) and rows and len(rows[0]) >= 2 and all(c.strip() and invoice.wordy(c) for c in rows[0]) \
                and any(len(r) == len(rows[0]) for r in rows[1:]):
            # a table with titles we do not know ("Nom et prénom | Lien | Année de naissance") and at most one number per
            # row: its first row of words is the titles (it was dropped, 0 columns, 2026-11-19)
            for i, t in enumerate(rows[0]):
                k = slug(t) or f"col{i + 1}"
                while k in used:
                    k += "_"
                used.add(k)
                cols.append({"key": k, "name": t.strip()})
            return guess_types(cols, raw_lines)
        for i, c in enumerate(first):
            cols.append({"key": f"col{i + 1}", "name": f"Colonne {i + 1}"})
        texts = [i for i, c in enumerate(first) if num(c) is None and c]
        if texts:
            i = max(texts, key=lambda j: len(first[j]))
            cols[i].update(key="designation", name="Désignation")
        nums = [i for i, c in enumerate(first) if num(c) is not None]
        if len(nums) >= 3:
            cols[nums[-1]].update(key="total", name="Total")
            done = False
            for a in nums[:-1]:
                for b in nums[:-1]:
                    if not done and a != b and float(num(first[a])).is_integer() and abs(num(first[a]) * num(first[b]) - num(first[nums[-1]])) < 0.01:
                        cols[a].update(key="quantite", name="Quantité")
                        cols[b].update(key="pu", name="P.U.")
                        done = True
    return guess_types(cols, raw_lines)


def rename(columns, i, name):
    """Rename column i; its key follows the name when that makes a known column (so the checks use it)."""
    c = columns[i]
    c["name"] = name
    k = col_key(name)
    if k and k != c["key"] and k not in {x["key"] for x in columns}:
        c["key"] = k


def new_column(columns):
    n = 1
    while f"col{n}" in {c["key"] for c in columns}:
        n += 1
    return {"key": f"col{n}", "name": "Nouvelle colonne", "type": "text"}


# ------------------------------------------------------------------ totals and model
def totals_from_raw(raw_totals):
    rows = md_rows(raw_totals)
    labels = [r[0] for r in rows if r] + (rows[0] if rows else []) + [lab for lab, _ in invoice.text_pairs(raw_totals)]
    found = []
    for key, name, words in TOTAL_KEYS:
        bad = invoice.TOTAL_NOT.get(key, ())
        hit = [x for x in labels if any(w in norm(x) for w in words) and not any(b in norm(x) for b in bad)]
        if hit:
            shown = re.sub(r"\s+", " ", str(hit[0])).strip(" :*").strip()
            found.append({"key": key, "name": shown if 2 <= len(shown) <= 40 and not re.search(r"\d", re.sub(r"\d+(?:[.,]\d+)?\s*%", "", shown)) else name,
                          "match": words})
    if not any(t["key"] == "total_ttc" for t in found) and any(re.sub(r"[^A-Z]", "", norm(x)) in invoice.PLAIN_TOTAL for x in labels):
        found.append({"key": "total_ttc", "name": "Total TTC", "match": ["TTC", "PAYER"]})  # a plain "Total"
    # any other "label : amount" line is kept under its own written label (another language, a fee...): the page
    # decides what totals exist, nothing is forced into the known names and nothing is dropped
    pairs = [(r[0], r[-1]) for r in rows if len([c for c in r if c]) >= 2] + invoice.text_pairs(raw_totals)
    keys = {t["key"] for t in found}
    for lab, val in pairs:
        n = norm(lab)
        if len(re.sub(r"[^A-Zء-ي]", "", n)) < 3 or not re.search(r"[0-9]", str(val)) or re.search(r"[0-9]", re.sub(r"[0-9]+\s*%", "", lab)):
            continue
        if any(any(w in n for w in words) for _, _, words in TOTAL_KEYS) or re.sub(r"[^A-Z]", "", n) in invoice.PLAIN_TOTAL:
            continue
        key = "t_" + slug(lab)[:30]
        if key not in keys:
            keys.add(key)
            found.append({"key": key, "name": lab.strip(" :*").strip(), "match": [n]})
    order = ["total_ht", "remise", "fodec", "tva", "timbre", "total_ttc", "solde"]
    return sorted(found, key=lambda t: order.index(t["key"]) if t["key"] in order else 99)


def totals_by_numbers(totals, raw_totals):
    """Totals whose printed names say nothing known (« Sub-banana », « Final scream », any language): their roles come
    from the numbers (owner 2026-11-20, no word list): the amount equal to the sum of all the others is the total to pay,
    the biggest of the others is the total before tax, an amount « x % » of it is the tax."""
    keys = {t["key"] for t in totals}
    if {"total_ht", "total_ttc"} <= keys:
        return totals
    rows = md_rows(raw_totals)
    pairs = [(r[0], r[-1]) for r in rows if len([c for c in r if c]) >= 2] + invoice.text_pairs(raw_totals)
    amount = {}
    for lab, val in pairs:
        v = invoice.num(val)
        if v is not None and norm(lab) not in amount:
            amount[norm(lab)] = v
    got = [(t, amount.get(norm(t["name"]))) for t in totals]
    got = [(t, v) for t, v in got if v is not None and v > 0]
    if len(got) < 3:
        return totals
    out = [dict(t) for t in totals]
    by = {id(t): i for i, t in enumerate(totals)}
    for t, v in got:  # the total to pay = the sum of all the others
        rest = [w for u, w in got if u is not t]
        if abs(sum(rest) - v) <= 0.011 and v == max(w for _, w in got):
            if "total_ttc" not in keys and t["key"].startswith("t_"):
                out[by[id(t)]]["key"] = "total_ttc"
                keys.add("total_ttc")
            others = [(u, w) for u, w in got if u is not t]
            ht_t, ht = max(others, key=lambda x: x[1])
            if "total_ht" not in keys and ht_t["key"].startswith("t_"):
                out[by[id(ht_t)]]["key"] = "total_ht"
                keys.add("total_ht")
            for u, w in others:  # « Moon tax 19 % » = 19 % of the total before tax
                m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", u["name"])
                if "tva" not in keys and u["key"].startswith("t_") and m and                         abs(ht * float(m.group(1).replace(",", ".")) / 100 - w) <= 0.011:
                    out[by[id(u)]]["key"] = "tva"
                    keys.add("tva")
            break
    order = ["total_ht", "remise", "fodec", "tva", "timbre", "total_ttc", "solde"]
    return sorted(out, key=lambda t: order.index(t["key"]) if t["key"] in order else 99)


def tva_rate(text):
    for lab in [r[0] for r in md_rows(text) if r] + [lab for lab, _ in invoice.text_pairs(text)]:
        if "TVA" in norm(lab):
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", lab)
            if m:
                return float(m.group(1).replace(",", ".")) / 100
    return None


def build_model(kind, cuts, fields, columns, totals, raw, title, mid="", tables=None):
    for f in fields:  # the look of each code checked by the user on the first document (number, MF, client code…)
        # only yes/no, never the value (owner: a saved model keeps no data): invoice.unread_flags doubts an empty
        # answer when the same text as on the 1st document is printed at the place (2026-11-22)
        f["filled"] = bool(str(f.get("value") or "").strip())
        sh = invoice.value_shape(f.get("value")) if f.get("type") in ("text", None) else ""
        if sh:
            f["shape"] = sh
            f["first"] = str(f.get("value") or "").strip()  # the code on the 1st document (a supplier's MF stays the same)
        else:
            f.pop("shape", None)
    head = [{k: v for k, v in f.items() if k not in ("value", "new", "hidden")} for f in fields if not f.get("hidden")]
    m = {"id": mid or slug(title)[:40] or f"modele_{int(time.time())}", "title": title or "Documents",
         "subtitle": "Modèle créé à partir du premier document", "example": "exemple.png", "auto": True, "kind": kind,
         "fixed_regions": True, "header": head, "fields_all": [{k: v for k, v in f.items() if k != "value"} for f in fields]}
    m["tables"] = [{k: v for k, v in t.items() if k not in ("raw", "n_rows")} for t in (tables or [])]
    if kind == "form":
        return m | {"regions": FORM_REGIONS, "cuts": None, "columns": [], "totals": [], "totals_view": [], "rules": {}}
    keys = {c["key"] for c in columns}
    rules = {"qty": "quantite", "unit": "pu", "total": "total", "tva_rate": tva_rate(raw.get("totals", ""))}
    if {"pu_brut", "remise"} <= keys:
        rules.update(gross="pu_brut", discount="remise")
    order = [k for k, _, _ in TOTAL_KEYS]  # invoice.parse_totals tries the totals in list order: most specific words first
    reading = sorted(totals, key=lambda t: order.index(t["key"]) if t["key"] in order else 99)
    cols = [{k: v for k, v in c.items() if k != "values"} for c in columns]  # first-page values stay out of model.json
    m["values_first"] = {c["key"]: c.get("values", []) for c in columns if c.get("box")}
    return m | {"regions": bands(cuts), "cuts": cuts, "columns": cols, "totals": reading, "totals_view": totals, "rules": rules}


def view_model(model):
    """The model as the user wants it in the file: hidden columns removed, totals in reading order."""
    m = dict(model)
    m["columns"] = [c for c in model["columns"] if not c.get("hidden")]
    m["totals"] = model.get("totals_view", model["totals"])
    return m


def first_values(fields, raw):
    """Values of the fields on the first document: from the discovery list, or from a keyed re-read."""
    if raw.get("header_mode") == "keyed":
        shown = [f for f in fields if not f.get("hidden")]
        got = invoice.parse_header(raw["header"], [f for f in shown if f.get("zone") != "footer"])
        got.update(invoice.parse_header(raw.get("footer", ""), [f for f in shown if f.get("zone") == "footer"]))
        got.update(invoice.parse_header(raw.get("page_fields", ""), [f for f in shown if f.get("zone") == "page"]))
        for f in fields:
            if f["key"] in got:
                f["value"] = got[f["key"]]
                f.pop("new", None)
    return {f["key"]: f.get("value") or "" for f in fields if not f.get("hidden")}


def parse_with(model, raw, fields):
    inv = {"header": first_values(fields, raw),
           "tables": {t["key"]: invoice.parse_lines(raw.get("tables", {}).get(t["key"], ""), t["columns"])
                      for t in model.get("tables", []) if not t.get("hidden")},
           "lines": invoice.parse_lines(raw.get("lines", ""), [c for c in model["columns"] if not c.get("box")]),
           "totals": invoice.parse_totals(raw.get("totals", ""), model["totals"])}
    for c in model["columns"]:  # a column chosen on the page: the values read in its stripe
        if c.get("box"):
            for i, ln in enumerate(inv["lines"]):
                vals = c.get("values") or model.get("values_first", {}).get(c["key"], [])
                ln[c["key"]] = vals[i] if i < len(vals) else ""
    for ln in inv["lines"]:
        for k, v in ln.items():
            if isinstance(v, str):
                ln[k] = re.sub(r"\s*(<br>|;)\s*", " ; ", v).strip(" ;")
    inv["flags"] = invoice.check(inv, model)
    return inv


def finish(inv, model):
    """After reading with the full model: drop the hidden columns, flags computed on what the user keeps."""
    invoice.tidy_dates(inv, model)
    hidden = {c["key"] for c in model["columns"] if c.get("hidden")}
    for ln in inv["lines"]:
        for k in hidden:
            ln.pop(k, None)
    if "error" not in inv:
        inv["flags"] = invoice.check(inv, view_model(model))
    return inv


def save_model(model, page: Image.Image, root: Path) -> Path:
    d = root / model["id"]
    d.mkdir(parents=True, exist_ok=True)
    page.save(d / "exemple.png")
    clean = {k: v for k, v in model.items() if not k.startswith("_")}
    (d / "model.json").write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def recognise(page: Image.Image, root, min_inliers=60):
    """A saved automatic model whose example matches this page well (same printed layout), else None.
    root = the folder of saved models, or a list of models (« Revoir » a model: only that one is tried)."""
    for m in (root if isinstance(root, list) else invoice.load_models(root)):
        try:
            aligned, info = invoice.aligner(m).align(page)
        except Exception:
            continue
        if info.get("inliers", 0) >= min_inliers:
            return m, aligned, info
    return None


def last_page_totals(reader, last: Image.Image) -> str:
    """The totals table of the LAST page of an invoice of several pages (page 1 often has only "A reporter")."""
    W, H = last.size
    lc = detect_cuts(last)
    if not lc:  # no ruled table on the last page: its lower half
        b = [0, 0.5, 1, 1]
    else:
        b = bands(lc)["totals"]
    crop = last.crop((0, int(b[1] * H), W, int(b[3] * H)))
    return invoice.ask_totals(reader, crop)


def propose(reader, image: Image.Image, is_pdf: bool, root: Path | None = None, kind: str = "", straight: bool = False,
            last: Image.Image | None = None, second=None) -> dict:  # second: 1 image or a list (up to 3)
    """Everything the check screen needs for the first document. kind '' = decide from the page.
    last = the last page of an invoice of several pages: the totals are learnt there."""
    t = time.perf_counter()
    # a saved model is recognised even when the user said the type (his choice is used for a new layout only)
    # root: a list (the one model being revised) or a folder; a NEW model passes None: nothing from old models leaks in
    known = recognise(image, root) if (root and (isinstance(root, list) or root.exists()) and not straight) else None
    if known:
        m, page, _ = known
        kind = m.get("kind", "invoice")
        cuts = m.get("cuts") or detect_cuts(page) or [0.32, 0.70, 0.90]
        fields = [dict(f) for f in m.get("fields_all", m["header"])]
        raw = read_bands(reader, page, cuts, kind, [f for f in fields if not f.get("hidden")])
        first_values(fields, raw)
        columns = [dict(c) for c in m["columns"]]
        totals = m.get("totals_view", m["totals"])
        title = m["title"]
    else:
        m = None
        # a PDF can hold a crooked scan too (owner 2026-11-21: 15° first page): made level (a level page stays as is)
        page = image.convert("RGB") if straight else deskew(image.convert("RGB")) if is_pdf else straighten(image)
        cuts = detect_cuts(page)
        kind = kind or ("invoice" if cuts else "form")
        if kind == "invoice" and not cuts:
            cuts = [0.32, 0.70, 0.90]
            raw = read_bands(reader, page, cuts, kind, whole_header=True)
        else:
            raw = read_bands(reader, page, cuts, kind)
        fields = fields_from_json(raw["header"], kind)
        items = text_boxes(raw["header"]) if kind == "form" else []
        if len(items) >= 4:  # every text and where it is: pair labels and values with the boxes of the page
            cf = fields_from_cells(items, ruled_cells(page), kind)
            if len(cf) >= 3 and sum(1 for f in cf if f["value"]) >= 3:
                fill_from_transcript(cf, raw.get("transcript", ""))
                fields = cf
        for bx in raw.get("boxes", []):  # layer 2: what a box alone shows and the whole zone forgot
            merge_fields(fields, fields_from_json(bx["json"], kind), kind)
        fields = merge_transcript(fields, raw.get("transcript", ""), kind)
        if raw.get("footer"):  # the zone under the totals: its informations are read there on the next documents
            seen = lambda fs: [f for f in fs if seen_in(f.get("value"), raw.get("footer_text", ""))]  # noqa: E731
            merge_fields(fields, seen(fields_from_json(raw["footer"], kind)), kind, zone="footer")
            for bx in raw.get("footer_boxes", []):
                merge_fields(fields, seen(fields_from_json(bx, kind)), kind, zone="footer")
        if kind == "form" and looks_prose(fields, raw.get("transcript", "")):  # an attestation: ask for the values in the text
            info = page
            raw["prose"] = reader._ask(info, PROSE_PROMPT, max_new_tokens=500, max_side=1600, keep_lines=True)
            prose = fields_from_json(raw["prose"], kind)
            for f in prose:
                f["label"] = f"l'information « {f['name']} » donnée dans le texte"
            if len(prose) > len(fields):
                fields = prose
        columns = columns_from_raw(raw["lines"]) if kind == "invoice" else []
        if kind == "invoice" and last is not None:
            raw["totals_page1"] = raw["totals"]
            raw["totals"] = last_page_totals(reader, last)
        if kind == "invoice" and not totals_from_raw(raw["totals"]):
            raw["totals"] = (raw["totals"] + "\n" + invoice.totals_in_rows(raw["lines"])).strip()  # inside the table
        totals = totals_by_numbers(totals_from_raw(raw["totals"]), raw["totals"]) if kind == "invoice" else []
        text = "\n".join(raw.get(k) or "" for k in ("transcript", "footer_text"))
        fields = printed_fields(fields, text, kind, [raw.get("lines", ""), raw.get("totals", "")] if kind == "invoice" else [])
        if kind == "form":  # what the AI copied but did not list; with a 2nd document, the blanks filled in sentences
            fields = leftovers(fields, text, kind)
            fields = repeated_values(fields, text, kind)
            # up to 3 later documents: a blank filled the same way on two copies (« une inscription universitaire »
            # twice) shows itself on a third one
            for n, other in enumerate((second if isinstance(second, (list, tuple)) else [second])[:3] if second is not None
                                      else []):
                if other is None or not raw.get("transcript"):
                    continue
                try:
                    t2 = reader._ask(other.convert("RGB"), TRANSCRIBE_PROMPT, max_new_tokens=900, max_side=1600, keep_lines=True)
                    raw[f"transcript_{n + 2}"] = t2
                    fields = blanks_from_copies(fields, raw["transcript"], t2, kind)
                except Exception:  # noqa: BLE001  (the other documents are a help, never a reason to fail)
                    pass
            # a paragraph taken whole by the AI (« texte » : « Je soussigné(e) … né(e) le … »): once its filled words are
            # informations of their own, the block of printed text is not one
            short = [norm(f.get("value") or "") for f in fields if len(str(f.get("value") or "").split()) < 8]
            fields = [f for f in fields if len(str(f.get("value") or "").split()) < 8
                      or printed_label(f.get("value"), text)  # « Adresse : 88 Avenue … Bizerte » stays
                      or sum(1 for x in short if len(x) >= 2 and x != norm(f.get("value") or "")
                             and x in norm(f.get("value") or "")) < 1] or fields
            fields = sentence_labels(fields, text)
        if kind == "form" and any(f.get("no_label") and f.get("value") for f in fields):
            try:  # a value without label in a ruled cell: the cell read alone shows its printed label (« Ville »
                fields = cell_labels(reader, page, fields)  # covered by the handwritten « Kairouan »)
            except Exception:  # noqa: BLE001
                pass
        if kind == "form":  # the values of the 1st form read on their lines alone too (« Mendi » -> « Mehdi »)
            try:
                better = invoice.line_values(reader, page, fields, {f["key"]: f.get("value") for f in fields})
                for f in fields:
                    if f["key"] in better:
                        f["value"] = better[f["key"]]
            except Exception:  # noqa: BLE001
                pass
        try:  # last: each label read again on its own line, sharper (« Fracture N° » -> « Facture N° »)
            zone = page if kind == "form" or not cuts else page.crop(
                (0, int(bands(cuts)["header"][1] * page.size[1]), page.size[0], int(bands(cuts)["header"][3] * page.size[1])))
            fields = check_label_spelling(reader, zone, fields, raw.get("header", ""))
        except Exception:  # noqa: BLE001  (a help, never a reason to fail)
            pass
        title = ""
    skip = []
    if kind == "invoice" and cuts:
        Wp, Hp = page.size
        b = bands(cuts)
        skip = [(0, int(b["lines"][1] * Hp), Wp, int(b["lines"][3] * Hp))]  # the articles table
        y3 = b["totals"][3] * Hp
        skip += [bx for bx in find_boxes(page) if abs(bx[3] + 12 - y3) < 0.012 * Hp]  # the totals box (not the zone)
    if not m and sum(1 for f in fields if f.get("value")) < 60:  # tick boxes: found and checked by the program (ticks.py)
        # (the empty « Label : » lines kept for the next documents do not count)
        import ticks

        tf = ticks.tick_fields(reader, page)
        if kind == "invoice" and tf:  # a delivery note's "Livraison : ☐ complète ☒ partielle" (2026-11-19): never a box
            Wp, Hp = page.size        # inside the articles table or the totals box
            inside = lambda c: any(s[0] <= c["box"][0] * Wp <= s[2] and s[1] <= c["box"][1] * Hp <= s[3] for s in skip)  # noqa: E731
            tf = [t for t in tf if not any(inside(c) for c in t["choices"])]
        if tf:
            fields = merge_ticks(fields, tf, kind)
    if m:  # a known model: its tables, read on this page
        tables = []
        for t in m.get("tables", []):
            Wp, Hp = page.size
            b = invoice.match_table(page, t["box"]) or tuple(int(v * (Wp if i % 2 == 0 else Hp)) for i, v in enumerate(t["box"]))
            crop = page.crop((max(0, b[0] - 8), max(0, b[1] - 8), min(Wp, b[2] + 8), min(Hp, b[3] + 8)))
            tables.append(dict(t, raw=invoice.ask_table(reader, crop, max_new_tokens=900, max_side=1400)))
    else:
        tables = other_tables(reader, page, skip, kind)
        if tables and kind == "invoice":  # their rows are not informations of the header
            fields = drop_table_cells(fields, [t["raw"] for t in tables])
    raw["tables"] = {t["key"]: t["raw"] for t in tables}
    return {"page": page, "tables": tables, "kind": kind, "cuts": cuts if kind == "invoice" else None, "raw": raw, "fields": fields,
            "columns": columns, "totals": totals, "known": m, "title": title, "seconds": time.perf_counter() - t}


# ------------------------------------------------------------------ where things are on the page (to highlight them)
LOCATE_PROMPT = ("Pour chacune de ces informations : {lst}, donne la boîte qui entoure la valeur écrite (pas le libellé). "
                 "Réponds uniquement en JSON : une liste d'objets {{\"label\": ..., \"bbox_2d\": [x1, y1, x2, y2]}}.")


def base_name(name):
    return re.sub(r" \(\d\)$", "", name)


def locate(reader, page, kind, cuts, fields) -> dict:
    """{field key: [x1, y1, x2, y2] as page fractions}: Qwen gives the box of each value (0-1000 of the image sent).
    Header informations are looked for in the header; the others (under the table, totals "tot.<key>") lower down."""
    W, H = page.size
    if kind == "form" or not cuts:
        return _locate(reader, page, 0, H, fields)
    low = lambda f: f.get("zone") in ("footer", "page") or f["key"].startswith("tot.")  # noqa: E731
    top, rest = [f for f in fields if not low(f)], [f for f in fields if low(f)]
    out = _locate(reader, page, 0, int(cuts[0] * H), top) if top else {}
    if rest:
        y0 = 0 if any(f.get("zone") == "page" for f in rest) else int(cuts[1] * H * 0.97)
        out.update(_locate(reader, page, y0, H, rest))
    return out


def _locate(reader, page, y0, y1, fields) -> dict:
    W, H = page.size
    zone = page.crop((0, y0, W, y1))
    # printed without a label (« Sans libellé »): looked for by the text printed there, not by a name that is not on the page
    names = [re.sub(r"\s+", " ", str(f.get("value") or ""))[:40].strip() or base_name(f["name"]) if f.get("no_label")
             else base_name(f["name"]) for f in fields]
    lst = ", ".join(f"« {n} »" for n in dict.fromkeys(names))
    txt = reader._ask(zone, LOCATE_PROMPT.format(lst=lst), max_new_tokens=700, max_side=1400, keep_lines=True)
    found = {}
    for m in re.finditer(r'"label"\s*:\s*"([^"]*)"[^\[\]]*?"bbox_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]', txt):
        x1, ya, x2, yb = (int(v) for v in m.groups()[1:])
        found.setdefault(norm(m.group(1)), []).append(
            [round(x1 / 1000, 4), round((y0 + ya / 1000 * (y1 - y0)) / H, 4), round(x2 / 1000, 4), round((y0 + yb / 1000 * (y1 - y0)) / H, 4)])
    out, seen = {}, {}
    for f, n in zip(fields, names):
        k = norm(n)
        boxes = found.get(k, [])
        total = names.count(n)
        i = seen.get(k, 0)
        seen[k] = i + 1
        if len(boxes) >= total:  # the model sometimes boxes the label too: the values are the last ones
            out[f["key"]] = boxes[len(boxes) - total + i]
        elif i < len(boxes):
            out[f["key"]] = boxes[i]
    return out


def box_grid(page, box, n_cols, n_rows) -> dict:
    """Like table_grid, for any ruled table given by its box (page fractions): columns and rows inside it."""
    W, H = page.size
    x0, y0 = max(0, int(box[0] * W) - 8), max(0, int(box[1] * H) - 8)
    x1, y1 = min(W, int(box[2] * W) + 8), min(H, int(box[3] * H) + 8)
    out = {"box": list(box), "cols": None, "rows": []}
    if x1 - x0 < 40 or y1 - y0 < 30:
        return out
    g = cv2.cvtColor(np.array(page.crop((x0, y0, x1, y1))), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    h, w = bw.shape
    vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, int(h * 0.5)))))
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(w * 0.5)), 1)))
    xs, ys = _runs(vl.any(axis=0)), _runs(hl.any(axis=1))
    top, bottom = (ys[0], ys[-1]) if len(ys) >= 2 else (0, h)
    if len(xs) - 1 == n_cols:
        out["cols"] = [[(x0 + xs[i]) / W, (x0 + xs[i + 1]) / W] for i in range(n_cols)]
    body_top = ys[1] if len(ys) >= 3 else top
    if len(ys) - 2 >= n_rows > 0:
        out["rows"] = [[(y0 + ys[1 + i]) / H, (y0 + ys[2 + i]) / H] for i in range(n_rows)]
    elif n_rows > 0:
        step = (bottom - body_top) / n_rows
        out["rows"] = [[(y0 + body_top + i * step) / H, (y0 + body_top + (i + 1) * step) / H] for i in range(n_rows)]
    return json.loads(json.dumps(out, default=float))


def totals_rows(page, cuts, n, ai_boxes=None) -> dict:
    """{index of the total: [x1, y1, x2, y2] page fractions}: the WHOLE row (label + amount) of each total in the ruled
    totals box. Same number of rows as totals: by order; else each AI frame gives its row. {} without a ruled box."""
    if not cuts or n <= 0:
        return {}
    W, H = page.size
    b = bands(cuts)
    y2, y3 = b["totals"][1] * H, b["totals"][3] * H
    cand = [bx for bx in invoice.find_boxes(page) if bx[1] >= y2 - 0.02 * H and bx[3] <= y3 + 0.03 * H
            and (bx[3] - bx[1]) >= 0.02 * H]
    if not cand:
        return {}
    bx = min(cand, key=lambda x: abs(x[3] - y3))  # the box ending where the totals zone ends (not another table)
    g = cv2.cvtColor(np.array(page.crop(bx)), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    h, w = bw.shape
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, int(w * 0.6)), 1)))
    ys = _runs(hl.any(axis=1))
    if len(ys) < 2 or ys[0] > 0.25 * h:
        ys = [0.0] + list(ys)
    if ys[-1] < h - 0.25 * (h / max(1, n)):
        ys = list(ys) + [float(h)]
    rows = [[bx[0] / W, (bx[1] + ys[i]) / H, bx[2] / W, (bx[1] + ys[i + 1]) / H] for i in range(len(ys) - 1)
            if ys[i + 1] - ys[i] > 8]
    rows = [[round(float(v), 4) for v in r] for r in rows]  # plain floats: the model is saved as JSON
    if len(rows) == n:
        return dict(enumerate(rows))
    out = {}
    for i, a in (ai_boxes or {}).items():
        cy = (a[1] + a[3]) / 2
        r = next((r for r in rows if r[1] <= cy <= r[3] and r[0] - 0.02 <= (a[0] + a[2]) / 2 <= r[2] + 0.02), None)
        if r:
            out[i] = r
    return out


def drop_table_cells(fields, raws) -> list:
    """Fields whose value is a cell of a table of the page (the articles or another table): not informations.
    The whole page read for a small header lists the rows of the other tables too (Réf (2), Motif (3)…)."""
    cells = set()
    for raw in raws:
        for ln in (raw or "").splitlines():
            for c in ln.split("|"):
                n = norm(c)
                if len(n) >= 2 and not set(n) <= set("-_"):
                    cells.add(n)
    if not cells:
        return fields
    keep = [f for f in fields if f.get("zone") in ("footer", "ticks") or f.get("choices") or f.get("box")
            or norm(f.get("value") or "") not in cells]
    return keep if keep else fields


def _runs(profile, min_gap=6):
    """Centres of the runs where profile is True (ruled lines)."""
    idx = np.flatnonzero(profile)
    if not len(idx):
        return []
    groups, start, prev = [], idx[0], idx[0]
    for v in idx[1:]:
        if v - prev > min_gap:
            groups.append((start + prev) / 2)
            start = v
        prev = v
    groups.append((start + prev) / 2)
    return groups


def ruled_xs(page, box):
    """x of the vertical ruled lines inside box (page fractions), as page fractions."""
    W, H = page.size
    x1, y1, x2, y2 = int(box[0] * W) - 6, int(box[1] * H), int(box[2] * W) + 6, int(box[3] * H)
    g = cv2.cvtColor(np.array(page.crop((max(0, x1), y1, min(W, x2), y2))), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, int(bw.shape[0] * 0.5)))))
    return [(max(0, x1) + x) / W for x in _runs(vl.any(axis=0))]


def column_area(page, box, grid):
    """The column the user framed, whatever he drew (part of it, only the values, a bit too wide):
    x = the ruled column that covers most of the frame; y = the whole table: title row + article rows.
    Returns (title box, values box) as page fractions; title box None when there is no table grid."""
    if not grid or not grid.get("rows"):
        return None, box
    tb = grid["box"]
    xs = ruled_xs(page, tb)
    x1, x2 = box[0], box[2]
    if len(xs) >= 2:
        best = max(zip(xs, xs[1:]), key=lambda c: min(c[1], x2) - max(c[0], x1))
        if min(best[1], x2) - max(best[0], x1) > 0:
            x1, x2 = best
    head_bottom = grid["rows"][0][0]
    return [x1, tb[1], x2, head_bottom], [x1, head_bottom, x2, tb[3]]


def read_column(reader, page, box, grid=None) -> dict:
    """Read a column drawn by the user: {"title", "values", "box"}. With the table grid the title is read in the
    title row and the values in the article rows; without it, the first line is the title when it is not a number."""
    tbox, vbox = column_area(page, box, grid)
    if tbox:
        title = invoice.read_area(reader, page, tbox).strip(" |:")
        values = invoice.read_area(reader, page, vbox, lines=True)
        return {"title": title or "Nouvelle colonne", "values": values, "box": [vbox[0], vbox[2]], "title_found": bool(title)}
    lines = invoice.read_area(reader, page, box, lines=True)
    if len(lines) > 1 and invoice.num(lines[0]) is None and invoice.num(lines[1]) is not None:
        return {"title": lines[0], "values": lines[1:], "box": [box[0], box[2]], "title_found": True}
    return {"title": "Nouvelle colonne", "values": lines, "box": [box[0], box[2]], "title_found": False}


def table_grid(page, cuts, n_cols, n_rows) -> dict:
    """Columns (x ranges) and article rows (y ranges) of the table, as page fractions, from its ruled lines.
    Rows without lines between them are split evenly. {"cols": [...] or None, "rows": [...], "box": [...]}"""
    W, H = page.size
    ya, yb = int(cuts[0] * H), int(cuts[1] * H)
    g = cv2.cvtColor(np.array(page.crop((0, ya, W, yb))), cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    h, w = bw.shape
    vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, int(h * 0.5)))))
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(w * 0.5)), 1)))
    xs = _runs(vl.any(axis=0))
    ys = _runs(hl.any(axis=1))
    left, right = (xs[0], xs[-1]) if len(xs) >= 2 else (0.04 * w, 0.96 * w)
    top, bottom = (ys[0], ys[-1]) if len(ys) >= 2 else (0, h)
    out = {"box": [left / W, (ya + top) / H, right / W, (ya + bottom) / H], "cols": None, "rows": []}
    if len(xs) - 1 == n_cols:
        out["cols"] = [[xs[i] / W, xs[i + 1] / W] for i in range(n_cols)]
    body_top = ys[1] if len(ys) >= 3 else top
    if len(ys) - 2 >= n_rows > 0:  # one ruled line per row
        out["rows"] = [[(ya + ys[1 + i]) / H, (ya + ys[2 + i]) / H] for i in range(n_rows)]
    elif n_rows > 0:
        step = (bottom - body_top) / n_rows
        out["rows"] = [[(ya + body_top + i * step) / H, (ya + body_top + (i + 1) * step) / H] for i in range(n_rows)]
    return json.loads(json.dumps(out, default=float))  # plain floats (numpy ones do not go into model.json)
