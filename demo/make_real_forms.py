"""Real French administrative forms (official blank Cerfa PDFs from formulaires.service-public.gouv.fr), filled IN THE
IMAGE with fictional values in a blue handwriting font, as a person would with a pen, then a scanned copy.
- cerfa_12669 (demande d'inscription sur les listes électorales): one letter per box, positions taken from the PDF fields
- cerfa_15776 (certificat de cession d'un véhicule d'occasion): flat PDF, positions measured on the page
Test only. python demo/make_real_forms.py -> real_forms/<name>.png, <name>_scan.png, truth.json
"""
import json
import sys
from pathlib import Path

from PIL import ImageDraw, ImageFont

HERE = Path(__file__).parent
D = HERE / "real_forms"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from make_hard_scan import scan  # noqa: E402
import invoice  # noqa: E402

PEN = (25, 45, 150)
HAND = "C:/Windows/Fonts/Inkfree.ttf"


def cross(d, x, y, s=20):
    d.line([x + 3, y + 3, x + s - 3, y + s - 3], fill=PEN, width=4)
    d.line([x + s - 3, y + 3, x + 3, y + s - 3], fill=PEN, width=4)


# ------------------------------------------------------------------ 12669: values put in the PDF's own boxes
V12669 = {"nomNaissance": "MARTIN", "prenoms": "CLAIRE ANNE", "jourNaissance": "07", "moisNaissance": "04",
          "anneeNaissance": "1990", "communeNaissance": "LYON", "codeDepartementNaissance": "69", "paysNaissance": "FRANCE",
          "communeInscription-info-nomCommune": "VILLEURBANNE", "communeInscription-calcule-codeDepartement": "69",
          "commune-consulat": "LYON 69 FRANCE", "adresseDomicile-NumDom": "14", "adresseDomicile-LibVoie": "RUE DES FLEURS",
          "adresseDomicile-CodePostal": "69100", "adresseDomicile-Commune": "VILLEURBANNE", "adresseDomicile-Pays": "FRANCE",
          "contact-tel-total": "0612345678", "info-mail1": "claire.martin", "info-mail2": "exemple.fr"}
TICK12669 = ("identite-info-sexe", "motifPrecision-nouve")  # sexe F, "en provenance d'une autre commune"


def fill_12669():
    from pypdf import PdfReader
    r = PdfReader(str(D / "cerfa_12669.pdf"))
    page = r.pages[0]
    img = invoice.open_pages(D / "cerfa_12669.pdf")[0].convert("RGB")
    W, H = img.size
    k = W / float(page.mediabox.width)
    ph = float(page.mediabox.height)
    d = ImageDraw.Draw(img)
    for a in page.get("/Annots", []):
        a = a.get_object()
        name = str(a.get("/T") or a.get("/Parent", {}).get("/T") or "")
        x1, y1, x2, y2 = (float(v) for v in a["/Rect"])
        box = (x1 * k, (ph - y2) * k, x2 * k, (ph - y1) * k)
        if a.get("/FT") == "/Btn" or a.get("/Parent", {}).get("/FT") == "/Btn":
            states = [str(s) for s in a.get("/AP", {}).get("/N", {}).keys()]
            if any(t in name for t in TICK12669) and ("/F" in states or "/1" in states):
                cross(d, box[0], box[1], int(min(box[2] - box[0], box[3] - box[1])))
            continue
        val = next((v for key, v in V12669.items() if key in name), None)
        if not val:
            continue
        maxlen = a.get("/MaxLen") or a.get("/Parent", {}).get("/MaxLen")
        h = box[3] - box[1]
        f = ImageFont.truetype(HAND, int(h * 0.8))
        if maxlen:  # one letter per box
            cw = (box[2] - box[0]) / int(maxlen)
            for i, ch in enumerate(val[:int(maxlen)]):
                d.text((box[0] + cw * (i + 0.5), box[1] + h / 2), ch, font=f, fill=PEN, anchor="mm")
        else:
            d.text((box[0] + 8, box[1] + h / 2), val, font=f, fill=PEN, anchor="lm")
    truth = {"kind": "form", "langue": "fr",
             "header": {"Nom": "MARTIN", "Prénoms": "CLAIRE ANNE", "Né le": "07/04/1990", "À": "LYON", "Commune": "VILLEURBANNE",
                        "Voie": "RUE DES FLEURS", "Code postal": "69100", "Téléphone": "0612345678"},
             "ticks": {"Situation": ["en provenance d'une autre commune"]}}
    return img, truth


# ------------------------------------------------------------------ 15776: positions measured on the 200-dpi page
def fill_15776():
    img = invoice.open_pages(D / "cerfa_15776.pdf")[0].convert("RGB")
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(HAND, 36)
    comb = lambda x0, x1, y, s, n: [d.text((x0 + (x1 - x0) / n * (i + 0.5), y), ch, font=f, fill=PEN, anchor="ms")  # noqa: E731
                                    for i, ch in enumerate(s)]
    comb(102, 454, 326, "AB123CD", 9)
    comb(1225, 1495, 326, "12052016", 8)
    for x, y, s in ((112, 395, "PEUGEOT"), (492, 395, "208 ACTIVE"), (900, 395, "VP"), (1232, 395, "208"),
                    (590, 466, "84 500"), (270, 820, "DURAND Pierre"), (310, 908, "8"), (790, 908, "rue des Lilas"),
                    (545, 963, "LYON"), (195, 1415, "Lyon"), (545, 1415, "18/11/2026"),
                    (270, 1745, "BENALI Sara"), (520, 1805, "Marseille"), (310, 1866, "21"),
                    (790, 1866, "avenue Jean Jaurès"), (545, 1922, "LYON"), (195, 2125, "Lyon"), (545, 2125, "18/11/2026")):
        d.text((x, y), s, font=f, fill=PEN, anchor="ls")
    comb(300, 498, 962, "69003", 5)
    comb(300, 498, 1921, "69007", 5)
    comb(198, 470, 1805, "03091995", 8)
    for x, y in ((99, 541), (99, 732), (778, 732), (515, 1025), (99, 1656), (845, 1656), (99, 2021), (99, 2056)):
        cross(d, x, y, 22)
    truth = {"kind": "form", "langue": "fr",
             "header": {"Marque": "PEUGEOT", "Type": "208 ACTIVE", "Kilométrage": "84 500", "Ancien": "DURAND Pierre",
                        "Code postal ancien": "69003", "Nouveau": "BENALI Sara", "Né à": "Marseille", "Voie": "avenue Jean Jaurès",
                        "Code postal nouveau": "69007", "Fait le": "18/11/2026"},
             "ticks": {"Certifie": ["céder"], "Présence": ["OUI"]}}
    return img, truth


if __name__ == "__main__":
    out = {}
    for i, (name, make) in enumerate((("cerfa_12669_rempli", fill_12669), ("cerfa_15776_rempli", fill_15776))):
        img, t = make()
        img.save(D / f"{name}.png")
        s, _ = scan(img, {}, angle=(0.9, -1.2)[i], scale=0.72, jpeg=40, seed=80 + i)
        s.save(D / f"{name}_scan.png")
        out[name] = t
        out[f"{name}_scan"] = t
        print(name)
    (D / "truth.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
