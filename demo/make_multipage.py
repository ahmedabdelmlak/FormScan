"""Fictional invoices of 3 pages each (no real company), to test invoices of several pages.
python demo/make_multipage.py ->
  demo/samples/facture_0415_3pages.pdf     one invoice, 3 pages (articles on pages 1-3, totals on page 3)
  demo/samples/factures_0416_0417.pdf      two invoices of 3 pages in one PDF (6 pages)
  demo/samples/multipage_truth.json        what each invoice really says
Page 1: supplier, invoice number, date, client, table. Pages 2-3: a short header "(suite)", the same table header row,
"Report" above the table and "A reporter" under it. The totals box is on the last page only.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H = 1654, 2339
F = "C:/Windows/Fonts/"
f = lambda s, b=False: ImageFont.truetype(F + ("arialbd.ttf" if b else "arial.ttf"), s)  # noqa: E731
INK, LINE, BRAND, GREY = (25, 30, 40), (60, 66, 80), (20, 110, 160), (90, 100, 115)
COLS = [110, 300, 820, 990, 1120, 1300, W - 110]
HEADS = ["Réf", "Désignation", "Unité", "Qté", "P.U. HT", "Total HT"]
CATALOG = [("PAP-A4", "Ramette papier A4 80g", "Ramette", 12.500), ("STY-BL", "Stylo bille bleu", "Boîte", 18.900),
           ("CLA-L8", "Classeur levier dos 8 cm", "Pièce", 4.750), ("AGR-24", "Agrafeuse 24/6", "Pièce", 9.800),
           ("ENC-HP", "Cartouche encre noire", "Pièce", 64.000), ("CAH-96", "Cahier 96 pages", "Pièce", 1.350),
           ("CRA-HB", "Crayon HB", "Boîte", 4.500), ("GOM-BL", "Gomme blanche", "Pièce", 0.450),
           ("ENV-C4", "Enveloppe kraft C4", "Paquet", 31.500), ("SUR-JA", "Surligneur jaune", "Paquet", 7.200),
           ("POC-PL", "Pochette plastique", "Paquet", 5.900), ("CLE-32", "Clé USB 32 Go", "Pièce", 19.000),
           ("TAB-BL", "Tableau blanc 90x60", "Pièce", 89.000), ("MAR-NO", "Marqueur noir", "Boîte", 11.400),
           ("COL-ST", "Colle en stick", "Pièce", 1.900), ("REG-30", "Règle 30 cm", "Pièce", 0.950),
           ("CIS-21", "Ciseaux 21 cm", "Pièce", 3.600), ("POST-Y", "Notes repositionnables", "Paquet", 6.300),
           ("TROMBO", "Trombones (x100)", "Boîte", 1.200), ("CHEM-C", "Chemise cartonnée", "Paquet", 8.700),
           ("CALC-B", "Calculatrice bureau", "Pièce", 27.000), ("RUB-AD", "Ruban adhésif", "Pièce", 1.650),
           ("DATE-T", "Dateur tampon", "Pièce", 22.500), ("BLOC-A", "Bloc-notes A5", "Pièce", 2.100),
           ("PERF-2", "Perforatrice 2 trous", "Pièce", 12.800), ("ETIQ-A", "Étiquettes A4 (x100)", "Paquet", 15.600)]


def money(v):
    return f"{v:,.3f}".replace(",", " ").replace(".", ",")


def lines_for(seed, n):
    out = []
    for i in range(n):
        ref, des, unit, pu = CATALOG[(seed * 7 + i) % len(CATALOG)]
        q = 1 + (seed * 13 + i * 5) % 24
        out.append((ref, des, unit, q, pu))
    return out


def letterhead(d, num, date, first):
    d.rounded_rectangle((110, 110, 200, 200), 18, fill=BRAND)
    d.text((155, 155), "A", font=f(64, True), fill="white", anchor="mm")
    d.text((225, 118), "ALPHA BUREAU", font=f(46, True), fill=BRAND)
    d.text((227, 172), "Fournitures de bureau et scolaires", font=f(26), fill=GREY)
    for i, t in enumerate(["Zone Industrielle, Rue 7 — Tunis", "Tél : 70 000 000", "MF : 1593847R/A/M/000"]):
        d.text((W - 110, 120 + i * 36), t, font=f(26), fill=(70, 78, 92), anchor="ra")
    d.line((110, 250, W - 110, 250), fill=BRAND, width=4)
    if first:
        d.text((110, 300), f"FACTURE N° : {num}", font=f(52, True), fill=INK)
        d.text((W - 110, 312), f"Date : {date}", font=f(32), fill=INK, anchor="ra")
    else:
        d.text((110, 290), f"Facture N° {num} (suite)", font=f(34, True), fill=GREY)


def table(d, top, rows):
    rh = 66
    d.rectangle((COLS[0], top, COLS[-1], top + rh), fill=(232, 240, 248))
    for c, h in enumerate(HEADS):
        d.text(((COLS[c] + COLS[c + 1]) / 2, top + rh / 2), h, font=f(27, True), fill=INK, anchor="mm")
    for i, (ref, des, unit, q, pu) in enumerate(rows):
        y = top + rh * (i + 1) + rh / 2
        for c, v in enumerate([ref, des, unit, str(q), money(pu), money(q * pu)]):
            if c < 3:
                d.text((COLS[c] + 16, y), v, font=f(26), fill=INK, anchor="lm")
            else:
                d.text((COLS[c + 1] - 16, y), v, font=f(26), fill=INK, anchor="rm")
    bottom = top + rh * (len(rows) + 1)
    d.rectangle((COLS[0], top, COLS[-1], bottom), outline=LINE, width=3)
    for x in COLS[1:-1]:
        d.line((x, top, x, bottom), fill=LINE, width=2)
    d.line((COLS[0], top + rh, COLS[-1], top + rh), fill=LINE, width=3)
    for i in range(2, len(rows) + 1):
        d.line((COLS[0], top + rh * i, COLS[-1], top + rh * i), fill=(170, 176, 188), width=1)
    return bottom


def invoice_pages(num, date, client, addr, mf, rows, per=(12, 12)):
    chunks = [rows[:per[0]], rows[per[0]:per[0] + per[1]], rows[per[0] + per[1]:]]
    pages, carried, boxes = [], 0.0, []
    for p, chunk in enumerate(chunks):
        im = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(im)
        letterhead(d, num, date, p == 0)
        if p == 0:
            d.rectangle((110, 400, 880, 590), outline=LINE, width=3)
            d.text((135, 418), "CLIENT :", font=f(28, True), fill=INK)
            d.text((280, 418), client, font=f(28, True), fill=INK)
            d.text((135, 470), "Adresse :", font=f(27), fill=INK)
            d.text((280, 470), addr, font=f(27), fill=INK)
            d.text((135, 522), "MF :", font=f(27), fill=INK)
            d.text((280, 522), mf, font=f(27), fill=INK)
            top = 650
        else:
            d.text((W - 110, 380), f"Report : {money(carried)}", font=f(28, True), fill=INK, anchor="ra")
            top = 440
        bottom = table(d, top, chunk)
        boxes.append({"table": [COLS[0] / W, top / H, COLS[-1] / W, bottom / H],
                      "unit_col": [COLS[2] / W, top / H, COLS[3] / W, bottom / H]})
        carried += sum(q * pu for _, _, _, q, pu in chunk)
        if p < 2:
            d.text((W - 110, bottom + 40), f"À reporter : {money(carried)}", font=f(28, True), fill=INK, anchor="ra")
        else:
            ht = round(carried, 3)
            tva = round(ht * 0.19, 3)
            ttc = round(ht + tva + 1.0, 3)
            ty = bottom + 70
            rows_t = [("TOTAL HT", money(ht)), ("TVA 19 %", money(tva)), ("TIMBRE FISCAL", money(1.0)), ("TOTAL TTC", money(ttc))]
            x0, x1, x2 = 960, 1290, W - 110
            d.rectangle((x0, ty, x2, ty + 70 * len(rows_t)), outline=LINE, width=3)
            d.line((x1, ty, x1, ty + 70 * len(rows_t)), fill=LINE, width=2)
            for i, (lab, v) in enumerate(rows_t):
                y = ty + 70 * i
                if i:
                    d.line((x0, y, x2, y), fill=LINE, width=2)
                d.text((x1 - 18, y + 35), lab, font=f(27, True), fill=INK, anchor="rm")
                d.text((x2 - 18, y + 35), v, font=f(28, lab == "TOTAL TTC"), fill=INK, anchor="rm")
            d.text((110, ty + 330), "Arrêtée la présente facture à la somme indiquée ci-dessus.", font=f(25), fill=(80, 88, 100))
        d.text((W / 2, H - 150), f"Page {p + 1} / 3", font=f(26, True), fill=GREY, anchor="mm")
        d.text((W / 2, H - 110), "ALPHA BUREAU SARL — exemple fictif pour démonstration", font=f(22), fill=(130, 138, 150), anchor="mm")
        pages.append(im)
    ht = round(sum(q * pu for _, _, _, q, pu in rows), 3)
    tva = round(ht * 0.19, 3)
    truth = {"numero": num, "date": date, "client": client, "lines": len(rows),
             "rows": [{"ref": r, "designation": de, "unite": u, "quantite": q, "pu": pu, "total": round(q * pu, 3)}
                      for r, de, u, q, pu in rows],
             "total_ht": ht, "tva": tva, "total_ttc": round(ht + tva + 1.0, 3), "boxes": boxes}
    return pages, truth


def main():
    out = HERE / "samples"
    out.mkdir(exist_ok=True)
    truth = {}
    pages, truth["facture_0415_3pages.pdf"] = invoice_pages(
        "F-2026/0415", "15/11/2026", "LIBRAIRIE ENNAJAH", "Rue du Marché, Nabeul", "0937215K/A/P/000", lines_for(1, 30))
    pages[0].save(out / "facture_0415_3pages.pdf", save_all=True, append_images=pages[1:], resolution=200)
    p16, t16 = invoice_pages("F-2026/0416", "16/11/2026", "CABINET EL AMEL", "Rue de la Paix, Sfax", "1726054N/N/M/000",
                             lines_for(2, 28), per=(12, 11))
    p17, t17 = invoice_pages("F-2026/0417", "17/11/2026", "MAGASIN NOUR", "Avenue des Fleurs, Sousse", "1458723A/B/M/000",
                             lines_for(3, 26), per=(11, 12))
    all6 = p16 + p17
    all6[0].save(out / "factures_0416_0417.pdf", save_all=True, append_images=all6[1:], resolution=200)
    truth["factures_0416_0417.pdf"] = [t16, t17]
    (out / "multipage_truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    pages[0].save(out / "_0415_p1.png")
    pages[1].save(out / "_0415_p2.png")
    pages[2].save(out / "_0415_p3.png")
    print("ok")


if __name__ == "__main__":
    main()
