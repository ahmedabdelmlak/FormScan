"""Hard forms v2: the 8 text fields + a 3-choice checkbox group + a 3-row table.

About a quarter of the names and streets are NOT in data/tn_lists.json, to check that the database
correction does not "correct" a name that was right. Same bad handwriting and bad photo as v1.
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from make_hard import HANDS, LABEL, SMALL, TITLE, H, W, photograph, scrawl  # noqa: F401
from lexicon import LISTS

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "hard2"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 8
OUT.mkdir(parents=True, exist_ok=True)
random.seed(77)

TEXT = [("nom", "Nom"), ("prenom", "Prénom"), ("date_naissance", "Date de naissance"), ("adresse", "Adresse"),
        ("ville", "Ville"), ("telephone", "Téléphone"), ("montant", "Montant"), ("objet", "Objet de la demande")]
CHOICES = ["Célibataire", "Marié(e)", "Divorcé(e)"]
COLS = [("designation", "Désignation", 620), ("quantite", "Qté", 140), ("prix", "Montant", 260)]
NOT_IN_DB_NOMS = ["Zarrouk", "Bouhafs", "Meddeb", "Kooli", "Lakhoua", "Gueddiche", "Ennaifer", "Snoussi"]
NOT_IN_DB_PRENOMS = ["Lazhar", "Dalenda", "Mongia", "Rafik", "Fadhel", "Hayet"]
NOT_IN_DB_RUES = ["rue des Orangers", "rue Ali Bach Hamba", "rue du Jasmin", "avenue de l'Indépendance"]
ITEMS = ["Vidange moteur", "Plaquettes de frein", "Pneu avant", "Batterie", "Main d'oeuvre", "Filtre à air",
         "Rétroviseur", "Courroie"]
OBJETS = ["Réparation du véhicule", "Remboursement des frais", "Changement d'adresse", "Ouverture de compte",
          "Attestation de travail", "Résiliation du contrat", "Duplicata de facture", "Prêt personnel"]


def answers():
    out_db = random.random() < 0.25
    rue = random.choice(NOT_IN_DB_RUES if random.random() < 0.25 else LISTS["rues"])
    a = {
        "nom": random.choice(NOT_IN_DB_NOMS) if out_db else random.choice(LISTS["noms"]),
        "prenom": random.choice(NOT_IN_DB_PRENOMS) if random.random() < 0.25 else random.choice(LISTS["prenoms"]),
        "date_naissance": f"{random.randint(1, 28):02d}/{random.randint(1, 12):02d}/{random.randint(1955, 2005)}",
        "adresse": f"{random.randint(1, 120)} {rue}, {random.choice(LISTS['quartiers'])}",
        "ville": random.choice(LISTS["lieux"][:40]),
        "telephone": f"{random.choice([2, 5, 9])}{random.randint(0, 9)} {random.randint(100, 999)} {random.randint(100, 999)}",
        "montant": f"{random.randint(1, 9)} {random.randint(100, 999)},{random.randint(0, 999):03d} DT",
        "objet": random.choice(OBJETS),
        "situation": random.choice(CHOICES),
    }
    filled = random.randint(1, 3)
    for r in range(3):
        for key, _, _ in COLS:
            a[f"t{r + 1}_{key}"] = ""
        if r < filled:
            a[f"t{r + 1}_designation"] = random.choice(ITEMS)
            a[f"t{r + 1}_quantite"] = str(random.randint(1, 4))
            a[f"t{r + 1}_prix"] = f"{random.randint(15, 480)},{random.randint(0, 999):03d}"
    return a


def draw_blank():
    page = Image.new("RGB", (W, H), (250, 248, 242))
    d = ImageDraw.Draw(page)
    d.text((W // 2, 90), "FICHE DE DEMANDE", font=TITLE, fill=(20, 20, 20), anchor="mm")
    d.text((W // 2, 135), "Société Tunisienne d'Assurances — formulaire N° 31-C", font=SMALL, fill=(60, 60, 60), anchor="mm")
    fields = {}
    y = 200
    for key, label in TEXT:
        d.text((90, y), label + " :", font=LABEL, fill=(25, 25, 25))
        lx = 90 + int(d.textlength(label + " :", font=LABEL)) + 20
        d.line((lx, y + 46, W - 90, y + 46), fill=(120, 120, 120), width=2)
        fields[key] = {"type": "text", "label": label, "box": [lx + 4, y - 40, W - 85, y + 58]}
        y += 112
    # checkbox group
    d.text((90, y), "Situation familiale :", font=LABEL, fill=(25, 25, 25))
    opts, x = {}, 420
    for c in CHOICES:
        d.rectangle((x, y - 2, x + 34, y + 32), outline=(30, 30, 30), width=3)
        d.text((x + 48, y), c, font=LABEL, fill=(25, 25, 25))
        opts[c] = [x, y - 2, x + 34, y + 32]
        x += 270
    fields["situation"] = {"type": "choice", "label": "Situation familiale", "options": opts}
    y += 80
    # table
    d.text((90, y), "Détail des frais :", font=LABEL, fill=(25, 25, 25))
    y += 45
    x0, row_h = 90, 78
    xs = [x0]
    for _, _, w in COLS:
        xs.append(xs[-1] + w)
    d.rectangle((x0, y, xs[-1], y + 50 + 3 * row_h), outline=(30, 30, 30), width=3)
    d.line((x0, y + 50, xs[-1], y + 50), fill=(30, 30, 30), width=3)
    for i, (key, label, w) in enumerate(COLS):
        d.text((xs[i] + 12, y + 10), label, font=LABEL, fill=(25, 25, 25))
        if i:
            d.line((xs[i], y, xs[i], y + 50 + 3 * row_h), fill=(30, 30, 30), width=3)
    for r in range(3):
        top = y + 50 + r * row_h
        if r:
            d.line((x0, top, xs[-1], top), fill=(90, 90, 90), width=2)
        for i, (key, label, w) in enumerate(COLS):
            fields[f"t{r + 1}_{key}"] = {"type": "cell", "label": f"Ligne {r + 1} · {label}",
                                         "box": [xs[i] + 6, top + 5, xs[i + 1] - 6, top + row_h - 5]}
    d.text((90, H - 150), "Signature :", font=LABEL, fill=(25, 25, 25))
    for i in range(0, W, 155):
        d.text((80 + i, H - 70), "STA-31C", font=SMALL, fill=(150, 150, 150))
    return page, fields


def mark(page, box):
    """A tick, a cross or a filled dot, a bit off-centre, sometimes going over the edge."""
    d = ImageDraw.Draw(page)
    x0, y0, x1, y1 = box
    ink = random.choice([(25, 45, 140), (20, 20, 30), (40, 60, 170)])
    ox, oy = random.randint(-8, 8), random.randint(-8, 8)
    kind = random.choice(["x", "v", "dot", "x"])
    w = random.randint(3, 6)
    if kind == "x":
        d.line((x0 + 2 + ox, y0 + 2 + oy, x1 + 6 + ox, y1 + 4 + oy), fill=ink, width=w)
        d.line((x1 + 2 + ox, y0 + oy, x0 + ox, y1 + 6 + oy), fill=ink, width=w)
    elif kind == "v":
        d.line((x0 + 4 + ox, (y0 + y1) // 2 + oy, (x0 + x1) // 2 + ox, y1 + oy), fill=ink, width=w)
        d.line(((x0 + x1) // 2 + ox, y1 + oy, x1 + 14 + ox, y0 - 12 + oy), fill=ink, width=w)
    else:
        d.ellipse((x0 + 8 + ox, y0 + 8 + oy, x1 - 6 + ox, y1 - 6 + oy), fill=ink)


def fill(blank, fields, ans):
    page = blank.copy()
    for key, f in fields.items():
        if f["type"] == "choice":
            mark(page, f["options"][ans[key]])
            continue
        val = ans[key]
        if not val:
            continue
        x0, y0, x1, y1 = f["box"]
        ink = random.choice([(25, 45, 140, 255), (20, 20, 30, 255), (30, 60, 160, 230), (60, 20, 90, 240)])
        x, y = x0 + 6 + random.randint(0, 20), y0 + (14 if f["type"] == "text" else 2)
        if f["type"] == "text" and random.random() < 0.3:
            wrong = scrawl(val[: random.randint(3, 6)], ink)
            page.paste(wrong, (x, y), wrong)
            ImageDraw.Draw(page).line((x - 4, y + wrong.height // 2 + 4, x + wrong.width + 4, y + wrong.height // 2 - 6),
                                      fill=ink[:3], width=4)
            x += wrong.width + 22
        img = scrawl(val, ink).rotate(random.uniform(-3, 3), resample=Image.BICUBIC, expand=True)
        img.thumbnail((x1 - x - 5, (y1 - y0) + (10 if f["type"] == "text" else -4)))
        page.paste(img, (x, y + random.randint(-6, 6)), img)
    return page


if __name__ == "__main__":
    blank, fields = draw_blank()
    blank.save(OUT / "blank.png")
    (OUT / "template.json").write_text(json.dumps({"size": [W, H], "fields": fields}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    truth = {}
    for n in range(N):
        a = answers()
        photograph(fill(blank, fields, a)).save(OUT / f"form_{n}.jpg", quality=random.randint(60, 75))
        truth[f"form_{n}.jpg"] = a
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{N} forms v2 written to {OUT}")
