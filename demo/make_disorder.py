"""Folders of documents of several pages that are NOT well organised (fictional data), to test page_order.py.
python demo/make_disorder.py -> demo/disorder/<case>/... + demo/disorder/truth.json
Each case says which documents FormScan must build and which ones have a problem.
  _modele_facture/  _modele_formulaire/   the first document (the user checked it): the templates
Invoices have 3 pages (demo/make_multipage.py), forms have 2 pages (patient sheet + leave request, demo/make_variety.py).
"""
import json
import random
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageFilter

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import make_multipage as mm  # noqa: E402
import make_variety as mv  # noqa: E402

OUT = HERE / "disorder"


def scan_look(im, rng, strong=False):
    im = im.rotate(rng.uniform(-1.4, 1.4), resample=Image.BICUBIC, fillcolor=(248, 248, 244))
    if strong:
        return mv.photo(im, rng)
    im = im.filter(ImageFilter.GaussianBlur(0.5))
    return im.resize((im.width * 3 // 4, im.height * 3 // 4))


def invoice(seed):
    pages, _ = mm.invoice_pages(f"F-2026/{700 + seed:04d}", f"{seed % 27 + 1:02d}/10/2026", f"CLIENT {seed}",
                                "Rue 1, Tunis", "0000000A/A/M/000", mm.lines_for(seed, 22 + seed % 9),
                                per=(10 + seed % 3, 9 + seed % 4))
    return pages


def form(seed):
    rng = random.Random(seed)
    p1, _ = mv.f_patient(rng)
    p2, _ = mv.f_conge(rng)
    return [p1, p2]


def save(folder, items, rng, ext="jpg", photo=()):
    """items: [(doc letter, page no, image)] in the order of the folder. Files scan_001.jpg… (a scanner names them)."""
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for i, (doc, no, im) in enumerate(items):
        nm = f"scan_{i + 1:03d}.{ext}"
        scan_look(im, rng, strong=(doc, no) in photo).save(folder / nm, quality=85)
        names.append((nm, doc, no))
    return names


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    rng = random.Random(7)
    truth = {}
    inv = {c: invoice(s) for c, s in zip("abcde", (3, 4, 5, 6, 8))}
    frm = {c: form(s) for c, s in zip("abcd", (31, 32, 33, 34))}
    # templates: another invoice / form, clean (what the user checked first)
    for name, pages in (("_modele_facture", invoice(1)), ("_modele_formulaire", form(30))):
        (OUT / name).mkdir()
        for k, im in enumerate(pages):
            im.save(OUT / name / f"p{k + 1}.png")

    def case(name, kind, order, missing=None, moved=(), ext="jpg", photo=()):
        """order: 'a1 a2 b1…'. missing {doc: [page numbers]}: what FormScan must say. moved: docs put back in order."""
        src = inv if kind == "facture" else frm
        items = [(t[0], int(t[1:]), src[t[0]][int(t[1:]) - 1]) for t in order.split()]
        files = save(OUT / name, items, rng, ext, photo)
        docs = []
        for nm, doc, no in files:
            if not docs or docs[-1]["doc"] != doc:
                docs.append({"doc": doc, "pages": []})
            docs[-1]["pages"].append((no, nm))
        for d in docs:
            d["pages"] = [nm for _, nm in sorted(d["pages"])]
        truth[name] = {"kind": kind, "n": 3 if kind == "facture" else 2, "docs": docs,
                       "missing": missing or {}, "moved": list(moved)}

    case("facture_propre", "facture", "a1 a2 a3 b1 b2 b3 c1 c2 c3 d1 d2 d3")
    case("facture_page3_manque", "facture", "a1 a2 b1 b2 b3 c1 c2 c3 d1 d2 d3", {"a": [3]})
    case("facture_page1_manque", "facture", "a1 a2 a3 b2 b3 c1 c2 c3 d1 d2 d3", {"b": [1]})
    case("facture_page2_manque", "facture", "a1 a2 a3 b1 b3 c1 c2 c3", {"b": [2]})
    case("facture_desordre", "facture", "a1 a2 a3 b2 b1 b3 c2 c1 c3 d1 d2 d3", moved="bc")
    case("facture_deux_problemes", "facture", "a2 a1 a3 b1 b2 c1 c2 c3 d1 d3 e1 e2 e3", {"b": [3], "d": [2]}, moved="a")
    case("facture_photos", "facture", "a1 a2 a3 b1 b2 c1 c2 c3", {"b": [3]}, photo={("a", 2), ("c", 1), ("b", 1)})
    case("formulaire_propre", "formulaire", "a1 a2 b1 b2 c1 c2 d1 d2")
    case("formulaire_page2_manque", "formulaire", "a1 b1 b2 c1 c2 d1 d2", {"a": [2]})
    case("formulaire_page1_manque", "formulaire", "a1 a2 b2 c1 c2 d1 d2", {"b": [1]})
    case("formulaire_desordre", "formulaire", "a2 a1 b1 b2 c2 c1 d1 d2", moved="ac")

    # one PDF with every invoice, one page missing inside
    pdf_pages = [inv[t[0]][int(t[1:]) - 1] for t in "a1 a2 a3 b1 b2 c1 c2 c3".split()]
    (OUT / "facture_pdf_manque").mkdir()
    pdf_pages[0].save(OUT / "facture_pdf_manque" / "toutes.pdf", save_all=True, append_images=pdf_pages[1:], resolution=150)
    truth["facture_pdf_manque"] = {"kind": "facture", "n": 3, "pdf": "toutes.pdf",
                                   "docs": [{"doc": "a", "pages": [0, 1, 2]}, {"doc": "b", "pages": [3, 4]},
                                            {"doc": "c", "pages": [5, 6, 7]}], "missing": {"b": [3]}, "moved": []}
    # file names that say the document and the page (facture01_p1.jpg)
    (OUT / "facture_noms").mkdir()
    named = []
    for doc, nos in (("01", (1, 2)), ("02", (1, 2, 3)), ("03", (1, 2, 3))):
        for no in nos:
            nm = f"facture{doc}_p{no}.jpg"
            scan_look(inv["abc"[int(doc) - 1]][no - 1], rng).save(OUT / "facture_noms" / nm, quality=85)
            named.append(nm)
    truth["facture_noms"] = {"kind": "facture", "n": 3, "docs": [{"doc": "a", "pages": named[:2]}, {"doc": "b", "pages": named[2:5]},
                                                                 {"doc": "c", "pages": named[5:]}], "missing": {"a": [3]}, "moved": []}
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", len(truth), "cas")


if __name__ == "__main__":
    main()
