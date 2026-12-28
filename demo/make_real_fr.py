"""Real invoices from invoice2data (MIT licence, tests/compare): 2 French (Netpresse, Free), 1 Dutch (Saeco), 1 English
(Azure Interior, Odoo). Test only. Page 1 rendered at 200 dpi + a "scanned" copy of each, truth written by hand from
the printed page (values as printed).
python demo/make_real_fr.py   -> <name>.png (page 1 as FormScan opens it), <name>_scan.png + truth.json
"""
import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
D = HERE / "real_fr"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from make_hard_scan import scan  # noqa: E402
import invoice  # noqa: E402  (FormScan's own PDF reader, as in the app: a transparent PDF page is put on white)

TRUTH = {
    "NetpresseInvoice": {"kind": "invoice", "langue": "fr", "rows_any_order": True,
        "header": {"numero": "2022089083", "date": "28/11/2022", "client": "ALEXINUX"},
        "rows": [{"designation": "le-tout-lyon.fr du 06/12/2022", "total": 45.93},
                 {"designation": "Justificatif PDF", "quantite": 1, "pu": 0.75, "total": 0.75},
                 {"designation": "Justificatif Papier", "quantite": 0, "pu": 3.5, "total": 0}],
        "totals": {"total_ht": 46.68, "tva": 9.34, "ttc": 56.02}},
    "free_fiber": {"kind": "invoice", "langue": "fr", "rows_any_order": True,
        "header": {"numero": "562044387", "date": "02 Juillet 2015", "client": "de Lattre Alexis",
                   "ligne": "FO10479674", "id_client": "10577874", "limite": "05 Juillet 2015"},
        "rows": [{"designation": "Abonnements, forfaits et options", "ht": 24.99, "tva": 5.0, "total": 29.99}],
        "totals": {"total_ht": 24.99, "tva": 5.0, "ttc": 29.99}},
    "saeco": {"kind": "invoice", "langue": "nl", "rows_any_order": True,
        "header": {"numero": "VF1005193039", "date": "8-9-2022", "echeance": "22-9-2022", "client": "Strategic Corp"},
        "rows": [{"designation": "Onderhoudsset CA6707/10", "pu": 49.99, "total": 49.99},
                 {"designation": "SX Flyer SAECO Korting KVDNL", "total": 0}],
        "totals": {"ttc": 49.99, "ht": 41.31, "tva": 8.68}},
    "AzureInterior": {"kind": "invoice", "langue": "en", "rows_any_order": True,
        "header": {"numero": "INV/2023/03/0008", "date": "03/20/2023", "echeance": "04/04/2023", "reference": "CUSTREF123"},
        "rows": [{"designation": "Beeswax XL", "pu": 42.0, "total": 42.0}, {"designation": "Office Chair", "pu": 70.0, "total": 70.0},
                 {"designation": "Olive Oil", "pu": 1.0, "total": 0.9}, {"designation": "Luxury Truffles", "pu": 10.0, "total": 150.0}],
        "totals": {"ht": 262.9, "tva": 16.94, "ttc": 279.84}},
}

if __name__ == "__main__":
    out = {}
    for i, (name, t) in enumerate(TRUTH.items()):
        img = invoice.open_pages(D / f"{name}.pdf")[0].convert("RGB")
        img.save(D / f"{name}.png")
        out[name] = t
        s, _ = scan(img, {}, angle=(1.2, -0.9, 1.5, -1.3)[i], scale=0.72, jpeg=40, seed=20 + i)
        s.save(D / f"{name}_scan.png")
        out[f"{name}_scan"] = t
        print(name, img.size, "->", s.size)
    (D / "truth.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
