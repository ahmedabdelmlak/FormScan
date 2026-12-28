"""Fictional invoices whose labels are written in many different ways (owner 2026-11-20: « we cannot know the millions of
invoices and put them in a list: if the invoice says TEL, keep TEL »). No real company.
python demo/make_labels.py -> demo/libelles/<layout>/copie_0N.pdf + truth.json

truth: for every copy, "header" = [[printed label, printed value], ...] (what FormScan must name and read) and
"totals" = [[printed label, amount], ...].

1_Abreviations   TEL / FAX / M.F. / R.C. without « : », « FACT. N° », « LE 12/03/2026 », « Code clt : »
2_Anglais        Invoice No: / Date: / Phone: / VAT ID: / Bill to: (name under it), Subtotal / VAT 19% / Total due
3_Libelle_dessus small labels ABOVE their values in boxes (N° FACTURE, DATE, CLIENT, TÉL. CLIENT, VOTRE RÉF.)
4_Plusieurs_par_ligne  « Tél/Fax : … / … — Email : … — RIB : … » and « Règlement : … — Échéance : … » on one line
5_Libelles_rares  « Réf. BC : », « Vendeur : », « Adr. : », « Port. : », « Matricule : », « Net à payer »
6_Sans_deux_points  « Facture n° 26/118 », « Client  Nom » with spaces only, « Tél  71… », « Mode de paiement  Virement »
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_variety import GREY, INK, LINE, W, font, inv_data, money, page, ruled_table, totals_box  # noqa: E402

OUT = Path(__file__).parent / "libelles"
BLUE = (20, 90, 140)
CLIENTS = ["Pharmacie Ennour", "Clinique Essalem", "Librairie El Amal", "Garage Ben Salah", "Café Le Jardin"]


def phone(rng):
    return f"{rng.choice([20, 22, 25, 50, 55, 98])} {rng.randint(100, 999)} {rng.randint(100, 999)}"


def table_and_totals(d, top, rows, labels, rate=0.19):
    ht = round(sum(r["total"] for r in rows), 3)
    tva = round(ht * rate, 3)
    ttc = round(ht + tva + 1.0, 3)
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, top, [110, 820, 1000, 1250, W - 110], labels[0], vals)
    amounts = [money(ht), money(tva), money(1.0), money(ttc)]
    tots = list(zip(labels[1], amounts))
    totals_box(d, 900, 1270, W - 110, bottom + 60, tots)
    return [list(t) for t in tots], {"total_ht": ht, "tva": tva, "total_ttc": ttc}


FR = (["Désignation", "Qté", "P.U.", "Montant"], ["Total HT", "TVA 19 %", "Timbre", "Total TTC"])


def abreviations(rng):
    im, d = page()
    num, date, code = f"26-{rng.randint(1000, 9999)}", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026", \
        f"C-{rng.randint(100, 999)}"
    client = rng.choice(CLIENTS)
    d.text((110, 110), "DELTA BUREAUTIQUE", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "TEL 71 234 567", font=font("arial.ttf", 26), fill=GREY)
    d.text((110, 210), "FAX 71 234 568", font=font("arial.ttf", 26), fill=GREY)
    d.text((110, 245), "M.F. 0987654B/A/M/000", font=font("arial.ttf", 26), fill=GREY)
    d.text((110, 280), "R.C. B01234562019", font=font("arial.ttf", 26), fill=GREY)
    d.text((W - 110, 120), f"FACT. N° {num}", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"LE {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((W - 110, 230), f"Code clt : {code}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 350), f"Doit : {client}", font=font("arialbd.ttf", 32), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 450, rows, FR)
    head = [["TEL", "71 234 567"], ["FAX", "71 234 568"], ["M.F.", "0987654B/A/M/000"], ["R.C.", "B01234562019"],
            ["FACT. N°", num], ["LE", date], ["Code clt", code], ["Doit", client]]
    return im, {"header": head, "totals": tots, "numero": num, "rows": rows, **sums}


def anglais(rng):
    im, d = page()
    num, date = f"INV-2026-{rng.randint(100, 999)}", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Blue Harbor Ltd", "Green Valley Farm", "Nova Print Shop", "Atlas Motors"])
    d.text((110, 110), "OMICRON TRADING", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "Phone: +216 71 555 010", font=font("arial.ttf", 26), fill=GREY)
    d.text((110, 210), "VAT ID: 7654321Z/A/M/000", font=font("arial.ttf", 26), fill=GREY)
    d.text((W - 110, 120), f"Invoice No: {num}", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date: {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 300), "Bill to:", font=font("arialbd.ttf", 28), fill=GREY)
    d.text((110, 340), client, font=font("arialbd.ttf", 32), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 450, rows, (["Description", "Qty", "Unit price", "Amount"],
                                                 ["Subtotal", "VAT 19%", "Stamp duty", "Total due"]))
    head = [["Phone", "+216 71 555 010"], ["VAT ID", "7654321Z/A/M/000"], ["Invoice No", num], ["Date", date],
            ["Bill to", client]]
    return im, {"header": head, "totals": tots, "numero": num, "rows": rows, **sums}


def libelle_dessus(rng):
    im, d = page()
    num, date = f"2026-{rng.randint(100, 999)}", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client, tel, ref = rng.choice(CLIENTS), phone(rng), f"BC{rng.randint(1000, 9999)}"
    d.text((110, 110), "EPSILON MATÉRIAUX", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "Zone industrielle, Sousse", font=font("arial.ttf", 26), fill=GREY)
    cells = [("N° FACTURE", num), ("DATE", date), ("CLIENT", client), ("TÉL. CLIENT", tel), ("VOTRE RÉF.", ref)]
    xs = [110, 400, 690, 1100, 1370, W - 110]
    for i, (lab, val) in enumerate(cells):
        d.rectangle((xs[i], 260, xs[i + 1], 360), outline=LINE, width=2)
        d.text((xs[i] + 14, 272), lab, font=font("arial.ttf", 20), fill=GREY)
        d.text((xs[i] + 14, 310), val, font=font("arialbd.ttf", 27), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 450, rows, FR)
    return im, {"header": [list(c) for c in cells], "totals": tots, "numero": num, "rows": rows, **sums}


def plusieurs(rng):
    im, d = page()
    num, date = f"F{rng.randint(10000, 99999)}", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(CLIENTS)
    pay, due = rng.choice(["Chèque", "Virement", "Espèces"]), rng.choice(["30 jours", "60 jours", "À réception"])
    d.text((110, 110), "ZETA INFORMATIQUE", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "Tél/Fax : 73 111 222 / 73 111 223 — Email : contact@zeta-info.example — RIB : 08 006 0123456789012 34",
           font=font("arial.ttf", 22), fill=GREY)
    d.text((W - 110, 240), f"Facture N° : {num}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((W - 110, 295), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 260), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 310), f"Règlement : {pay} — Échéance : {due}", font=font("arial.ttf", 28), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 420, rows, FR)
    head = [["Tél/Fax", "73 111 222 / 73 111 223"], ["Email", "contact@zeta-info.example"],
            ["RIB", "08 006 0123456789012 34"], ["Facture N°", num], ["Date", date], ["Client", client],
            ["Règlement", pay], ["Échéance", due]]
    return im, {"header": head, "totals": tots, "numero": num, "rows": rows, **sums}


def rares(rng):
    im, d = page()
    num, date = f"{rng.randint(100, 999)}/26", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client, ref, port = rng.choice(CLIENTS), f"BC-{rng.randint(100, 999)}", phone(rng)
    seller = rng.choice(["Sami", "Rim", "Hedi", "Nour"])
    d.text((110, 110), "ETA ÉLECTRO", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "Adr. : 12 rue de Marseille, Sfax", font=font("arial.ttf", 26), fill=GREY)
    d.text((110, 210), "Matricule : 5554443C/N/M/000", font=font("arial.ttf", 26), fill=GREY)
    d.text((W - 110, 120), f"Facture N° {num}", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 290), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 335), f"Port. : {port}", font=font("arial.ttf", 28), fill=INK)
    d.text((900, 290), f"Réf. BC : {ref}", font=font("arial.ttf", 28), fill=INK)
    d.text((900, 335), f"Vendeur : {seller}", font=font("arial.ttf", 28), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 440, rows, (FR[0], ["Total HT", "TVA 19 %", "Timbre", "Net à payer"]))
    head = [["Adr.", "12 rue de Marseille, Sfax"], ["Matricule", "5554443C/N/M/000"], ["Facture N°", num],
            ["Date", date], ["Client", client], ["Port.", port], ["Réf. BC", ref], ["Vendeur", seller]]
    return im, {"header": head, "totals": tots, "numero": num, "rows": rows, **sums}


def sans_deux_points(rng):
    im, d = page()
    num, date = f"26/{rng.randint(100, 999)}", f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client, pay = rng.choice(CLIENTS), rng.choice(["Chèque", "Virement", "Espèces"])
    d.text((110, 110), "THETA PAPIERS", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((110, 175), "Tél   74 321 000", font=font("arial.ttf", 26), fill=GREY)
    d.text((W - 110, 120), f"Facture n° {num}", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date   {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 290), "Client", font=font("arial.ttf", 28), fill=GREY)
    d.text((330, 290), client, font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 340), "Mode de paiement", font=font("arial.ttf", 28), fill=GREY)
    d.text((420, 340), pay, font=font("arialbd.ttf", 30), fill=INK)
    rows = inv_data(rng, rng.randint(4, 7))
    tots, sums = table_and_totals(d, 440, rows, FR)
    head = [["Tél", "74 321 000"], ["Facture n°", num], ["Date", date], ["Client", client],
            ["Mode de paiement", pay]]
    return im, {"header": head, "totals": tots, "numero": num, "rows": rows, **sums}


LAYOUTS = [("1_Abreviations", abreviations), ("2_Anglais", anglais), ("3_Libelle_dessus", libelle_dessus),
           ("4_Plusieurs_par_ligne", plusieurs), ("5_Libelles_rares", rares), ("6_Sans_deux_points", sans_deux_points)]


def main():
    truth = {}
    for k, (folder, fn) in enumerate(LAYOUTS):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(3):
            im, tr = fn(random.Random(93000 + 100 * k + c))
            name = f"copie_{c + 1:02d}"
            im.convert("RGB").save(dd / f"{name}.pdf", resolution=200)
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
