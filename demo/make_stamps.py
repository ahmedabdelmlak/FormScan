"""Stamps on documents (owner 2026-11-21: « can the program handle every stamp? » -> test it, GPU).
Round / rectangular / « PAYÉ » / signature, blue / red / violet, faded or strong, ON the values that matter (totals,
invoice number, date, client, the filled values of a form). A stamp carries its own digits (MF, phone, date) that must
not be taken for the document's. Ink is multiplied on the page (what is under it stays visible, like real ink).
Nothing real: fictional companies.
python demo/make_stamps.py -> demo/tampons/<layout>/copie_0N.pdf + truth.json   (test: tools/test_labels.py F gpu tampons)

S1_Facture_rond_total    round blue stamp on the totals box, on every copy (the 1st too)
S2_Facture_rect_entete   red rectangular stamp (name + MF + phone) on the invoice number / date
S3_Facture_paye          big « PAYÉ » / « DUPLICATA » across the table + a signature on the totals
S4_Facture_mixte         1st clean, then 1 to 3 stamps anywhere, faded or strong
S5_Fiche_rond            form: round stamp on the filled values
S6_Fiche_signature       form: stamp + signature on « Fait à … le … »
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from make_form_labels import pointilles, rares as fiche  # noqa: E402
from make_labels import abreviations, libelle_dessus, plusieurs, rares as facture  # noqa: E402
from make_variety import W, font, scanned  # noqa: E402

OUT = Path(__file__).parent / "tampons"
COLORS = [(35, 60, 175), (190, 30, 45), (110, 40, 140)]
NAMES = ["SOCIÉTÉ KAPPA SARL", "IOTA DISTRIBUTION", "ATELIER LAMBDA", "SIGMA SERVICES"]


def stamp_ids(rng):
    return (f"MF {rng.randint(1000000, 9999999)}{rng.choice('ABCDEFGH')}/A/M/000",
            f"Tél {rng.choice([71, 73, 74])} {rng.randint(100, 999)} {rng.randint(100, 999)}")


def round_stamp(rng, color):
    s = 360
    im = Image.new("RGB", (s, s), "white")
    d = ImageDraw.Draw(im)
    c = s / 2
    d.ellipse((8, 8, s - 8, s - 8), outline=color, width=7)
    d.ellipse((58, 58, s - 58, s - 58), outline=color, width=3)
    ring = f"★ {rng.choice(NAMES)} ★ SFAX ".upper()
    f = font("arialbd.ttf", 26)
    for i, ch in enumerate(ring):
        a = -math.pi / 2 + 2 * math.pi * i / len(ring)
        g = Image.new("L", (40, 40), 0)
        ImageDraw.Draw(g).text((20, 20), ch, font=f, fill=255, anchor="mm")
        g = g.rotate(-math.degrees(a) - 90, resample=Image.BICUBIC)
        x, y = c + 148 * math.cos(a) - 20, c + 148 * math.sin(a) - 20
        im.paste(Image.new("RGB", (40, 40), color), (int(x), int(y)), g)
    mf, tel = stamp_ids(rng)
    d.text((c, c - 38), mf, font=font("arialbd.ttf", 22), fill=color, anchor="mm")
    d.text((c, c), tel, font=font("arialbd.ttf", 24), fill=color, anchor="mm")
    d.text((c, c + 40), f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026", font=font("arialbd.ttf", 26),
           fill=color, anchor="mm")
    return im


def rect_stamp(rng, color):
    mf, tel = stamp_ids(rng)
    lines = [rng.choice(NAMES), mf, tel]
    im = Image.new("RGB", (560, 190), "white")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, 554, 184), radius=18, outline=color, width=6)
    for i, t in enumerate(lines):
        d.text((280, 45 + 50 * i), t, font=font("arialbd.ttf", 34 if i == 0 else 28), fill=color, anchor="mm")
    return im


def word_stamp(rng, color):
    word = rng.choice(["PAYÉ", "DUPLICATA", "COPIE", "REÇU"])
    f = font("arialbd.ttf", 130)
    w = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(word, font=f)) + 80
    im = Image.new("RGB", (w, 210), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((6, 6, w - 6, 204), outline=color, width=10)
    d.text((w / 2, 105), word, font=f, fill=color, anchor="mm")
    return im


def signature(rng, color=(25, 45, 140)):
    im = Image.new("RGB", (460, 200), "white")
    d = ImageDraw.Draw(im)
    pts, x, y = [], 20.0, 120.0
    for _ in range(70):
        x += rng.uniform(2, 9)
        y += rng.uniform(-22, 22)
        y = min(180, max(20, y))
        pts.append((x, y))
    d.line(pts, fill=color, width=5, joint="curve")
    d.line([(30, 160), (420, rng.uniform(60, 150))], fill=color, width=4)
    return im


def put(page, st, center, angle, alpha, rng):
    """Ink: the stamp turned, faded (alpha), a few holes (dry ink), multiplied on the page."""
    st = st.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")
    a = np.asarray(st).astype(np.float32)
    holes = np.random.default_rng(rng.randint(0, 10**6)).random(a.shape[:2]) < 0.12
    a[holes] = 255
    a = 255 - (255 - a) * alpha
    st = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    layer = Image.new("RGB", page.size, "white")
    layer.paste(st, (int(center[0] - st.width / 2), int(center[1] - st.height / 2)))
    return ImageChops.multiply(page, layer)


def ink_bottom(im):
    g = np.asarray(im.convert("L"))
    rows = np.where((g[:, W // 2:] < 150).sum(1) > 3)[0]
    return int(rows[-1]) if len(rows) else 1800


def targets(im):
    b = ink_bottom(im)
    return {"total": (1240, b - 40), "entete": (W - 330, 170), "client": (430, 310), "milieu": (W / 2, (500 + b - 250) / 2)}


def s1(im, rng, c):
    return [(round_stamp(rng, COLORS[0]), targets(im)["total"], rng.uniform(-25, 25), rng.uniform(0.6, 0.95))]


def s2(im, rng, c):
    return [(rect_stamp(rng, COLORS[1]), targets(im)["entete"], rng.uniform(-12, 12), rng.uniform(0.6, 0.95))]


def s3(im, rng, c):
    t = targets(im)
    return [(word_stamp(rng, rng.choice(COLORS)), t["milieu"], rng.uniform(15, 35), rng.uniform(0.45, 0.8)),
            (signature(rng), (t["total"][0] + 60, t["total"][1] - 40), rng.uniform(-10, 10), 0.9)]


def s4(im, rng, c):
    if c == 0:
        return []
    t = targets(im)
    makers = [round_stamp, rect_stamp, word_stamp, lambda r, col: signature(r)]
    return [(rng.choice(makers)(rng, rng.choice(COLORS)), t[k], rng.uniform(-30, 30), rng.uniform(0.4, 0.95))
            for k in rng.sample(list(t), rng.randint(1, 3))]


def s5(im, rng, c):
    return [(round_stamp(rng, rng.choice(COLORS)), (rng.uniform(600, 900), rng.uniform(430, 620)),
             rng.uniform(-30, 30), rng.uniform(0.55, 0.9))]


def s6(im, rng, c):
    return [(round_stamp(rng, rng.choice(COLORS)), (rng.uniform(650, 850), 640), rng.uniform(-30, 30),
             rng.uniform(0.55, 0.9)),
            (signature(rng), (rng.uniform(350, 500), 640), rng.uniform(-10, 10), 0.9)]


PLANS = {"S1_Facture_rond_total": (facture, s1), "S2_Facture_rect_entete": (abreviations, s2),
         "S3_Facture_paye": (plusieurs, s3), "S4_Facture_mixte": (libelle_dessus, s4),
         "S5_Fiche_rond": (fiche, s5), "S6_Fiche_signature": (pointilles, s6)}


def main():
    truth = {}
    for k, (folder, (fn, plan)) in enumerate(PLANS.items()):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(5):
            rng = random.Random(97000 + 100 * k + c)
            im, tr = fn(rng)
            im = im.convert("RGB")
            for st, at, ang, alpha in plan(im, rng, c):
                im = put(im, st, at, ang, alpha, rng)
            name = f"copie_{c + 1:02d}"
            scanned(im, rng).save(dd / f"{name}.pdf", resolution=200)
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
