"""Clean fictional invoices (PDF) whose values carry symbols: / - . spaces + ( ) : and long totals.
python demo/make_symbols.py -> demo/symbols/sym_N.pdf + truth.json. No real person or company."""
import json, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
OUT = Path(__file__).parent / "symbols"
F = lambda s, b=False: ImageFont.truetype("arialbd.ttf" if b else "arial.ttf", s)
SETS = [
 {"Facture N°": "FT 2024/00153", "Date": "02/02/2024", "Matricule fiscal": "1234567/A/M/000", "RIB": "08 006 0123456789 12", "Tél": "+216 71 234 567", "Total TTC": "426 980,72"},
 {"Facture N°": "FA-2024-0087/B", "Date": "17.02.2024", "N° de compte": "983434-1994735614/3030", "Code client": "CL/TN-00451", "Référence commande": "BC 24-118 (urgent)", "Net à payer": "1.234.567,89"},
 {"Facture N°": "2024/5344", "Date": "2024-08-11", "IBAN": "TN59 1000 6035 1835 9847 8831", "Matricule fiscal": "0987654/B/P/000", "Bon de livraison": "BL-0099/24", "Total TTC": "12 345,600"},
 {"Facture N°": "N° 000-417/2024", "Date": "05/11/2024", "Code TVA": "FR 40 303 265 045", "Échéance": "05/12/2024", "Réf.": "DEV#2024.77", "Net à payer": "98 765,43"},
 {"Facture N°": "INV.2024.12.009", "Date": "09-12-2024", "N° de compte": "0012-3456789-01", "Matricule fiscal": "1122334/C/A/000", "Fax": "(+216) 73-456-789", "Total TTC": "7 001,050"},
 {"Facture N°": "F/24/000318", "Date": "31/01/2024", "SIRET": "552 100 554 00025", "Code client": "C-77/12", "Contrat": "CT 2023/14-B", "Net à payer": "250 000,00"},
]
def make(i, vals, rng):
    im = Image.new("RGB", (1654, 2339), "white"); d = ImageDraw.Draw(im)
    d.text((120, 110), "SOCIÉTÉ EXEMPLE SARL", font=F(44, True), fill="black")
    d.text((120, 170), "12 rue de l'Exemple, 1000 Ville — document fictif", font=F(26), fill="#444")
    d.text((1530, 110), "FACTURE", font=F(54, True), fill="black", anchor="ra")
    y = 300
    for k, v in vals.items():
        if k == list(vals)[-1]: continue
        d.text((120, y), f"{k} :", font=F(30, True), fill="black"); d.text((560, y), v, font=F(30), fill="black"); y += 58
    y += 40; cols = [120, 820, 1050, 1300]
    d.rectangle((110, y, 1544, y + 60), outline="black", width=2)
    for x, h in zip(cols, ["Désignation", "Qté", "P.U.", "Montant"]): d.text((x + 10, y + 14), h, font=F(28, True), fill="black")
    y += 60; tot = vals[list(vals)[-1]]
    for n, name in enumerate(rng.sample(["Câble 2,5 mm²", "Disjoncteur 16 A", "Tube PVC Ø20", "Prise étanche", "Gaine ICTA"], 3)):
        q = rng.randint(1, 40); pu = rng.randint(3, 900)
        for x, t in zip(cols, [name, str(q), f"{pu},00", f"{q*pu:,.2f}".replace(",", " ").replace(".", ",")]): d.text((x + 10, y + 14), t, font=F(28), fill="black")
        d.rectangle((110, y, 1544, y + 60), outline="black", width=1); y += 60
    y += 60; tk = list(vals)[-1]
    d.text((min(1050, 1534 - d.textlength(tot, font=F(34, True)) - d.textlength(f"{tk} :", font=F(34, True)) - 40), y), f"{tk} :", font=F(34, True), fill="black"); d.text((1534, y), tot, font=F(34, True), fill="black", anchor="ra")
    im.save(OUT / f"sym_{i}.pdf", resolution=200)
OUT.mkdir(exist_ok=True)
for i, s in enumerate(SETS): make(i, s, random.Random(i))
(OUT / "truth.json").write_text(json.dumps({f"sym_{i}": s for i, s in enumerate(SETS)}, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", len(SETS))
