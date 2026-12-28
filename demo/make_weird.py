"""Documents that look like NO real invoice or form (owner 2026-11-20: « Stadium : Raduss, Age : Dinosaur — random
text, to see if FormScan writes what it sees or has hard-coded habits »). Random labels, random values, odd columns
and odd totals names. Nothing real.
python demo/make_weird.py -> demo/bizarre/<layout>/copie_0N.pdf + truth.json  (test: tools/test_labels.py F gpu bizarre)

W1_Facture_bizarre   an invoice whose every label is nonsense; table « Thing | How many | Each costs | Damage »;
                     totals « Sub-banana / Moon tax 19 % / Pebble / Final scream »
W2_Facture_melange   random words in French / English / made-up, no « N° », no « Date », no « Client »
W3_Fiche_bizarre     a form: « Planet of birth », « Number of legs », « Colour of Tuesday », « Secret sauce »
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_labels import table_and_totals  # noqa: E402
from make_variety import GREY, INK, W, font, page, title_block  # noqa: E402

OUT = Path(__file__).parent / "bizarre"
NONSENSE = ["Raduss", "Dinosaur", "Plimbo", "Zorbax", "Quartzy", "Mumblecore", "Fizzwick", "Glorp", "Snorkel",
            "Wobblestone", "Kraken-9", "Tuesday", "Marmalade", "Blip", "Yonder", "Pickle Duke"]


def word(rng):
    return rng.choice(NONSENSE)


def facture_bizarre(rng):
    im, d = page()
    vals = [("Stadium", word(rng)), ("Age", word(rng)), ("Favourite cloud", f"Cumulus {rng.randint(2, 99)}"),
            ("Banana ID", f"BX-{rng.randint(1000, 9999)}"), ("Mood", rng.choice(["Purple", "Crunchy", "Sideways"])),
            ("Moon phase", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026")]
    d.text((110, 110), "GLORPTRONIC UNLIMITED", font=font("arialbd.ttf", 44), fill=(120, 40, 140))
    d.text((110, 175), f"Stadium : {vals[0][1]}", font=font("arial.ttf", 28), fill=GREY)
    d.text((110, 215), f"Age : {vals[1][1]}", font=font("arial.ttf", 28), fill=GREY)
    d.text((W - 110, 120), f"Banana ID : {vals[3][1]}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Moon phase : {vals[5][1]}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 300), f"Favourite cloud : {vals[2][1]}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((900, 300), f"Mood : {vals[4][1]}", font=font("arial.ttf", 30), fill=INK)
    rows = rand_rows(rng)
    tots, sums = table_and_totals(d, 420, rows, (["Thing", "How many", "Each costs", "Damage"],
                                                 ["Sub-banana", "Moon tax 19 %", "Pebble", "Final scream"]))
    return im, {"kind": "invoice", "header": [list(v) for v in vals], "totals": tots, "rows": rows, **sums}


def facture_melange(rng):
    im, d = page()
    vals = [("Numéro du dragon", f"DR{rng.randint(100, 999)}"), ("Jour magique", f"{rng.randint(1, 28):02d}-{rng.randint(1, 12):02d}-2026"),
            ("Acheteur du chaos", f"{word(rng)} {word(rng)}"), ("Vibe", rng.choice(["Turbo", "Lent", "Ondulé"])),
            ("Code secret", f"{rng.randint(10, 99)}-{word(rng).upper()}")]
    d.text((W / 2, 110), "LA BOUTIQUE DE NULLE PART", font=font("arialbd.ttf", 46), fill=(30, 110, 60), anchor="ma")
    y = 200
    for lab, v in vals:
        d.text((110, y), f"{lab} : {v}", font=font("arial.ttf", 30), fill=INK)
        y += 50
    rows = rand_rows(rng)
    tots, sums = table_and_totals(d, y + 60, rows, (["Bidule", "Combien", "Prix d'un", "Ça fait"],
                                                    ["Presque tout", "Taxe des nuages 19 %", "Caillou", "Le grand total"]))
    return im, {"kind": "invoice", "header": [list(v) for v in vals], "totals": tots, "rows": rows, **sums}


def fiche_bizarre(rng):
    im, d = page()
    title_block(d, "FICHE DU VOYAGEUR INTERGALACTIQUE")
    vals = [("Planet of birth", word(rng)), ("Number of legs", str(rng.randint(2, 12))),
            ("Colour of Tuesday", rng.choice(["Orange", "Transparent", "Loud green"])),
            ("Secret sauce", f"{word(rng)} sauce"), ("Pet rock name", word(rng)),
            ("Arrival", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/3026")]
    y = 340
    for lab, v in vals:
        fl = font("arialbd.ttf", 30)
        d.text((140, y), f"{lab} : ", font=fl, fill=INK)
        d.text((140 + d.textlength(f"{lab} : ", font=fl), y), v, font=font("arial.ttf", 30), fill=INK)
        y += 85
    return im, {"kind": "form", "header": [list(v) for v in vals]}


def rand_rows(rng):
    things = ["Invisible hat", "Square wheel", "Bottled fog", "Left sock", "Tiny volcano", "Cloud remote"]
    rows = []
    for t in rng.sample(things, rng.randint(3, 5)):
        q, pu = rng.randint(1, 9), round(rng.uniform(2, 90), 3)
        rows.append({"designation": t, "quantite": q, "pu": pu, "total": round(q * pu, 3)})
    return rows


LAYOUTS = [("W1_Facture_bizarre", facture_bizarre), ("W2_Facture_melange", facture_melange),
           ("W3_Fiche_bizarre", fiche_bizarre)]


def main():
    truth = {}
    for k, (folder, fn) in enumerate(LAYOUTS):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(3):
            im, tr = fn(random.Random(97000 + 100 * k + c))
            name = f"copie_{c + 1:02d}"
            im.convert("RGB").save(dd / f"{name}.pdf", resolution=200)
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
