"""Weak-point tests (owner 2026-11-20: « propose other tests that may find weak points — do all in GPU »).
Fictional documents, nothing real. python demo/make_weak.py -> demo/faibles/<layout>/copie_0N.pdf + truth.json
Test: python tools/test_labels.py F gpu faibles [layout ...]

K1_Vide_premier   invoice: « Réf. BC : » and « Remarque : » EMPTY on the 1st copy, filled on the next ones
K2_Meme_valeur    form: born in X and « Fait à X » (same city), « Tél. domicile » = « Tél. travail »
K3_Dossier_mixte  forms, but the 2nd document of the folder is an invoice (no truth: it must not spoil the model)
K4_Bilingue       invoice French + Arabic labels (« Facture N° / رقم الفاتورة : … »)
K5_Formats        invoice: date in words « 12 mars 2026 », amounts « 1.234,500 DT »
K6_Avoir          credit note: returned quantities and amounts negative
K7_Libelle_place  form: label AFTER the value « 71 234 567 (Tél.) », two columns, a very long label
K8_Scan_abime     invoice: copy 1 stamp + signature over values, copy 2 turned 90°, copy 3 phone photo + stain
K9_Paysage        landscape invoice
K10_Quarante      form with 40 informations in 2 columns
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from make_hard_scan import signature, stain, stamp  # noqa: E402
from make_labels import CLIENTS, FR, phone, table_and_totals  # noqa: E402
from make_special import ar, arfont  # noqa: E402
from make_variety import (GREY, INK, LINE, W, font, inv_data, page, person, photo, ruled_table,  # noqa: E402
                          scanned, title_block)

OUT = Path(__file__).parent / "faibles"
BLUE = (20, 90, 140)


def day(rng):
    return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"


def head_left(d, name, lines):
    d.text((110, 110), name, font=font("arialbd.ttf", 44), fill=BLUE)
    for i, t in enumerate(lines):
        d.text((110, 175 + 35 * i), t, font=font("arial.ttf", 26), fill=GREY)


def vide_premier(rng, c):
    im, d = page()
    num, date, client = f"F{rng.randint(1000, 9999)}", day(rng), rng.choice(CLIENTS)
    ref = "" if c == 0 else f"BC-{rng.randint(100, 999)}"
    rem = "" if c == 0 else rng.choice(["Livraison urgente", "Payé par chèque", "Retour du carton"])
    head_left(d, "KAPPA FOURNITURES", ["MF : 1112223A/M/000"])
    d.text((W - 110, 120), f"Facture N° : {num}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((W - 110, 175), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 270), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 320), f"Réf. BC : {ref}", font=font("arial.ttf", 28), fill=INK)
    d.text((900, 320), f"Remarque : {rem}", font=font("arial.ttf", 28), fill=INK)
    rows = inv_data(rng, rng.randint(3, 6))
    tots, sums = table_and_totals(d, 420, rows, FR)
    head = [["MF", "1112223A/M/000"], ["Facture N°", num], ["Date", date], ["Client", client], ["Réf. BC", ref],
            ["Remarque", rem]]
    return im, {"kind": "invoice", "header": head, "totals": tots, **sums}


def meme_valeur(rng, c):
    im, d = page()
    p = person(rng)
    tel = p["tel"]
    title_block(d, "DEMANDE D'ADHÉSION")
    rows = [("Nom et prénom", f"{p['prenom']} {p['nom']}"), ("Lieu de naissance", p["ville"]), ("Tél. domicile", tel),
            ("Tél. travail", tel), ("Adresse", p["adresse"])]
    y = 330
    for lab, v in rows:
        fl = font("arialbd.ttf", 30)
        d.text((140, y), f"{lab} : ", font=fl, fill=INK)
        d.text((140 + d.textlength(f"{lab} : ", font=fl), y), v, font=font("arial.ttf", 30), fill=INK)
        y += 80
    d.text((140, y + 60), f"Fait à {p['ville']}, le {p['date']}", font=font("arial.ttf", 30), fill=INK)
    head = [list(r) for r in rows] + [["Fait à", p["ville"]], ["le", p["date"]]]
    return im, {"kind": "form", "header": head}


def mixte(rng, c):
    if c == 1:  # the 2nd document of the folder: an invoice
        im, tr = vide_premier(rng, 1)
        return im, None
    im, d = page()
    p = person(rng)
    title_block(d, "FICHE D'INSCRIPTION AU CLUB")
    rows = [("Nom", p["nom"]), ("Prénom", p["prenom"]), ("Date de naissance", p["naissance"]), ("Téléphone", p["tel"]),
            ("Ville", p["ville"])]
    y = 330
    for lab, v in rows:
        fl = font("arialbd.ttf", 30)
        d.text((140, y), f"{lab} : ", font=fl, fill=INK)
        d.text((140 + d.textlength(f"{lab} : ", font=fl), y), v, font=font("arial.ttf", 30), fill=INK)
        y += 80
    return im, {"kind": "form", "header": [list(r) for r in rows]}


def bilingue(rng, c):
    im, d = page()
    num, date, client = f"2026-{rng.randint(100, 999)}", day(rng), rng.choice(CLIENTS)
    d.text((110, 110), "LAMBDA DISTRIBUTION", font=font("arialbd.ttf", 42), fill=BLUE)
    d.text((W - 110, 110), ar("لمدا للتوزيع"), font=arfont(44, True), fill=BLUE, anchor="ra")
    lines = [("Facture N°", "رقم الفاتورة", num), ("Date", "التاريخ", date), ("Client", "الحريف", client),
             ("MF", "المعرف الجبائي", "4445556B/A/M/000")]
    y = 220
    for fr, arl, v in lines:
        d.text((110, y), f"{fr} / ", font=font("arialbd.ttf", 30), fill=INK)
        x = 110 + d.textlength(f"{fr} / ", font=font("arialbd.ttf", 30))
        d.text((x, y - 6), ar(arl), font=arfont(32, True), fill=INK)
        x += d.textlength(ar(arl), font=arfont(32, True))
        d.text((x, y), f" : {v}", font=font("arial.ttf", 30), fill=INK)
        y += 60
    rows = inv_data(rng, rng.randint(3, 6))
    tots, sums = table_and_totals(d, y + 50, rows, FR)
    head = [[f"{fr} / {arl}", v] for fr, arl, v in lines]
    return im, {"kind": "invoice", "header": head, "totals": tots, **sums}


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]


def dot_money(v):  # 1234.5 -> « 1.234,500 DT »
    s = f"{abs(v):,.3f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return ("-" if v < 0 else "") + s + " DT"


def totals_fmt(d, top, rows, labels, fmt, rate=0.19):
    ht = round(sum(r["total"] for r in rows), 3)
    tva = round(ht * rate, 3)
    timbre = 1.0 if ht > 0 else 0.0
    ttc = round(ht + tva + timbre, 3)
    vals = [[r["designation"], str(r["quantite"]), fmt(r["pu"]), fmt(r["total"])] for r in rows]
    bottom = ruled_table(d, top, [110, 760, 920, 1220, W - 110], labels[0], vals)
    items = list(zip(labels[1], [fmt(ht), fmt(tva), fmt(timbre), fmt(ttc)]))
    y = bottom + 60
    for i, (lab, v) in enumerate(items):
        d.rectangle((900, y + 66 * i, W - 110, y + 66 * (i + 1)), outline=LINE, width=2)
        d.text((1230, y + 66 * i + 33), lab, font=font("arialbd.ttf", 27), fill=INK, anchor="rm")
        d.text((W - 126, y + 66 * i + 33), v, font=font("arial.ttf", 27), fill=INK, anchor="rm")
    return [list(t) for t in items], {"total_ht": ht, "tva": tva, "total_ttc": ttc}


def formats(rng, c):
    im, d = page()
    num = f"FA{rng.randint(10000, 99999)}"
    dd, mm = rng.randint(1, 28), rng.randint(0, 11)
    date = f"{dd} {MOIS[mm]} 2026"
    client = rng.choice(CLIENTS)
    head_left(d, "MU MATÉRIEL MÉDICAL", ["Sfax, Tunisie"])
    d.text((W - 110, 120), f"Facture n° {num}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((W - 110, 175), f"Sfax, le {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 280), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    rows = [dict(r, pu=r["pu"] * 40, total=round(r["total"] * 40, 3)) for r in inv_data(rng, rng.randint(3, 6))]
    tots, sums = totals_fmt(d, 380, rows, FR, dot_money)
    head = [["Facture n°", num], ["le", date], ["Client", client]]
    return im, {"kind": "invoice", "header": head, "totals": tots, **sums}


def avoir(rng, c):
    im, d = page()
    num, ref, date, client = f"AV-{rng.randint(100, 999)}", f"F{rng.randint(1000, 9999)}", day(rng), rng.choice(CLIENTS)
    head_left(d, "NU PAPETERIE", ["MF : 9998887C/A/M/000"])
    d.text((W - 110, 120), "AVOIR", font=font("arialbd.ttf", 46), fill=(170, 30, 30), anchor="ra")
    d.text((W - 110, 185), f"Avoir N° : {num}", font=font("arialbd.ttf", 32), fill=INK, anchor="ra")
    d.text((W - 110, 235), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 290), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 340), f"Sur facture : {ref}", font=font("arial.ttf", 28), fill=INK)
    rows = [dict(r, quantite=-r["quantite"], total=-r["total"]) for r in inv_data(rng, rng.randint(2, 4))]
    money_neg = lambda v: f"{v:,.3f}".replace(",", " ").replace(".", ",")  # noqa: E731
    tots, sums = totals_fmt(d, 430, rows, FR, money_neg)
    head = [["MF", "9998887C/A/M/000"], ["Avoir N°", num], ["Date", date], ["Client", client], ["Sur facture", ref]]
    return im, {"kind": "invoice", "header": head, "totals": tots, **sums}


def libelle_place(rng, c):
    im, d = page()
    p = person(rng)
    nif = f"{rng.randint(1000000, 9999999)}{rng.choice('ABCDEFGH')}"
    title_block(d, "FICHE FOURNISSEUR")
    f30, b30 = font("arial.ttf", 30), font("arialbd.ttf", 30)
    d.text((140, 320), f"{p['tel']} ", font=f30, fill=INK)
    d.text((140 + d.textlength(f"{p['tel']} ", font=f30), 320), "(Tél.)", font=b30, fill=GREY)
    d.text((140, 400), "Contact : ", font=b30, fill=INK)
    d.text((140 + d.textlength("Contact : ", font=b30), 400), f"{p['prenom']} {p['nom']}", font=f30, fill=INK)
    d.text((900, 400), "Ville : ", font=b30, fill=INK)
    d.text((900 + d.textlength("Ville : ", font=b30), 400), p["ville"], font=f30, fill=INK)
    lab = "Numéro d'identification fiscale de l'entreprise"
    d.text((140, 480), f"{lab} : ", font=b30, fill=INK)
    d.text((140 + d.textlength(f"{lab} : ", font=b30), 480), nif, font=f30, fill=INK)
    head = [["Tél.", p["tel"]], ["Contact", f"{p['prenom']} {p['nom']}"], ["Ville", p["ville"]], [lab, nif]]
    return im, {"kind": "form", "header": head}


def scan_abime(rng, c):
    im, d = page()
    num, date, client, tel = f"{rng.randint(100, 999)}/26", day(rng), rng.choice(CLIENTS), phone(rng)
    head_left(d, "XI BUREAUTIQUE", ["MF : 2223334D/A/M/000"])
    d.text((W - 110, 120), f"Facture N° : {num}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((W - 110, 175), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 280), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((110, 330), f"Tél. client : {tel}", font=font("arial.ttf", 28), fill=INK)
    rows = inv_data(rng, rng.randint(3, 6))
    tots, sums = table_and_totals(d, 430, rows, FR)
    head = [["MF", "2223334D/A/M/000"], ["Facture N°", num], ["Date", date], ["Client", client], ["Tél. client", tel]]
    if c == 0:  # a stamp and a signature over the client and the phone
        stamp(im, 520, 310, 120, ["XI BUREAUTIQUE", "PAYÉ", date])
        signature(im, 300, 300)
        im = scanned(im, rng)
    elif c == 1:  # put in the scanner the wrong way: turned 90°
        im = im.rotate(90, expand=True)
    else:  # a phone photo with a coffee stain
        stain(im, 1200, 330, 110)
        im = photo(im, rng)
    return im, {"kind": "invoice", "header": head, "totals": tots, **sums}


def paysage(rng, c):
    im = Image.new("RGB", (2339, 1654), "white")
    d = ImageDraw.Draw(im)
    num, date, client = f"P-{rng.randint(1000, 9999)}", day(rng), rng.choice(CLIENTS)
    d.text((110, 90), "OMICRON TRANSPORTS", font=font("arialbd.ttf", 44), fill=BLUE)
    d.text((2339 - 110, 100), f"Facture N° : {num}", font=font("arialbd.ttf", 38), fill=INK, anchor="ra")
    d.text((2339 - 110, 155), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 170), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    rows = inv_data(rng, rng.randint(3, 5))
    ht = round(sum(r["total"] for r in rows), 3)
    tva = round(ht * 0.19, 3)
    ttc = round(ht + tva + 1.0, 3)
    from make_variety import money
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 280, [110, 1300, 1550, 1900, 2229], FR[0], vals)
    items = list(zip(FR[1], [money(ht), money(tva), money(1.0), money(ttc)]))
    for i, (lab, v) in enumerate(items):
        y = bottom + 40 + 62 * i
        d.rectangle((1550, y, 2229, y + 62), outline=LINE, width=2)
        d.text((1900, y + 31), lab, font=font("arialbd.ttf", 27), fill=INK, anchor="rm")
        d.text((2213, y + 31), v, font=font("arial.ttf", 27), fill=INK, anchor="rm")
    head = [["Facture N°", num], ["Date", date], ["Client", client]]
    return im, {"kind": "invoice", "header": head, "totals": [list(t) for t in items],
                "total_ht": ht, "tva": tva, "total_ttc": ttc}


LAB40 = ["Nom", "Prénom", "Date de naissance", "Lieu de naissance", "Nationalité", "CIN", "Délivrée le", "Profession",
         "Employeur", "Adresse", "Code postal", "Ville", "Gouvernorat", "Téléphone", "GSM", "Email", "Situation familiale",
         "Enfants", "Groupe sanguin", "Taille", "Poids", "Médecin", "Assurance", "N° assuré", "Banque", "Agence", "RIB",
         "Permis", "Catégorie", "Véhicule", "Immatriculation", "Langue", "Diplôme", "Année", "Établissement",
         "Personne à prévenir", "Tél. urgence", "Loisirs", "Observation", "Date d'inscription"]


def quarante(rng, c):
    im, d = page()
    p = person(rng)
    title_block(d, "DOSSIER COMPLET DU MEMBRE")
    words = ["Alpha", "Bravo", "Delta", "Echo", "Kilo", "Lima", "Oscar", "Sierra", "Tango", "Zoulou"]
    head = []
    for i, lab in enumerate(LAB40):
        if "Date" in lab or "le" == lab[-2:]:
            v = day(rng)
        elif any(k in lab for k in ("Tél", "GSM", "Téléphone")):
            v = phone(rng)
        elif lab in ("CIN", "N° assuré", "RIB", "Code postal", "Enfants", "Taille", "Poids", "Année"):
            v = str(rng.randint(1, 9)) + str(rng.randint(100, 99999))
        else:
            v = rng.choice(words) + " " + str(rng.randint(1, 99))
        head.append([lab, v])
        x = 100 if i < 20 else 860
        y = 290 + (i % 20) * 95
        fl = font("arialbd.ttf", 24)
        d.text((x, y), f"{lab} : ", font=fl, fill=INK)
        d.text((x + d.textlength(f"{lab} : ", font=fl), y), v, font=font("arial.ttf", 24), fill=INK)
    return im, {"kind": "form", "header": head}


LAYOUTS = [("K1_Vide_premier", vide_premier), ("K2_Meme_valeur", meme_valeur), ("K3_Dossier_mixte", mixte),
           ("K4_Bilingue", bilingue), ("K5_Formats", formats), ("K6_Avoir", avoir), ("K7_Libelle_place", libelle_place),
           ("K8_Scan_abime", scan_abime), ("K9_Paysage", paysage), ("K10_Quarante", quarante)]


def main():
    truth = {}
    for k, (folder, fn) in enumerate(LAYOUTS):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(3):
            im, tr = fn(random.Random(99000 + 100 * k + c), c)
            name = f"copie_{c + 1:02d}"
            im.convert("RGB").save(dd / f"{name}.pdf", resolution=200)
            if tr:
                truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
