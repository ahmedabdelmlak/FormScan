"""Hard stamps (owner 2026-11-21: « dense complicated stamps with numbers, symbols and logos that have nothing to do
with the document, like another office putting its stamp; several per page; grey scans; can LFM say where the
stamps are and how many »). Nothing real: fictional offices and companies.
python demo/make_stamps2.py -> demo/tampons2/<layout>/copie_0N.pdf + truth.json
truth: the usual header/totals + "stamps": [[x1, y1, x2, y2] page fractions, ...] (what LFM should find)

G1_Facture_gris_bureau     grey scan, a dense round office stamp (emblem, N° d'arrivée, date) on the totals / number
G2_Facture_gris_plusieurs  grey scan, 2 to 3 dense stamps anywhere (office + rectangle with barcode + logo stamp)
G3_Facture_couleur_dense   colour scan, 2 to 3 dense stamps, one always on the invoice number / date
G4_Fiche_gris              form, grey scan, a dense stamp on the filled values
G5_Fiche_noire_plusieurs   form, colour scan but BLACK ink stamps, 2 to 3
G6_Facture_1re_tamponnee   grey scan, the 1st document stamped too (2 stamps), then 1 to 3
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from make_form_labels import rares as fiche  # noqa: E402
from make_labels import abreviations, anglais, plusieurs, rares as facture  # noqa: E402
from make_variety import W, font, scanned  # noqa: E402

OUT = Path(__file__).parent / "tampons2"
INKS = [(35, 60, 175), (190, 30, 45), (110, 40, 140), (20, 110, 70)]
BLACK = (30, 30, 35)
OFFICES = ["MINISTÈRE DE L'ÉQUIPEMENT", "MUNICIPALITÉ DE KÉLIBIA", "OFFICE NATIONAL DES POSTES", "RECETTE DES FINANCES",
           "DIRECTION RÉGIONALE DE LA SANTÉ", "TRIBUNAL DE PREMIÈRE INSTANCE"]
SYMBOLS = "★ ✓ № ® © § ◆ ● ✚ ☎"


def ring_text(im, text, c, r, color, size=24):
    f = font("arialbd.ttf", size)
    for i, ch in enumerate(text):
        a = -math.pi / 2 + 2 * math.pi * i / len(text)
        g = Image.new("L", (44, 44), 0)
        ImageDraw.Draw(g).text((22, 22), ch, font=f, fill=255, anchor="mm")
        g = g.rotate(-math.degrees(a) - 90, resample=Image.BICUBIC)
        im.paste(Image.new("RGB", (44, 44), color), (int(c + r * math.cos(a) - 22), int(c + r * math.sin(a) - 22)), g)


def emblem(d, cx, cy, r, color, rng):
    """A logo that means nothing: star, crescent-like arcs, a building, rays, a shield."""
    kind = rng.randrange(4)
    if kind == 0:
        pts = [(cx + (r if i % 2 == 0 else r * 0.42) * math.cos(math.pi / 2 + i * math.pi / 5),
                cy - (r if i % 2 == 0 else r * 0.42) * math.sin(math.pi / 2 + i * math.pi / 5)) for i in range(10)]
        d.polygon(pts, outline=color, width=4)
    elif kind == 1:
        d.arc((cx - r, cy - r, cx + r, cy + r), 40, 320, fill=color, width=6)
        d.ellipse((cx - r * 0.3, cy - r * 0.3, cx + r * 0.3, cy + r * 0.3), outline=color, width=4)
    elif kind == 2:
        d.polygon([(cx - r, cy - r * 0.2), (cx, cy - r), (cx + r, cy - r * 0.2)], outline=color, width=4)
        for k in range(5):
            x = cx - r * 0.8 + k * r * 0.4
            d.line((x, cy - r * 0.1, x, cy + r * 0.7), fill=color, width=5)
        d.line((cx - r, cy + r * 0.8, cx + r, cy + r * 0.8), fill=color, width=5)
    else:
        d.polygon([(cx - r * 0.8, cy - r), (cx + r * 0.8, cy - r), (cx + r * 0.8, cy + r * 0.2), (cx, cy + r),
                   (cx - r * 0.8, cy + r * 0.2)], outline=color, width=4)
        d.line((cx - r * 0.8, cy - r * 0.2, cx + r * 0.8, cy - r * 0.2), fill=color, width=3)
        d.text((cx, cy + r * 0.25), rng.choice("ABKMRT"), font=font("arialbd.ttf", int(r * 0.8)), fill=color, anchor="mm")


def office_stamp(rng, color):
    s = 420
    im = Image.new("RGB", (s, s), "white")
    d = ImageDraw.Draw(im)
    c = s / 2
    d.ellipse((6, 6, s - 6, s - 6), outline=color, width=8)
    d.ellipse((22, 22, s - 22, s - 22), outline=color, width=2)
    d.ellipse((72, 72, s - 72, s - 72), outline=color, width=3)
    ring_text(im, f"{rng.choice(OFFICES)} ✦ BUREAU D'ORDRE ✦ ", c, 172, color)
    emblem(d, c, c - 62, 38, color, rng)
    d.text((c, c + 2), "ARRIVÉE", font=font("arialbd.ttf", 30), fill=color, anchor="mm")
    d.text((c, c + 40), f"N° {rng.randint(100, 99999)}/{rng.choice(['A', 'B', 'BO'])}", font=font("arialbd.ttf", 26),
           fill=color, anchor="mm")
    d.text((c, c + 76), f"Le {rng.randint(1, 28):02d}.{rng.randint(1, 12):02d}.{rng.randint(2024, 2027)}",
           font=font("arialbd.ttf", 24), fill=color, anchor="mm")
    d.text((c, c + 108), " ".join(rng.sample(SYMBOLS.split(), 3)), font=font("seguisym.ttf", 22), fill=color, anchor="mm")
    return im


def barcode_stamp(rng, color):
    im = Image.new("RGB", (620, 270), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((5, 5, 615, 265), outline=color, width=6)
    d.rectangle((15, 15, 605, 255), outline=color, width=2)
    lines = [f"REÇU LE : {rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2024, 2027)}  à {rng.randint(8, 17)}h{rng.randint(0, 59):02d}",
             f"N° ENR. : {rng.randint(2020, 2027)}/{rng.randint(10000, 99999)}   CODE : {rng.choice('ABCDXZ')}{rng.choice('KQWY')}-{rng.randint(10, 99)}/{rng.choice('BCDF')}",
             f"VISA : ________   RÉF. {rng.randint(100, 999)}-{rng.randint(1000, 9999)} § {rng.randint(1, 9)}"]
    for i, t in enumerate(lines):
        d.text((30, 32 + 46 * i), t, font=font("arialbd.ttf", 27), fill=color)
    x = 30
    while x < 590:  # a barcode-like strip
        w = rng.choice([2, 3, 5, 7])
        d.rectangle((x, 180, x + w, 245), fill=color)
        x += w + rng.choice([2, 3, 4, 6])
    return im


def logo_stamp(rng, color):
    im = Image.new("RGB", (520, 300), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((6, 6, 514, 294), outline=color, width=7)
    emblem(d, 120, 150, 70, color, rng)
    name = rng.choice(["SARL OMÉGA LOGISTIQUE", "STÉ DELTA-TRANS", "CABINET NOUR & ASSOCIÉS", "AGENCE ZÉNITH"])
    d.text((330, 95), name.split()[0], font=font("arialbd.ttf", 40), fill=color, anchor="mm")
    d.text((330, 140), " ".join(name.split()[1:]), font=font("arialbd.ttf", 28), fill=color, anchor="mm")
    d.text((330, 185), f"RC B{rng.randint(1000000, 9999999)}", font=font("arialbd.ttf", 24), fill=color, anchor="mm")
    d.text((330, 222), f"☎ {rng.randint(70, 79)} {rng.randint(100, 999)} {rng.randint(100, 999)} ✉ {rng.randint(1000, 9999)}",
           font=font("seguisym.ttf", 24), fill=color, anchor="mm")
    return im


def signature(rng, color):
    im = Image.new("RGB", (460, 200), "white")
    d = ImageDraw.Draw(im)
    pts, x, y = [], 20.0, 120.0
    for _ in range(70):
        x += rng.uniform(2, 9)
        y = min(180, max(20, y + rng.uniform(-22, 22)))
        pts.append((x, y))
    d.line(pts, fill=color, width=5, joint="curve")
    return im


MAKERS = [office_stamp, barcode_stamp, logo_stamp]


def put(page, st, center, angle, alpha, rng):
    """The stamp turned, faded, dry ink holes, multiplied on the page; returns (page, its box in page fractions)."""
    st = st.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")
    a = np.asarray(st).astype(np.float32)
    a[np.random.default_rng(rng.randint(0, 10**6)).random(a.shape[:2]) < 0.1] = 255
    a = 255 - (255 - a) * alpha
    st = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    x, y = int(center[0] - st.width / 2), int(center[1] - st.height / 2)
    layer = Image.new("RGB", page.size, "white")
    layer.paste(st, (x, y))
    ink = np.where(np.asarray(st.convert("L")) < 235)
    Wp, Hp = page.size
    box = [max(0, x + ink[1].min()) / Wp, max(0, y + ink[0].min()) / Hp,
           min(Wp, x + ink[1].max()) / Wp, min(Hp, y + ink[0].max()) / Hp]
    return ImageChops.multiply(page, layer), [round(v, 4) for v in box]


def ink_bottom(im):
    g = np.asarray(im.convert("L"))
    rows = np.where((g[:, W // 2:] < 150).sum(1) > 3)[0]
    return int(rows[-1]) if len(rows) else 1800


def spots(im):
    b = ink_bottom(im)
    return {"total": (1240, b - 60), "numero": (W - 330, 180), "client": (430, 320), "milieu": (W / 2, (500 + b - 250) / 2),
            "bas": (420, b - 40)}


def stamps(im, rng, where, n, color=None):
    out = []
    for k in where[:n]:
        mk = rng.choice(MAKERS)
        out.append((mk(rng, color or rng.choice(INKS)), spots(im)[k] if isinstance(k, str) else k,
                    rng.uniform(-35, 35), rng.uniform(0.6, 0.95)))
    return out


def g1(im, rng, c):
    return [(office_stamp(rng, rng.choice(INKS)), spots(im)[rng.choice(["total", "numero"])], rng.uniform(-30, 30),
             rng.uniform(0.6, 0.95))]


def g2(im, rng, c):
    return stamps(im, rng, rng.sample(list(spots(im)), 3), rng.randint(2, 3))


def g3(im, rng, c):
    rest = [k for k in spots(im) if k != "numero"]
    return stamps(im, rng, ["numero"] + rng.sample(rest, 2), rng.randint(2, 3))


def g4(im, rng, c):
    return stamps(im, rng, [(rng.uniform(600, 900), rng.uniform(430, 620))], 1)


def g5(im, rng, c):
    pts = [(rng.uniform(600, 950), rng.uniform(380, 700)), (rng.uniform(300, 1300), rng.uniform(800, 1400)),
           (rng.uniform(900, 1400), rng.uniform(250, 500))]
    return stamps(im, rng, pts, rng.randint(2, 3), color=BLACK)


def g6(im, rng, c):
    return stamps(im, rng, rng.sample(list(spots(im)), 3), 2 if c == 0 else rng.randint(1, 3))


# (document, stamps, grey scan)
PLANS = {"G1_Facture_gris_bureau": (facture, g1, True), "G2_Facture_gris_plusieurs": (abreviations, g2, True),
         "G3_Facture_couleur_dense": (plusieurs, g3, False), "G4_Fiche_gris": (fiche, g4, True),
         "G5_Fiche_noire_plusieurs": (fiche, g5, False), "G6_Facture_1re_tamponnee": (anglais, g6, True)}


def main():
    truth = {}
    for k, (folder, (fn, plan, grey)) in enumerate(PLANS.items()):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(5):
            rng = random.Random(96000 + 100 * k + c)
            im, tr = fn(rng)
            im, boxes = im.convert("RGB"), []
            for st, at, ang, alpha in ([] if (folder.startswith("G1") and c == 0) or
                                       (folder.startswith(("G2", "G3", "G4", "G5")) and c == 0) else plan(im, rng, c)):
                im, b = put(im, st, at, ang, alpha, rng)
                boxes.append(b)
            im = scanned(im, rng)
            if grey:
                im = im.convert("L").convert("RGB")  # a scanner set to grey: no colour left to tell a stamp by
            name = f"copie_{c + 1:02d}"
            im.save(dd / f"{name}.pdf", resolution=200)
            tr["stamps"] = boxes
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
