"""Fictional sample invoices for the FormScan explainer video (no real company, no client data).
python demo/make_samples.py  -> demo/samples/ (facture_0412.pdf, facture_0413.png, facture_0414_photo.jpg) + demo/form/modeles/alpha/exemple.png
Invoice 0413 has one line printed with a wrong total on purpose (12 x 4,500 printed as 45,000): FormScan must flag it in yellow.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H = 1654, 2339
F = "C:/Windows/Fonts/"
f = lambda s, b=False: ImageFont.truetype(F + ("arialbd.ttf" if b else "arial.ttf"), s)  # noqa: E731
INK, LINE, BRAND = (25, 30, 40), (60, 66, 80), (20, 110, 160)

INVOICES = [
    ("F-2026/0412", "12/11/2026", "MAGASIN NOUR", "Avenue des Fleurs, Sousse", "1458723A/B/M/000", [
        ("PAP-A4", "Ramette papier A4 80g", 20, 12.500), ("STY-BL", "Stylo bille bleu (boîte de 50)", 3, 18.900),
        ("CLA-L8", "Classeur levier dos 8 cm", 15, 4.750), ("AGR-24", "Agrafeuse 24/6", 4, 9.800),
        ("ENC-HP", "Cartouche encre noire", 2, 64.000)]),
    ("F-2026/0413", "13/11/2026", "LIBRAIRIE ENNAJAH", "Rue du Marché, Nabeul", "0937215K/A/P/000", [
        ("CAH-96", "Cahier 96 pages", 120, 1.350), ("CRA-HB", "Crayon HB (boîte de 12)", 12, 4.500),
        ("GOM-BL", "Gomme blanche", 60, 0.450)]),
    ("F-2026/0414", "14/11/2026", "CABINET EL AMEL", "Rue de la Paix, Sfax", "1726054N/N/M/000", [
        ("PAP-A3", "Ramette papier A3 80g", 5, 24.000), ("ENV-C4", "Enveloppe kraft C4 (x250)", 2, 31.500),
        ("SUR-JA", "Surligneur jaune (x10)", 6, 7.200), ("POC-PL", "Pochette plastique (x100)", 8, 5.900),
        ("CLE-32", "Clé USB 32 Go", 3, 19.000), ("TAB-BL", "Tableau blanc 90x60", 1, 89.000)]),
]


def money(v):
    s = f"{v:,.3f}".replace(",", " ").replace(".", ",")
    return s


def draw(num, date, client, addr, mf, lines, wrong=None):
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    # supplier block (fictional)
    d.rounded_rectangle((110, 110, 200, 200), 18, fill=BRAND)
    d.text((155, 155), "A", font=f(64, True), fill="white", anchor="mm")
    d.text((225, 118), "ALPHA BUREAU", font=f(46, True), fill=BRAND)
    d.text((227, 172), "Fournitures de bureau et scolaires", font=f(26), fill=(90, 100, 115))
    for i, t in enumerate(["Zone Industrielle, Rue 7 — Tunis", "Tél : 70 000 000", "MF : 1593847R/A/M/000"]):
        d.text((W - 110, 120 + i * 36), t, font=f(26), fill=(70, 78, 92), anchor="ra")
    d.line((110, 250, W - 110, 250), fill=BRAND, width=4)
    d.text((110, 300), f"FACTURE N° : {num}", font=f(52, True), fill=INK)
    d.text((W - 110, 312), f"Date : {date}", font=f(32), fill=INK, anchor="ra")
    # client box
    d.rectangle((110, 400, 880, 590), outline=LINE, width=3)
    d.text((135, 418), "CLIENT :", font=f(28, True), fill=INK)
    d.text((280, 418), client, font=f(28, True), fill=INK)
    d.text((135, 470), "Adresse :", font=f(27), fill=INK)
    d.text((280, 470), addr, font=f(27), fill=INK)
    d.text((135, 522), "MF :", font=f(27), fill=INK)
    d.text((280, 522), mf, font=f(27), fill=INK)
    # table
    cols = [110, 330, 900, 1060, 1290, W - 110]
    heads = ["Réf", "Désignation", "Qté", "P.U. HT", "Total HT"]
    top, rh = 660, 70
    d.rectangle((cols[0], top, cols[-1], top + rh), fill=(232, 240, 248))
    total_ht = 0.0
    for i, (ref, des, q, pu) in enumerate(lines):
        y = top + rh * (i + 1)
        tot = q * pu
        shown = wrong if (wrong and i == 1) else tot
        total_ht += shown
        vals = [ref, des, str(q), money(pu), money(shown)]
        for c, v in enumerate(vals):
            if c < 2:
                d.text((cols[c] + 18, y + rh / 2), v, font=f(27), fill=INK, anchor="lm")
            else:
                d.text((cols[c + 1] - 18, y + rh / 2), v, font=f(27), fill=INK, anchor="rm")
    bottom = top + rh * (len(lines) + 1)
    for c, h in enumerate(heads):
        d.text(((cols[c] + cols[c + 1]) / 2, top + rh / 2), h, font=f(28, True), fill=INK, anchor="mm")
    d.rectangle((cols[0], top, cols[-1], bottom), outline=LINE, width=3)
    for x in cols[1:-1]:
        d.line((x, top, x, bottom), fill=LINE, width=2)
    d.line((cols[0], top + rh, cols[-1], top + rh), fill=LINE, width=3)
    for i in range(2, len(lines) + 1):
        d.line((cols[0], top + rh * i, cols[-1], top + rh * i), fill=(170, 176, 188), width=1)
    # totals box
    tva = round(total_ht * 0.19, 3)
    ttc = total_ht + tva + 1.0
    ty = bottom + 70
    rows = [("TOTAL HT", money(total_ht)), ("TVA 19 %", money(tva)), ("TIMBRE FISCAL", money(1.0)), ("TOTAL TTC", money(ttc))]
    x0, x1, x2 = 960, 1290, W - 110
    d.rectangle((x0, ty, x2, ty + 70 * len(rows)), outline=LINE, width=3)
    d.line((x1, ty, x1, ty + 70 * len(rows)), fill=LINE, width=2)
    for i, (lab, v) in enumerate(rows):
        y = ty + 70 * i
        if i:
            d.line((x0, y, x2, y), fill=LINE, width=2)
        bold = lab == "TOTAL TTC"
        d.text((x1 - 18, y + 35), lab, font=f(27, True), fill=INK, anchor="rm")
        d.text((x2 - 18, y + 35), v, font=f(28, bold), fill=INK, anchor="rm")
    d.text((110, ty + 330), "Arrêtée la présente facture à la somme indiquée ci-dessus.", font=f(25), fill=(80, 88, 100))
    d.text((W - 300, ty + 420), "Cachet et signature", font=f(25), fill=(120, 128, 140), anchor="mm")
    d.text((W / 2, H - 110), "ALPHA BUREAU SARL — exemple fictif pour démonstration — RIB 00 000 0000000000000 00",
           font=f(22), fill=(130, 138, 150), anchor="mm")
    return im


out = HERE / "samples"
out.mkdir(exist_ok=True)
pages = []
for k, inv in enumerate(INVOICES):
    pages.append(draw(*inv, wrong=45.0 if k == 1 else None))
pages[0].save(out / "facture_0412.pdf", resolution=200)
pages[1].save(out / "facture_0413.png")
pages[2].save(out / "_0414_scan.png")
ex = HERE / "form" / "modeles" / "alpha"
ex.mkdir(parents=True, exist_ok=True)
pages[0].save(ex / "exemple.png")
print("ok", [p.name for p in out.iterdir()])
