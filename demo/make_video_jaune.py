"""Video « les cases jaunes » (owner 2026-11-21): one fictional supplier, 5 copies, each showing one case.
python demo/make_video_jaune.py -> demo/video_jaune/copie_0N.png

copie_01  clean, everything filled (the 1st document the app learns from); a line printed without a label
          (the client's address under « Client : ») -> « Sans libellé » on the check screen        (case 15)
copie_02  one line total printed wrong (qty x price != amount) -> yellow with the calculation      (case 21)
copie_03  a round blue stamp on the invoice number and the date -> yellow « tampon »               (case 26)
copie_04  « Bon de commande » written by hand, pale pencil -> if the AI misses it: yellow « Vide, mais… » (case 27)
copie_05  « Fax » left empty on the paper (optional) -> empty cell, NO yellow                       (case 28)
Nothing real: fictional company, names, numbers.
"""
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from make_stamps import put, round_stamp  # noqa: E402
from make_variety import W, H, INK, font, money, ruled_table, scanned, totals_box  # noqa: E402

OUT = Path(__file__).parent / "video_jaune"
ITEMS = [("Ramette papier A4 80 g", 18.500), ("Classeur à levier dos 8 cm", 6.900), ("Stylo bille bleu (boîte de 50)", 24.000),
         ("Toner laser noir TN-2420", 96.000), ("Agrafeuse métal 50 feuilles", 21.750)]
CLIENTS = [("Clinique Les Oliviers", "14, avenue Habib Bourguiba — Sousse 4000"),
           ("Cabinet Ben Salah", "3, rue de Marseille — Tunis 1000"),
           ("Société Sahel Agro", "Route de Monastir km 4 — Sousse 4060"),
           ("École Ibn Khaldoun", "22, rue Ali Belhouane — Nabeul 8000"),
           ("Pharmacie Ennour", "7, place de la Gare — Sfax 3000")]


def invoice(k, rng):
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    big, f, fb = font("arialbd.ttf", 54), font("arial.ttf", 34), font("arialbd.ttf", 34)
    d.text((110, 110), "ATLAS BUREAUTIQUE", font=big, fill=(20, 60, 130))
    d.text((110, 185), "Fournitures de bureau — 45, rue d'Espagne, Sfax 3000", font=f, fill=INK)
    d.text((110, 230), "M.F. : 1452389B/A/M/000      Tél. : 74 401 220", font=f, fill=INK)
    d.text((W - 560, 120), "FACTURE", font=font("arialbd.ttf", 64), fill=INK)
    num, date = f"FA-2026-{311 + k:04d}", f"{10 + k:02d}/11/2026"
    d.text((110, 340), f"Facture N° : {num}", font=fb, fill=INK)
    d.text((110, 395), f"Date : {date}", font=fb, fill=INK)
    name, addr = CLIENTS[k - 1]
    d.text((900, 340), f"Client : {name}", font=fb, fill=INK)
    d.text((900, 395), addr, font=f, fill=INK)  # printed under the client, no label of its own (case 15)
    bc = f"BC-{4470 + k}"
    d.text((110, 470), "Bon de commande :", font=f, fill=INK)
    if k == 4:  # pale pencil, by hand (case 27)
        d.text((430, 466), bc, font=font("segoepr.ttf", 36), fill=(150, 150, 160))
    else:
        d.text((430, 470), bc, font=f, fill=INK)
    d.text((900, 470), "Fax :", font=f, fill=INK)
    if k != 5:  # copie_05: optional, left empty on the paper (case 28)
        d.text((1000, 470), f"74 {rng.randint(100, 999)} {rng.randint(100, 999)}", font=f, fill=INK)
    rows = []
    for name_i, pu in rng.sample(ITEMS, 4):
        q = rng.randint(2, 12)
        rows.append({"designation": name_i, "quantite": q, "pu": pu, "total": round(q * pu, 3)})
    ht = round(sum(r["total"] for r in rows), 3)
    printed = [dict(r) for r in rows]
    if k == 2:  # one amount printed wrong (case 21): qty x price != amount, the totals stay right for the other lines
        printed[1]["total"] = round(printed[1]["total"] + 10, 3)
        ht = round(sum(r["total"] for r in printed), 3)
    tva = round(ht * 0.19, 3)
    ttc = round(ht + tva + 1.0, 3)
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in printed]
    bottom = ruled_table(d, 580, [110, 820, 1000, 1250, W - 110], ["Désignation", "Qté", "P.U.", "Montant"], vals)
    totals_box(d, 900, 1270, W - 110, bottom + 60,
               list(zip(["Total HT", "TVA 19 %", "Timbre", "Total TTC"], [money(ht), money(tva), money(1.0), money(ttc)])))
    d.text((110, H - 200), "Arrêtée la présente facture. Merci de votre confiance.", font=f, fill=INK)
    if k == 3:  # a round blue stamp on the number and the date (case 26)
        im = put(im, round_stamp(rng, (35, 60, 175)), (420, 380), rng.uniform(-20, 20), 0.85, rng)
    return scanned(im, rng)


def main():
    OUT.mkdir(exist_ok=True)
    for k in range(1, 6):
        invoice(k, random.Random(100 + k)).save(OUT / f"copie_{k:02d}.png")
    print("ok", OUT)


if __name__ == "__main__":
    main()
