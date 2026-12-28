"""Vendor tool: turn the guide screenshots into annotated French guide images (frame + number + line + explanation).
python tools/guide_draw.py <shots dir> <out dir>   -> one PNG per step + "Guide FormScan.pdf"
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
F = "C:/Windows/Fonts/"
font = lambda size, bold=False: ImageFont.truetype(F + ("segoeuib.ttf" if bold else "segoeui.ttf"), size)  # noqa: E731
ORANGE, NAVY, INK = (255, 106, 0), (11, 61, 92), (16, 36, 58)

STEPS = [
    ("step1", "1 - Choisir le modèle", "Étape 1 · Choisir le modèle de facture", [
        ("choose", "Cliquez sur « Choisir ce modèle » sous la facture qui ressemble à la vôtre (ici ou sur l'autre carte)."),
        ("lic", "Pages d'essai restantes ou date de la licence. Cliquez ici pour entrer un code de licence."),
    ]),
    ("step2", "2 - Ajouter les factures", "Étape 2 · Ajouter les factures à lire", [
        ("add", "Trois façons d'ajouter : tout un dossier, des images ou PDF, ou glisser les fichiers ici avec la souris."),
        ("list", "Les pages ajoutées. Pour enlever une page : cliquez dessus, puis sur « Retirer la sélection »."),
        ("next", "Cliquez sur « Suivant »."),
    ]),
    ("step3", "3 - Choisir le format", "Étape 3 · Choisir le fichier à obtenir", [
        ("cards", "Cliquez sur le format voulu : Excel, Word ou PDF."),
        ("run", "Cliquez sur « Lancer la lecture »."),
    ]),
    ("step4", "4 - Lecture", "Étape 4 · La lecture se fait toute seule", [
        ("bar", "Avancement et temps restant : environ une minute par facture."),
        ("done", "Chaque facture lue apparaît ici : « tout est cohérent » ou « à vérifier »."),
        ("stop", "Pour arrêter après la page en cours (facultatif)."),
    ]),
    ("step5", "5 - Vérifier et enregistrer", "Étape 5 · Vérifier les cases jaunes puis enregistrer", [
        ("item", "Les factures « à vérifier » ont des cases en jaune : cliquez sur la facture."),
        ("view", "La facture d'origine pour comparer. Molette de la souris : zoom."),
        ("reason", "La raison de la case jaune (ici : le calcul ne tombe pas juste)."),
        ("cell", "Case jaune : comparez avec la facture. Double-cliquez pour corriger la valeur."),
        ("fmt", "Vous pouvez encore changer de format."),
        ("save", "Cliquez sur « Enregistrer » et choisissez où mettre le fichier."),
    ]),
    ("step6", "6 - Activer la licence", "Licence · Activer FormScan après l'essai", [
        ("codecopy", "Le code de ce PC : cliquez sur « Copier » et envoyez-le nous (WhatsApp)."),
        ("key", "Collez ici le code de licence que nous vous envoyons."),
        ("ok", "Cliquez sur « Activer ». C'est fait."),
    ]),
]


def wrap(draw, text, f, width):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if draw.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + [cur]


def badge(d, x, y, n, r=22):
    d.ellipse((x - r, y - r, x + r, y + r), fill=ORANGE, outline="white", width=4)
    f = font(26, True)
    d.text((x, y + 1), str(n), font=f, fill="white", anchor="mm")


def place(tgt, heights, top, bottom, gap=16):
    """y of each explanation box: level with its target, pushed down when boxes overlap, kept above the bottom."""
    ys, prev = [], top
    for (n, box, text), hgt in zip(tgt, heights):
        y = max((box[1] + box[3]) / 2 - hgt / 2, prev)
        ys.append(y)
        prev = y + hgt + gap
    if prev - gap > bottom:
        for i in range(len(ys) - 1, -1, -1):
            limit = (bottom - heights[i]) if i == len(ys) - 1 else ys[i + 1] - gap - heights[i]
            ys[i] = min(ys[i], limit)
    return ys


def make(step, fname, title, items, rects):
    shot = Image.open(SRC / f"{step}.png").convert("RGB")
    k = 1.5 if shot.width < 1000 else 1.0  # the licence window is small: show it bigger
    shot = shot.resize((int(shot.width * k), int(shot.height * k)), Image.LANCZOS)
    PANEL, TOP, M, GAP = 560, 110, 40, 70
    raw = []
    for key, text in items:
        x, y, w, h = rects[key]
        raw.append(((x * k, y * k, (x + w) * k, (y + h) * k), text))
    raw.sort(key=lambda t: ((t[0][1] + t[0][3]) / 2, t[0][0]))  # numbered from top to bottom
    left_side = [(b[0] + b[2]) / 2 < shot.width * 0.32 for b, _ in raw]
    has_left = any(left_side)
    sx = M + (PANEL + GAP if has_left else 0)
    sy = TOP
    W = sx + shot.width + GAP + PANEL + M
    H = max(TOP + shot.height + M + 30, TOP + 150 * len(items) + M)
    img = Image.new("RGB", (W, H), (243, 247, 252))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, TOP - 24), fill=NAVY)
    d.text((M, (TOP - 24) // 2), title, font=font(40, True), fill="white", anchor="lm")
    d.text((W - M, (TOP - 24) // 2), "FormScan · Guide d'utilisation", font=font(24), fill=(190, 220, 245), anchor="rm")
    img.paste(shot, (sx, sy))
    d.rectangle((sx - 1, sy - 1, sx + shot.width, sy + shot.height), outline=(200, 212, 226), width=2)
    tgt = [(n, (b[0] + sx, b[1] + sy, b[2] + sx, b[3] + sy), t, left) for n, ((b, t), left) in
           enumerate(zip(raw, left_side), 1)]
    fbody = font(26)
    places = {}
    for side in (True, False):
        group = [(n, b, t) for n, b, t, l in tgt if l == side]
        if not group:
            continue
        hs = [len(wrap(d, t, fbody, PANEL - 90)) * 36 + 34 for _, _, t in group]
        px = M if side else sx + shot.width + GAP
        for (n, _, _), y, h in zip(group, place(group, hs, TOP, H - M), hs):
            places[n] = (px, int(y), px + PANEL, int(y + h))
    for n, (x0, y0, x1, y1), _, _ in tgt:
        d.rounded_rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), radius=12, outline="white", width=9)
        d.rounded_rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), radius=12, outline=ORANGE, width=5)
    boxes = [b for _, b, _, _ in tgt]
    for n, box, _, left in tgt:
        x0, y0, x1, y1 = box
        bx0, by0, bx1, by1 = places[n]
        end_y = (by0 + by1) / 2
        ys_ = min(max(end_y, y0 + 10), y1 - 10)
        if left:
            gut = sx - GAP / 2
            pts = [(x0 - 6, ys_), (gut, ys_), (gut, end_y), (bx1, end_y)]
        else:
            gut = sx + shot.width + GAP / 2
            way = [o for o in boxes if o is not box and o[0] > x1 and o[1] - 10 < ys_ < o[3] + 10]
            if way:  # another frame on the way: go round it underneath
                low = max(o[3] for o in way) + 22
                mid = (x0 + x1) / 2
                pts = [(mid, y1 + 6), (mid, low), (gut, low), (gut, end_y), (bx0, end_y)]
            else:
                pts = [(x1 + 6, ys_), (gut, ys_), (gut, end_y), (bx0, end_y)]
        d.line(pts, fill="white", width=9, joint="curve")
        d.line(pts, fill=ORANGE, width=4, joint="curve")
        px_, py_ = pts[0]
        d.ellipse((px_ - 7, py_ - 7, px_ + 7, py_ + 7), fill=ORANGE, outline="white", width=2)
    for n, (x0, y0, x1, y1), text, _ in tgt:
        badge(d, x0 - 4, y0 - 4, n)
        bx0, by0, bx1, by1 = places[n]
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=16, fill="white", outline=ORANGE, width=3)
        badge(d, bx0 + 38, by0 + 36, n, r=20)
        for i, line in enumerate(wrap(d, text, fbody, PANEL - 90)):
            d.text((bx0 + 72, by0 + 16 + i * 36), line, font=fbody, fill=INK)
    img.save(OUT / f"{fname}.png", optimize=True)
    return img


rects = json.loads((SRC / "rects.json").read_text(encoding="utf-8"))
def union(r, keys, name):
    xs = [r[k] for k in keys]
    x0, y0 = min(a[0] for a in xs), min(a[1] for a in xs)
    r[name] = [x0, y0, max(a[0] + a[2] for a in xs) - x0, max(a[1] + a[3] for a in xs) - y0]


union(rects["step2"], ("folder", "files", "drop"), "add")
union(rects["step6"], ("code", "copy"), "codecopy")
c = rects["step3"]
xs = [c[k] for k in ("excel", "word", "pdf")]
c["cards"] = [xs[0][0], xs[0][1], xs[2][0] + xs[2][2] - xs[0][0], xs[0][3]]
pages = [make(s, f, t, items, rects[s]) for s, f, t, items in STEPS]
pdf = [p.convert("RGB") for p in pages]
pdf[0].save(OUT / "Guide FormScan.pdf", save_all=True, append_images=pdf[1:], resolution=150)
print("ok", [f for _, f, _, _ in STEPS])
