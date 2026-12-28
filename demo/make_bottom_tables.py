"""Fictional invoices with TWO tables at the bottom (owner 2026-11-20: « what if there are 2 or more tables under the
invoice? »). No real company. python demo/make_bottom_tables.py -> demo/bas_tableaux/<layout>/copie_0N.pdf + truth.json

1_TVA_a_cote   a VAT table (rate | base | VAT) on the left, the totals box on the right, side by side
2_TVA_dessus   a VAT table across the page, then the totals box under it
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_variety import INK, W, font, inv_data, money, page, ruled_table, supplier, totals_box  # noqa: E402

OUT = Path(__file__).parent / "bas_tableaux"


def base(rng, name):
    rows = inv_data(rng, rng.randint(4, 6))
    ht = round(sum(r["total"] for r in rows), 3)
    b19 = round(ht * rng.choice([0.6, 0.7, 0.8]), 3)
    b7 = round(ht - b19, 3)
    t19, t7 = round(b19 * 0.19, 3), round(b7 * 0.07, 3)
    tva = round(t19 + t7, 3)
    ttc = round(ht + tva + 1.0, 3)
    num = f"FB-{rng.randint(1000, 9999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Pharmacie Ennour", "Clinique Essalem", "Librairie El Amal", "Épicerie Fine Yasmine"])
    im, d = page()
    supplier(d, name)
    d.text((W - 110, 120), f"Facture {num}", font=font("arialbd.ttf", 42), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 300), f"Client : {client}", font=font("arialbd.ttf", 32), fill=INK)
    cols = [110, 820, 1000, 1250, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 420, cols, ["Désignation", "Quantité", "Prix unitaire", "Montant"], vals)
    vat = [["19 %", money(b19), money(t19)], ["7 %", money(b7), money(t7)]]
    tots = [("Total HT", money(ht)), ("TVA", money(tva)), ("Timbre", money(1.0)), ("Total TTC", money(ttc))]
    truth = {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, "total_ht": ht,
             "tva": tva, "total_ttc": ttc, "tables": {"TVA": [{"taux": v[0], "base": v[1], "montant": v[2]} for v in vat]}}
    return im, d, bottom, vat, tots, truth


def tva_a_cote(rng):
    im, d, bottom, vat, tots, truth = base(rng, "KAPPA DISTRIBUTION")
    y = bottom + 70
    d.text((110, y), "Détail TVA", font=font("arialbd.ttf", 30), fill=(20, 90, 140))
    ruled_table(d, y + 55, [110, 300, 540, 800], ["Taux", "Base HT", "Montant TVA"], vat, fill=(240, 232, 220))
    totals_box(d, 900, 1270, W - 110, y + 55, tots)
    return im, truth


def tva_dessus(rng):
    im, d, bottom, vat, tots, truth = base(rng, "LAMBDA MÉDICAL")
    y = bottom + 70
    d.text((110, y), "Récapitulatif TVA", font=font("arialbd.ttf", 30), fill=(20, 90, 140))
    b2 = ruled_table(d, y + 55, [110, 600, 1100, W - 110], ["Taux", "Base HT", "Montant TVA"], vat, fill=(240, 232, 220))
    totals_box(d, 900, 1270, W - 110, b2 + 60, tots)
    return im, truth


def main():
    truth = {}
    for k, (folder, fn) in enumerate([("1_TVA_a_cote", tva_a_cote), ("2_TVA_dessus", tva_dessus)]):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(3):
            im, tr = fn(random.Random(91000 + 100 * k + c))
            name = f"copie_{c + 1:02d}"
            im.convert("RGB").save(dd / f"{name}.pdf", resolution=200)
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
