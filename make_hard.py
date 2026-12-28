"""Hard test forms: a blank template + N filled forms photographed badly.

Each filled form has different answers (Tunisian names, addresses, amounts...), written fast and
messy, with a crossed-out word on some fields, then photographed with perspective, rotation,
uneven light, a shadow, blur, noise and JPEG artefacts.

Writes into the folder given (default: hard/):
  blank.png          the empty form (what the owner scans once to make the template)
  template.json      for each field: the tight box where the ANSWER goes (no label)
  form_<n>.jpg       the photos
  truth.json         the answers of every form
"""
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "hard"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 5
OUT.mkdir(parents=True, exist_ok=True)
random.seed(2026)

W, H = 1240, 1754
LABEL = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
TITLE = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44)
SMALL = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)
HANDS = ["C:/Windows/Fonts/segoepr.ttf", "C:/Windows/Fonts/segoesc.ttf", "C:/Windows/Fonts/Inkfree.ttf"]

FIELDS = [("nom", "Nom"), ("prenom", "Prénom"), ("date_naissance", "Date de naissance"),
          ("adresse", "Adresse"), ("ville", "Ville"), ("telephone", "Téléphone"),
          ("montant", "Montant"), ("objet", "Objet de la demande")]

NOMS = ["Ben Salah", "Trabelsi", "Gharbi", "Jebali", "Mejri", "Bouazizi", "Chaabane", "Ben Romdhane", "Hammami", "Ayari"]
PRENOMS = ["Amira", "Mohamed", "Yassine", "Rim", "Hédi", "Sonia", "Khalil", "Ines", "Mehdi", "Wafa"]
RUES = ["rue de l'Église", "avenue Habib Bourguiba", "rue Ibn Khaldoun", "rue de Marseille", "avenue de la Liberté",
        "rue El Jazira", "boulevard du 7 Novembre", "rue Mongi Slim"]
CITES = ["cité El Ghazela", "cité Ennasr", "El Menzah 6", "cité Olympique", "La Marsa", "cité El Khadra"]
VILLES = ["Ariana", "Tunis", "Sfax", "Sousse", "Nabeul", "Bizerte", "Monastir", "Kairouan", "Gabès", "Béja"]
OBJETS = ["Réparation du véhicule", "Remboursement des frais", "Changement d'adresse", "Ouverture de compte",
          "Attestation de travail", "Résiliation du contrat", "Duplicata de facture", "Prêt personnel"]


def answers():
    return {
        "nom": random.choice(NOMS),
        "prenom": random.choice(PRENOMS),
        "date_naissance": f"{random.randint(1, 28):02d}/{random.randint(1, 12):02d}/{random.randint(1955, 2005)}",
        "adresse": f"{random.randint(1, 120)} {random.choice(RUES)}, {random.choice(CITES)}",
        "ville": random.choice(VILLES),
        "telephone": f"{random.choice([2, 5, 9])}{random.randint(0, 9)} {random.randint(100, 999)} {random.randint(100, 999)}",
        "montant": f"{random.randint(1, 9)} {random.randint(100, 999)},{random.randint(0, 999):03d} DT",
        "objet": random.choice(OBJETS),
    }


def scrawl(text, ink):
    """Fast, bad handwriting: every letter wobbles, leans, changes size; letters crowd together."""
    font_path = random.choice(HANDS)
    base = random.randint(38, 48)
    layer = Image.new("RGBA", (len(text) * base + 200, 200), (0, 0, 0, 0))
    x, drift = 30, 0.0
    for ch in text:
        size = int(base * random.uniform(0.80, 1.20))
        f = ImageFont.truetype(font_path, size)
        g = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(g).text((size // 2, size // 3), ch, font=f, fill=ink,
                               stroke_width=random.choice([0, 0, 1]), stroke_fill=ink)
        g = g.rotate(random.uniform(-13, 13), resample=Image.BICUBIC)
        drift += random.uniform(-2.4, 2.4)
        layer.alpha_composite(g, (int(x) - size // 2, 50 + int(drift) + random.randint(-5, 5)))
        x += ImageDraw.Draw(g).textlength(ch, font=f) * random.uniform(0.68, 0.95)
    layer = layer.crop(layer.getbbox())
    slant = random.uniform(0.15, 0.38)
    w, h = layer.size
    return layer.transform((w + int(h * slant), h), Image.AFFINE, (1, slant, -h * slant, 0, 1, 0), Image.BICUBIC)


def draw_blank():
    page = Image.new("RGB", (W, H), (250, 248, 242))
    d = ImageDraw.Draw(page)
    d.text((W // 2, 110), "FICHE DE DEMANDE", font=TITLE, fill=(20, 20, 20), anchor="mm")
    d.text((W // 2, 160), "Société Tunisienne d'Assurances — formulaire N° 27-B", font=SMALL, fill=(60, 60, 60), anchor="mm")
    d.rectangle((70, 200, W - 70, 1460), outline=(60, 60, 60), width=3)
    boxes = {}
    y = 260
    for key, label in FIELDS:
        d.text((100, y), label + " :", font=LABEL, fill=(25, 25, 25))
        lx = 100 + int(d.textlength(label + " :", font=LABEL)) + 20
        d.line((lx, y + 48, W - 100, y + 48), fill=(120, 120, 120), width=2)
        boxes[key] = [lx + 4, y - 45, W - 95, y + 62]   # tight: the answer only, no label
        y += 150
    d.text((100, 1520), "Signature :", font=LABEL, fill=(25, 25, 25))
    d.text((W - 420, 1520), "Date : ___ / ___ / ______", font=LABEL, fill=(25, 25, 25))
    for i in range(0, W, 155):  # a printed footer gives the aligner more points
        d.text((80 + i, 1680), "STA-27B", font=SMALL, fill=(150, 150, 150))
    return page, boxes


def fill(page, boxes, ans):
    page = page.copy()
    for key, _ in FIELDS:
        x0, y0, x1, y1 = boxes[key]
        ink = random.choice([(25, 45, 140, 255), (20, 20, 30, 255), (30, 60, 160, 230), (60, 20, 90, 240)])
        x = x0 + 8 + random.randint(0, 30)
        y = y0 + 15
        if random.random() < 0.3:  # a wrong start crossed out
            wrong = scrawl(ans[key][: random.randint(3, 6)], ink)
            page.paste(wrong, (x, y), wrong)
            ImageDraw.Draw(page).line((x - 4, y + wrong.height // 2 + 4, x + wrong.width + 4, y + wrong.height // 2 - 6),
                                      fill=ink[:3], width=4)
            x += wrong.width + 22
        img = scrawl(ans[key], ink).rotate(random.uniform(-3, 3), resample=Image.BICUBIC, expand=True)
        # keep inside the box, but let it touch the line like real writing
        img.thumbnail((x1 - x - 5, (y1 - y0) + 10))
        page.paste(img, (x, y + random.randint(-10, 8)), img)
    return page


def photograph(page):
    """Phone photo: perspective, rotation, background, uneven light, shadow, blur, noise, JPEG."""
    import cv2

    src = np.array(page)
    bw, bh = int(W * 1.25), int(H * 1.2)
    j = lambda a: random.uniform(-a, a)  # noqa: E731
    dst = np.float32([[bw * .1 + j(50), bh * .08 + j(50)], [bw * .9 + j(50), bh * .08 + j(50)],
                      [bw * .92 + j(60), bh * .93 + j(40)], [bw * .08 + j(60), bh * .92 + j(40)]])
    Mp = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]), dst)
    bg = np.full((bh, bw, 3), (random.randint(60, 120), random.randint(50, 100), random.randint(40, 80)), np.uint8)
    warped = cv2.warpPerspective(src, Mp, (bw, bh), dst=bg, borderMode=cv2.BORDER_TRANSPARENT)
    # light falling off + a soft shadow band (a hand or the phone)
    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
    light = 0.70 + 0.35 * (xx / bw) * random.choice([1, -1]) % 1.0
    light = np.clip(0.62 + 0.38 * np.cos((xx / bw - random.random()) * 2) * np.cos((yy / bh - random.random()) * 1.5), .55, 1.0)
    cx, ang = random.uniform(.2, .8) * bw, random.uniform(-.6, .6)
    shadow = 1 - 0.30 * np.exp(-(((xx - cx) * np.cos(ang) + (yy - bh / 2) * np.sin(ang)) / (bw * .08)) ** 2)
    img = np.clip(warped.astype(np.float32) * (light * shadow)[..., None], 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), random.uniform(0.9, 1.6))
    img = np.clip(img + np.random.normal(0, random.uniform(5, 10), img.shape), 0, 255).astype(np.uint8)
    out = Image.fromarray(img).resize((int(bw * .8), int(bh * .8)), Image.BILINEAR)  # phone resolution
    return out


if __name__ == "__main__":
    blank, boxes = draw_blank()
    blank.save(OUT / "blank.png")
    (OUT / "template.json").write_text(json.dumps(
        {"size": [W, H], "fields": {k: {"label": lbl, "box": boxes[k]} for k, lbl in FIELDS}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    truth = {}
    for n in range(N):
        ans = answers()
        photograph(fill(blank, boxes, ans)).save(OUT / f"form_{n}.jpg", quality=random.randint(60, 75))
        truth[f"form_{n}.jpg"] = ans
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{N} hard forms written to {OUT}")
