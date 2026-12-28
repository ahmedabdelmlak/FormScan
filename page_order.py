"""Documents of several pages: find the pages that are not in their place, BEFORE the slow AI reading.

Each page gets a tiny "layout signature" (where the ink is: boxes, tables, title blocks), about 20 ms a page.
The pages of the first document (checked by the user) are the templates: page 1, page 2, ... of the model.
A page that looks like the model's page 1 starts a new document. So with a 3-page model:
    a1 a2 b1 b2 b3   -> [a1 a2] (page 3 missing) + [b1 b2 b3], not [a1 a2 b1] + [b2 b3]
    a2 a1 a3         -> [a1 a2 a3] (pages put back in order)
File names like facture07_p2.jpg / facture07-2.png say the same thing for free and win when they are clear.
Nothing here calls the AI.
"""
import re
from pathlib import Path

import numpy as np

SIG_W, SIG_H = 24, 34          # the signature grid (portrait page)
MARGIN = 0.06                  # a role is sure when it beats the other roles by this much
FIRST_GAP = 0.18               # page-1 likeness: the gap that splits "first pages" from the others


# ---------------------------------------------------------------- small page images
def small_gray(path, page=0, side=260) -> np.ndarray:
    """The page as a small grayscale array, fast: a JPEG is decoded at 1/8 size, a PDF page rendered small."""
    p = str(path)
    if p.lower().endswith(".pdf"):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QGuiApplication, QImage
        from PySide6.QtPdf import QPdfDocument

        QGuiApplication.instance() or QGuiApplication([])
        d = QPdfDocument()
        d.load(p)
        s = d.pagePointSize(page)
        k = side / max(s.width(), s.height(), 1)
        img = d.render(page, QSize(max(1, int(s.width() * k)), max(1, int(s.height() * k))))
        d.close()
        img = img.convertToFormat(QImage.Format_Grayscale8)
        a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width()]
        return a.copy()
    from PIL import Image, ImageOps

    im = Image.open(p)
    im.draft("L", (side, side))
    im = ImageOps.exif_transpose(im).convert("L")
    im.thumbnail((side, side))
    return np.asarray(im)


def paper(g):
    """A phone photo: the sheet on a table. Keep only the sheet (the big bright area), so it compares with scans."""
    import cv2

    g = np.ascontiguousarray(g)
    _, bw = cv2.threshold(cv2.GaussianBlur(g, (5, 5), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return g
    x, y, w, h = cv2.boundingRect(max(cs, key=cv2.contourArea))
    H, W = g.shape
    if w * h < 0.35 * W * H or w * h > 0.93 * W * H:  # no clear sheet, or the sheet is the whole image (a scan)
        return g
    return g[y:y + h, x:x + w]


def signature(gray) -> np.ndarray:
    """Where the ink is, on a coarse grid, normalised (mean 0, norm 1). Accepts a PIL image or an array."""
    import cv2

    g = np.asarray(gray.convert("L")) if hasattr(gray, "convert") else np.asarray(gray)
    g = paper(g)
    if g.shape[1] > g.shape[0] * 1.15:  # a landscape photo of a portrait page: compare it upright
        g = np.rot90(g)
    g = cv2.resize(np.ascontiguousarray(g), (SIG_W * 6, SIG_H * 6), interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 21, 12)
    grid = cv2.resize(ink.astype(np.float32) / 255, (SIG_W, SIG_H), interpolation=cv2.INTER_AREA)
    grid = cv2.GaussianBlur(grid, (3, 3), 0.8)
    v = grid.ravel() - grid.mean()
    n = np.linalg.norm(v)
    return (v / n if n else v).astype(np.float32)


def page_sig(path, page=0):
    return signature(small_gray(path, page))


def sim(a, b) -> float:
    return float(np.dot(a, b))


# ---------------------------------------------------------------- file names
_NAME_RES = [
    re.compile(r"^(?P<key>.*?)[\s_\-.]*(?:p|pg|page|pag|feuille|f)[\s_\-.]*(?P<no>\d{1,3})$", re.I),  # facture07_p2
    re.compile(r"^(?P<key>.*?\d)[\s_\-.]+(?P<no>\d{1,2})$"),                                     # facture07-2
    re.compile(r"^(?P<key>.*?)\s*\((?P<no>\d{1,2})\)$"),                                         # facture07 (2)
]


def name_info(path):
    """(document key, page number) read from an image file name, or None."""
    stem = Path(str(path)).stem.strip()
    for rx in _NAME_RES:
        m = rx.match(stem)
        if m and m.group("key").strip(" _-."):
            return m.group("key").strip(" _-.").lower(), int(m.group("no"))
    return None


# ---------------------------------------------------------------- the plan
MISS = 0.25      # cost of saying "a page is missing"
MOVED = 0.10     # cost of saying "the pages of this document are not in order"


def role_scores(sig, templates, cut=None):
    """Likeness of a page to each page of the model. With page 1 only (an old model), the other pages get the cut
    value: a page clearly like page 1 is a page 1, a page clearly not like it is one of the others."""
    sc = [sim(sig, t) for t in templates]
    return sc if cut is None else sc[:1] + [cut]


def first_cut(s1):
    """Old model (page 1 only): the likeness to page 1 splits the pages in two groups with a big gap, else None."""
    s1 = sorted(s1)
    if len(s1) < 2:
        return None
    gap, i = max((s1[k + 1] - s1[k], k) for k in range(len(s1) - 1))
    return (s1[i] + s1[i + 1]) / 2 if gap >= FIRST_GAP else None


def _assign(scs, n):
    """Pages in this order get page numbers r1 < r2 < ... of the model (some numbers may be missing).
    Returns (cost, numbers, cost of the second best numbering)."""
    import itertools

    m = len(scs)
    best = [max(s) for s in scs]
    import math

    combos = itertools.combinations(range(n), m) if math.comb(n, m) <= 300 else         [tuple(range(m)), tuple(range(n - m, n)), tuple(sorted({max(range(n), key=lambda r: v[r]) for v in scs}))]
    ways = []
    for combo in combos:
        if len(combo) != m:
            continue
        ways.append((sum(best[i] - scs[i][r] for i, r in enumerate(combo)), [r + 1 for r in combo]))
    ways.sort(key=lambda w: w[0])
    second = ways[1][0] if len(ways) > 1 else 1e9
    return ways[0][0], ways[0][1], second


def _doc_cost(xs, scs, n):
    """Cost of one document made of these pages (in file order), and how it is read."""
    s = [scs[x] for x in xs]
    k = len(s[0])
    cands = [(list(range(len(xs))), 0.0)]
    best_role = [max(range(k), key=lambda r: v[r]) for v in s]
    if k == n and len(set(best_role)) == len(xs):
        order = sorted(range(len(xs)), key=lambda j: best_role[j])
        if order != cands[0][0]:
            cands.append((order, MOVED))
    first_at = max(range(len(xs)), key=lambda j: s[j][0] - max(s[j][1:] or [0]))
    if first_at and s[first_at][0] > max(s[first_at][1:] or [0]):  # page 1 is inside: put it first
        order = [first_at] + [j for j in range(len(xs)) if j != first_at]
        if all(order != c[0] for c in cands):
            cands.append((order, MOVED))
    out = None
    for order, extra in cands:
        ss = [s[j] if k == n else s[j][:1] + [s[j][1]] * (n - 1) for j in order]
        cost, nums, second = _assign(ss, n)
        total = cost + extra + MISS * (n - len(xs))
        if out is None or total < out[0]:
            out = (total, [xs[j] for j in order], nums, second - cost, extra > 0, k == n)
    return out


def _segment(xs, n, scs):
    """Best cut of a stream of pages into documents of 1..n pages (dynamic programming)."""
    N = len(xs)
    best = [0.0] + [1e9] * N
    back = [None] * (N + 1)
    for i in range(1, N + 1):
        for k in range(1, min(n, i) + 1):
            c = _doc_cost(xs[i - k:i], scs, n)
            if best[i - k] + c[0] < best[i]:
                best[i], back[i] = best[i - k] + c[0], (i - k, c)
    docs, i = [], N
    while i > 0:
        j, c = back[i]
        docs.append(c)
        i = j
    out = []
    for total, pages, nums, margin, moved, full in reversed(docs):
        if len(pages) == n and not moved and nums == list(range(1, n + 1)):
            out.append((pages, None))
            continue
        missing = [k for k in range(1, n + 1) if k not in nums]
        # page 1 is easy to recognise (title, client box...); pages 2, 3... of a long table often look alike:
        # their number is given only when the layout says it clearly, else "1 page manquante"
        if not (full and margin >= 0.2):
            missing = [1] if 1 in missing else []
        out.append((pages, {"missing": missing, "n_missing": n - len(pages), "extra": 0,
                            "moved": moved, "by": "layout"}))
    return out


def _by_names(xs, n, info):
    groups = []
    for x in xs:
        key, no = info[x]
        if groups and groups[-1][0] == key and no not in [info[y][1] for y in groups[-1][1]]:
            groups[-1][1].append(x)
        else:
            groups.append((key, [x]))
    docs = []
    for key, g in groups:
        sg = sorted(g, key=lambda y: info[y][1])
        nos = [info[y][1] for y in sg]
        missing = [k for k in range(1, n + 1) if k not in nos]
        extra = sum(1 for k in nos if k > n)
        prob = None
        if missing or extra or sg != g:
            prob = {"missing": missing, "n_missing": len(missing), "extra": extra, "moved": sg != g, "by": "name"}
        for i in range(0, len(sg), n):
            docs.append((sg[i:i + n], prob))
    return docs


def names_usable(xs, n, info):
    """File names say the document and the page only when every name has a page number that starts at 1."""
    if not xs or not all(info.get(x) for x in xs):
        return False
    keys = {}
    for x in xs:
        keys.setdefault(info[x][0], []).append(info[x][1])
    starts = sum(1 for v in keys.values() if min(v) == 1)
    return max(max(v) for v in keys.values()) <= n + 2 and starts >= 0.6 * len(keys) and len(keys) < len(xs)


def plan(pages, n, count, sigs=None, templates=None, use_names=True):
    """Cut the pages (path, page index) into documents of n pages, using every clue we have.
    count(path): pages of the file. sigs: {page: signature} (optional), templates: [signature of model page 1..n]
    (page 1 only is fine). Returns (docs, problems): docs = [[pages]], problems = {doc index: {"missing": [page
    numbers, [] when not sure which], "n_missing": k, "extra": k, "moved": bool, "by": "name"|"layout"|"count"}}."""
    pages = [tuple(x) for x in pages]
    if n <= 1:
        return [[x] for x in pages], {}
    scs = None
    if sigs and templates:
        cut = None
        if len(templates) < n:
            cut = first_cut([sim(sigs[x], templates[0]) for x in pages])
        if len(templates) >= n or cut is not None:
            scs = {x: role_scores(sigs[x], templates[:n], cut) for x in pages}
    info = {x: name_info(x[0]) for x in pages if not str(x[0]).lower().endswith(".pdf")} if use_names else {}
    runs = []
    for x in pages:
        if runs and runs[-1][0] == x[0]:
            runs[-1][1].append(x)
        else:
            runs.append((x[0], [x]))
    streams, stream = [], []
    for path, xs in runs:  # a PDF of n pages or more holds its own documents; images and short PDFs follow each other
        if str(path).lower().endswith(".pdf") and count(path) >= n:
            if stream:
                streams.append(stream)
                stream = []
            streams.append(xs)
        else:
            stream += xs
    if stream:
        streams.append(stream)
    docs, problems = [], {}
    for xs in streams:
        if names_usable(xs, n, info):
            got = _by_names(xs, n, info)
        elif scs:
            got = _segment(xs, n, scs)
        else:
            got = [(xs[i:i + n], None if len(xs[i:i + n]) == n else
                    {"missing": list(range(len(xs[i:i + n]) + 1, n + 1)), "n_missing": n - len(xs[i:i + n]),
                     "extra": 0, "moved": False, "by": "count"}) for i in range(0, len(xs), n)]
        for d, prob in got:
            if prob:
                problems[len(docs)] = prob
            docs.append(d)
    return docs, problems


def _label(pages):
    if len(pages) > 1 and len({p for p, _ in pages}) == 1 and str(pages[0][0]).lower().endswith(".pdf"):
        return f"{Path(str(pages[0][0])).name} p.{', '.join(str(k + 1) for _, k in pages)}"
    names = [Path(str(p)).name + (f" p.{k + 1}" if str(p).lower().endswith(".pdf") else "") for p, k in pages]
    return ", ".join(names[:4]) + ("…" if len(names) > 4 else "")


def describe(pages, prob, n) -> str:
    """One line for the user: what is wrong with this document."""
    parts = []
    miss, k = prob.get("missing") or [], prob.get("n_missing", 0)
    if miss:
        parts.append(("page " if len(miss) == 1 else "pages ") + ", ".join(map(str, miss))
                     + (" manquante" if len(miss) == 1 else " manquantes"))
        k -= len(miss)
    if k > 0:
        parts.append(f"{k} {'autre ' if miss else ''}page{'s' if k > 1 else ''} manquante{'s' if k > 1 else ''}")
    if prob.get("extra"):
        parts.append(f"{prob['extra']} page{'s' if prob['extra'] > 1 else ''} en trop")
    if prob.get("moved"):
        parts.append("pages pas dans l'ordre (remises dans l'ordre)")
    return f"{_label(pages)} : " + (", ".join(parts) or "à vérifier")
