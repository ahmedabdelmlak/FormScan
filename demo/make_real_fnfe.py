"""Real e-invoice examples from the ZUGFeRD corpus (Apache-2.0, github.com/ZUGFeRD/corpus, ZUGFeRDv2/correct):
the official French Factur-X examples of the FNFE (FR, DOM, Avoir in French; UE in English) + one German GnuAccounting
sample (atgp). Test only. Number / date / totals checked against the XML inside each PDF; lines and small tables
written from the printed page (the "BASIC WL" XML has no lines; the atgp XML is a reused example, not this page).
python demo/make_real_fnfe.py -> real_fnfe/<name>.png (page 1 as FormScan opens it), <name>_scan.png, truth.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
D = HERE / "real_fnfe"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from make_hard_scan import scan  # noqa: E402
import invoice  # noqa: E402

TRUTH = {
    "Facture_FR_BASICWL": {"kind": "invoice", "langue": "fr", "rows_any_order": True,
        "header": {"numero": "FA-2017-0010", "date": "13/11/2017", "client": "Ma jolie boutique", "echeance": "13/12/2017",
                   "reference": "PO445"},
        "rows": [{"designation": "Nougat de l'Abbaye 250g", "quantite": 20, "pu": 4.55, "total": 81.90},
                 {"designation": "Biscuits aux raisins 300g", "quantite": 15, "pu": 3.20, "total": 48.00},
                 {"designation": "Huile d'olive à l'ancienne", "quantite": 25, "pu": 19.80, "total": 495.00}],
        "totals": {"ht": 624.90, "tva": 46.25, "ttc": 671.15, "solde": 470.15},
        "tables": {"Taxe": [{"t": "TVA collectée (vente) 20,0%", "b": "81,90", "m": "16,38"},
                            {"t": "TVA collectée (vente) 5,5%", "b": "543,00", "m": "29,87"}],
                   "Règlement": [{"r": "Virement", "d": "05/11/2017", "m": "201,00"}]}},
    "Facture_DOM_BASICWL": {"kind": "invoice", "langue": "fr", "rows_any_order": True,
        "header": {"numero": "FA-2017-0009", "date": "05/11/2017", "client": "Hôtel Saint Denis", "echeance": "05/12/2017",
                   "reference": "BC543"},
        "rows": [{"designation": "Nougat de l'Abbaye 250g", "quantite": 50, "pu": 4.55, "total": 204.75},
                 {"designation": "Biscuits aux raisins 300g", "quantite": 40, "pu": 3.20, "total": 128.00},
                 {"designation": "Huile d'olive à l'ancienne", "quantite": 10, "pu": 19.80, "total": 198.00}],
        "totals": {"ht": 530.75, "solde": 383.75},
        "tables": {"Règlement": [{"r": "Vir SEPA", "d": "31/10/2017", "m": "147,00"}]}},
    "Avoir_FR_type381_BASIC": {"kind": "invoice", "langue": "fr", "rows_any_order": True,
        "header": {"numero": "AV-2017-0005", "date": "16/11/2017", "client": "Ma jolie boutique"},
        "rows": [{"designation": "Nougat de l'Abbaye 250g", "quantite": 5, "total": -20.48},  # a credit note: printed
                 {"designation": "Huile d'olive à l'ancienne", "quantite": 10, "total": -198.00}],  # negative
        "totals": {"ht": -218.48, "tva": -14.99, "ttc": -233.47}},
    "Facture_UE_BASICWL": {"kind": "invoice", "langue": "en", "rows_any_order": True,
        "header": {"numero": "FA-2017-0008", "date": "11/03/2017", "client": "Me gusta olive", "echeance": "12/03/2017",
                   "reference": "COMPRA0832"},
        "rows": [{"designation": "Nougat de l'Abbaye 250g", "quantite": 8, "pu": 4.55, "total": 32.76},
                 {"designation": "Biscuits aux raisins 300g", "quantite": 20, "pu": 3.20, "total": 64.00},
                 {"designation": "Huile d'olive à l'ancienne", "quantite": 100, "pu": 19.80, "total": 1980.00}],
        "totals": {"ht": 2076.76, "solde": 1453.76},
        "tables": {"Payment": [{"r": "SEPA Wire transfer", "d": "11/17/2017", "m": "623.00"}]}},
    "sample_inofficial_20190125_atgp_factur-x_v_1_0": {"kind": "invoice", "langue": "de", "rows_any_order": True,
        "header": {"numero": "RE-20190121/507", "date": "21.01.2019", "client": "Theodor Est"},
        "rows": [{"designation": "Künstlerische Gestaltung (Stunde): Einer Beispielrechnung", "quantite": 1, "pu": 160.0, "total": 160.0},
                 {"designation": "Luftballon: Bunt, ca. 500ml", "quantite": 400, "pu": 0.79, "total": 316.0},
                 {"designation": "Heiße Luft pro Liter", "quantite": 200, "pu": 0.10, "total": 20.0}],
        "totals": {"net": 496.00, "ust": 75.04, "gesamt": 571.04}},
}

if __name__ == "__main__":
    out = {}
    for i, (name, t) in enumerate(TRUTH.items()):
        img = invoice.open_pages(D / f"{name}.pdf")[0].convert("RGB")
        img.save(D / f"{name}.png")
        s, _ = scan(img, {}, angle=(-1.1, 1.4, 0.8, -1.5, 1.0)[i], scale=0.70, jpeg=38, seed=40 + i)
        s.save(D / f"{name}_scan.png")
        out[name] = t
        out[f"{name}_scan"] = t
        print(name, t["langue"], img.size, "->", s.size)
    (D / "truth.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
