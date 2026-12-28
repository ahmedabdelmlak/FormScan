"""One PDF, one invoice per page (owner 2026-11-19): 97 invoices of one supplier (batch100) + pages that are NOT
invoices of that supplier: a white empty page, a scanned empty page (grey, noise, shadow), and an invoice of another
company. python demo/make_pdf_mixed.py -> demo/pdf_mixed/factures_melangees.pdf + pages.json (what each page is)
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent
OUT = HERE / "pdf_mixed"


def page_of(p):
    if p.suffix == ".pdf":
        import sys
        sys.path.insert(0, str(HERE.parent))
        from pdf_pages import pdf_pages
        return pdf_pages(p, dpi=150)[0]
    return Image.open(p).convert("RGB")


def scanned_blank(size):
    random.seed(7)
    im = Image.new("L", size, 238)
    d = ImageDraw.Draw(im)
    for _ in range(4000):  # dust and noise
        x, y = random.randrange(size[0]), random.randrange(size[1])
        d.point((x, y), fill=random.randrange(150, 230))
    d.rectangle([0, 0, 18, size[1]], fill=200)  # the scanner lid shadow on the left
    return im.filter(ImageFilter.GaussianBlur(0.6)).convert("RGB")


def main():
    OUT.mkdir(exist_ok=True)
    src = sorted(HERE.glob("batch100/facture_1[0-9][0-9][0-9]*.*"))[:97]
    pages, info = [], []
    for p in src:
        pages.append(page_of(p))
        info.append({"what": "facture", "file": p.stem.replace("_scan", "").replace("_photo", "")})
    size = pages[0].size
    for at, (img, what) in sorted({36: (Image.new("RGB", size, "white"), "page blanche"),
                                   61: (Image.open(HERE / "real_fr" / "AzureInterior.png").convert("RGB"),
                                        "facture d'une autre société"),
                                   88: (scanned_blank(size), "page vide scannée")}.items()):
        pages.insert(at, img)
        info.insert(at, {"what": what})
    pages = [im.resize(size) if im.size != size else im for im in pages]
    pdf = OUT / "factures_melangees.pdf"
    pages[0].save(pdf, save_all=True, append_images=pages[1:], resolution=150)
    (OUT / "pages.json").write_text(json.dumps({i + 1: x for i, x in enumerate(info)}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    print("ok", pdf, len(pages), "pages;", {i + 1: x["what"] for i, x in enumerate(info) if x["what"] != "facture"})


if __name__ == "__main__":
    main()
