"""Fictional test documents of very different layouts (no real person, no real company), to test FormScan before
selling it. 6 kinds of forms and 6 kinds of invoices, 2 copies of each with different data:
copy A = the first document (the model is learnt on it), copy B = a later document read with that model.
python demo/make_variety.py -> demo/variety/<layout>_A.png, _B.png + truth.json
Layouts follow what real documents do (forms: "label : value", dotted lines, checkboxes, a ruled grid, one letter per
box, blanks inside a sentence, handwriting on a scan; invoices: no ruled table, discount + FODEC, other column names,
client on the right, many small lines, a phone photo).
"""
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
OUT = HERE / "variety"
W, H = 1654, 2339
F = "C:/Windows/Fonts/"
INK, GREY, LINE = (25, 30, 40), (100, 108, 120), (60, 66, 80)
BLUE_INK = (25, 45, 140)


def font(name, size):
    return ImageFont.truetype(F + name, size)


def money(v):
    return f"{v:,.3f}".replace(",", " ").replace(".", ",")


PEOPLE = [("Karim", "Jaziri", "M"), ("Salma", "Ben Ammar", "F"), ("Youssef", "Trabelsi", "M"), ("Ines", "Gharbi", "F"),
          ("Mehdi", "Bouazizi", "M"), ("Rania", "Chaouch", "F"), ("Walid", "Mansouri", "M"), ("Amira", "Khelifi", "F")]
CITIES = ["Sfax", "Sousse", "Nabeul", "Bizerte", "Gabès", "Monastir", "Kairouan", "Béja"]
STREETS = ["Rue de la Liberté", "Avenue Habib Bourguiba", "Rue Ibn Khaldoun", "Rue des Oliviers", "Avenue de Carthage"]
PRODUCTS = [("Ramette papier A4", 12.5), ("Toner laser noir", 89.0), ("Clé USB 64 Go", 24.9), ("Souris sans fil", 18.5),
            ("Câble HDMI 2 m", 9.8), ("Classeur à levier", 4.75), ("Calculatrice", 27.0), ("Agenda 2027", 15.6),
            ("Lampe de bureau", 39.9), ("Casque audio", 56.0), ("Rallonge 5 prises", 21.4), ("Tapis de souris", 6.3)]


def person(rng):
    p = rng.choice(PEOPLE)
    return {"prenom": p[0], "nom": p[1], "sexe": p[2], "ville": rng.choice(CITIES),
            "adresse": f"{rng.randint(2, 98)} {rng.choice(STREETS)}", "cin": f"{rng.randint(10_000_000, 19_999_999)}",
            "tel": f"{rng.choice([2, 5, 9])}{rng.randint(0, 9)} {rng.randint(100, 999)} {rng.randint(100, 999)}",
            "naissance": f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1965, 2004)}",
            "date": f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"}


def page():
    im = Image.new("RGB", (W, H), "white")
    return im, ImageDraw.Draw(im)


def title_block(d, text, sub=None):
    d.text((W / 2, 150), text, font=font("arialbd.ttf", 54), fill=INK, anchor="mm")
    if sub:
        d.text((W / 2, 215), sub, font=font("arial.ttf", 28), fill=GREY, anchor="mm")


# ================================================================ FORMS
def f_patient(rng):
    """Two sections in boxes, 'Label : value' on two columns."""
    p = person(rng)
    im, d = page()
    title_block(d, "FICHE PATIENT", "Clinique Les Jasmins — exemple fictif")
    groupe = rng.choice(["A+", "O+", "B-", "AB+"])
    medecin = f"Dr {rng.choice(['Hamdi', 'Sassi', 'Lassoued', 'Ferchichi'])}"
    allergie = rng.choice(["Pénicilline", "Aucune", "Arachides", "Aspirine"])
    fields = {"Nom": p["nom"], "Prénom": p["prenom"], "Date de naissance": p["naissance"], "CIN": p["cin"],
              "Adresse": p["adresse"], "Ville": p["ville"], "Téléphone": p["tel"], "Groupe sanguin": groupe,
              "Allergies": allergie, "Médecin traitant": medecin, "Date d'admission": p["date"]}
    sections = [("Identité", ["Nom", "Prénom", "Date de naissance", "CIN"]),
                ("Contact", ["Adresse", "Ville", "Téléphone"]),
                ("Informations médicales", ["Groupe sanguin", "Allergies", "Médecin traitant", "Date d'admission"])]
    y = 330
    lab, val = font("arialbd.ttf", 30), font("arial.ttf", 30)
    for name, keys in sections:
        rows = math.ceil(len(keys) / 2)
        d.rectangle((110, y, W - 110, y + 70 + rows * 80), outline=LINE, width=3)
        d.rectangle((110, y, W - 110, y + 56), fill=(225, 236, 247))
        d.text((135, y + 28), name, font=font("arialbd.ttf", 30), fill=INK, anchor="lm")
        for i, k in enumerate(keys):
            x = 140 + (i % 2) * 720
            yy = y + 100 + (i // 2) * 80
            d.text((x, yy), f"{k} :", font=lab, fill=INK, anchor="lm")
            d.text((x + d.textlength(f"{k} : ", font=lab), yy), fields[k], font=val, fill=INK, anchor="lm")
        y += 70 + rows * 80 + 50
    d.text((W - 150, y + 120), "Signature du patient", font=font("arial.ttf", 26), fill=GREY, anchor="rm")
    return im, {"kind": "form", "fields": fields}


def f_conge(rng):
    """Dotted lines and checkboxes."""
    p = person(rng)
    im, d = page()
    title_block(d, "DEMANDE DE CONGÉ", "Société Delta Services — exemple fictif")
    kinds = ["Congé annuel", "Congé maladie", "Congé sans solde", "Récupération"]
    kind = rng.choice(kinds)
    days = rng.randint(2, 15)
    start = f"{rng.randint(1, 15):02d}/{rng.randint(1, 12):02d}/2026"
    service = rng.choice(["Comptabilité", "Logistique", "Ressources humaines", "Informatique"])
    fields = {"Nom et prénom": f"{p['prenom']} {p['nom']}", "Matricule": f"M-{rng.randint(1000, 9999)}", "Service": service,
              "Type de congé": kind, "Date de début": start, "Nombre de jours": str(days), "Motif": rng.choice(
                  ["Voyage familial", "Rendez-vous médical", "Raisons personnelles", "Déménagement"])}
    y = 330
    f = font("arial.ttf", 31)
    for k in ["Nom et prénom", "Matricule", "Service"]:
        d.text((130, y), f"{k} :", font=font("arialbd.ttf", 31), fill=INK, anchor="lm")
        x0 = 130 + d.textlength(f"{k} : ", font=font("arialbd.ttf", 31))
        for x in range(int(x0), W - 130, 14):
            d.point((x, y + 18), fill=GREY)
        d.text((x0 + 20, y - 2), fields[k], font=f, fill=INK, anchor="lm")
        y += 95
    d.text((130, y), "Type de congé :", font=font("arialbd.ttf", 31), fill=INK, anchor="lm")
    y += 70
    for i, k in enumerate(kinds):
        x = 160 + (i % 2) * 650
        yy = y + (i // 2) * 70
        d.rectangle((x, yy - 18, x + 36, yy + 18), outline=INK, width=3)
        if k == kind:
            d.line((x + 6, yy, x + 15, yy + 12), fill=INK, width=5)
            d.line((x + 15, yy + 12, x + 32, yy - 12), fill=INK, width=5)
        d.text((x + 56, yy), k, font=f, fill=INK, anchor="lm")
    y += 190
    for k in ["Date de début", "Nombre de jours", "Motif"]:
        d.text((130, y), f"{k} :", font=font("arialbd.ttf", 31), fill=INK, anchor="lm")
        x0 = 130 + d.textlength(f"{k} : ", font=font("arialbd.ttf", 31))
        for x in range(int(x0), W - 130, 14):
            d.point((x, y + 18), fill=GREY)
        d.text((x0 + 20, y - 2), fields[k], font=f, fill=INK, anchor="lm")
        y += 95
    d.text((200, y + 160), "Visa du responsable", font=font("arial.ttf", 26), fill=GREY, anchor="lm")
    d.text((W - 200, y + 160), "Signature de l'employé", font=font("arial.ttf", 26), fill=GREY, anchor="rm")
    return im, {"kind": "form", "fields": fields}


def f_grille(rng):
    """A ruled grid: labels in the left cells, values in the right cells (looks like a table!)."""
    p = person(rng)
    im, d = page()
    title_block(d, "FICHE D'INSCRIPTION", "Lycée pilote — année scolaire 2026/2027 — exemple fictif")
    classe = rng.choice(["1re année", "2e année Sciences", "3e année Maths", "Bac Informatique"])
    tuteur = f"{rng.choice(['Ali', 'Mohamed', 'Hela', 'Sonia'])} {p['nom']}"
    fields = {"Nom": p["nom"], "Prénom": p["prenom"], "Date de naissance": p["naissance"], "Lieu de naissance": p["ville"],
              "Classe demandée": classe, "Adresse": p["adresse"], "Nom du tuteur": tuteur, "Téléphone du tuteur": p["tel"],
              "Établissement précédent": rng.choice(["Collège Ibn Sina", "Collège El Amal", "Collège 2 Mars"])}
    y, rh = 330, 92
    x0, x1, x2 = 110, 640, W - 110
    for i, (k, v) in enumerate(fields.items()):
        d.rectangle((x0, y, x1, y + rh), fill=(236, 242, 249), outline=LINE, width=2)
        d.rectangle((x1, y, x2, y + rh), outline=LINE, width=2)
        d.text((x0 + 22, y + rh / 2), k, font=font("arialbd.ttf", 29), fill=INK, anchor="lm")
        d.text((x1 + 22, y + rh / 2), v, font=font("arial.ttf", 30), fill=INK, anchor="lm")
        y += rh
    d.rectangle((x0, 330, x2, y), outline=LINE, width=4)
    return im, {"kind": "form", "fields": fields}


def f_attestation(rng):
    """The values are blanks inside sentences."""
    p = person(rng)
    im, d = page()
    title_block(d, "ATTESTATION SUR L'HONNEUR")
    civ = "Monsieur" if p["sexe"] == "M" else "Madame"
    ne = "né" if p["sexe"] == "M" else "née"
    motif = rng.choice(["une demande de bourse", "un dossier de logement", "une inscription universitaire"])
    fields = {"Nom et prénom": f"{p['prenom']} {p['nom']}", "Date de naissance": p["naissance"], "Lieu de naissance": p["ville"],
              "CIN": p["cin"], "Adresse": f"{p['adresse']}, {p['ville']}", "Motif": motif, "Fait le": p["date"]}
    text = [f"Je soussigné(e) {civ} {fields['Nom et prénom']}, {ne} le {p['naissance']} à {p['ville']},",
            f"titulaire de la carte d'identité nationale n° {p['cin']},",
            f"demeurant au {fields['Adresse']},",
            "atteste sur l'honneur l'exactitude des renseignements fournis",
            f"dans le cadre de {motif}.", "",
            f"Fait à {p['ville']}, le {p['date']}."]
    y = 420
    for line in text:
        d.text((140, y), line, font=font("times.ttf", 38), fill=INK)
        y += 78
    d.text((W - 200, y + 120), "Signature", font=font("timesi.ttf", 34), fill=GREY, anchor="rm")
    # the words PRINTED before each value (owner's rule: names are what is printed) — accepted names besides the above
    printed = {"Nom et prénom": ["Je soussigné(e)"], "Date de naissance": ["né le", "née le"], "Lieu de naissance": ["à"],
               "CIN": ["carte d'identité nationale n°"], "Adresse": ["demeurant au"],
               "Motif": ["dans le cadre de", "le cadre de une"], "Fait le": ["le"]}
    return im, {"kind": "form", "fields": fields, "printed": printed}


def f_peigne(rng):
    """One letter per box (comb fields), like official forms."""
    p = person(rng)
    im, d = page()
    title_block(d, "DEMANDE DE CARTE D'ADHÉRENT", "Association sportive — écrire en majuscules, une lettre par case")
    fields = {"Nom": p["nom"].upper(), "Prénom": p["prenom"].upper(), "CIN": p["cin"], "Date de naissance": p["naissance"],
              "Ville": p["ville"].upper(), "Téléphone": p["tel"].replace(" ", "")}
    y = 360
    box = 58
    for k, v in fields.items():
        d.text((120, y + box / 2), k, font=font("arialbd.ttf", 30), fill=INK, anchor="lm")
        n = max(len(v.replace("/", "")) + 2, 10) if k not in ("CIN", "Date de naissance", "Téléphone") else len(v.replace("/", ""))
        x = 520
        chars = v.replace("/", "")
        for i in range(min(n, 18)):
            d.rectangle((x, y, x + box, y + box), outline=LINE, width=2)
            if i < len(chars):
                d.text((x + box / 2, y + box / 2), chars[i], font=font("cour.ttf", 38), fill=INK, anchor="mm")
            x += box
            if k == "Date de naissance" and i in (1, 3):
                d.text((x + 12, y + box / 2), "/", font=font("arial.ttf", 36), fill=INK, anchor="mm")
                x += 24
        y += 130
    return im, {"kind": "form", "fields": fields}


def f_manuscrit(rng):
    """Handwriting in blue ink on a printed form, scanned a bit crooked."""
    p = person(rng)
    im, d = page()
    title_block(d, "BON DE SORTIE DE MATÉRIEL", "Service technique — exemple fictif")
    item = rng.choice(["Ordinateur portable", "Vidéoprojecteur", "Perceuse", "Appareil photo"])
    fields = {"Nom": f"{p['prenom']} {p['nom']}", "Service": rng.choice(["Maintenance", "Formation", "Atelier"]),
              "Matériel": item, "Quantité": str(rng.randint(1, 4)), "Date de sortie": p["date"],
              "Date de retour prévue": f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2027"}
    y = 360
    hand = font("Inkfree.ttf", 46)
    for k, v in fields.items():
        d.text((140, y), f"{k} :", font=font("arial.ttf", 32), fill=INK, anchor="lm")
        x0 = 140 + d.textlength(f"{k} : ", font=font("arial.ttf", 32))
        d.line((x0, y + 24, W - 160, y + 24), fill=GREY, width=2)
        d.text((x0 + 30, y - 4), v, font=hand, fill=BLUE_INK, anchor="lm")
        y += 120
    im = im.rotate(rng.uniform(-1.6, 1.6), resample=Image.BICUBIC, fillcolor=(250, 250, 247))
    return scanned(im, rng), {"kind": "form", "fields": fields}


def hand(im, xy, text, size=46, angle=0.0, fnt="Inkfree.ttf", color=BLUE_INK):
    """Handwriting pasted on the page: any size, slanted, even over the printed lines (it is not clipped)."""
    f = font(fnt, size)
    box = ImageDraw.Draw(im).textbbox((0, 0), text, font=f)
    layer = Image.new("RGBA", (box[2] + 40, box[3] + 40), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((20, 20), text, font=f, fill=color + (255,))
    if angle:
        layer = layer.rotate(angle, resample=Image.BICUBIC, expand=True)
    im.paste(layer, (int(xy[0]), int(xy[1])), layer)


def f_deborde(rng):
    """Filled by hand, without care: values bigger than their box, crossing the lines, over the printed label,
    above the line, slanted, an address on two lines. Scanned a bit crooked."""
    p = person(rng)
    im, d = page()
    title_block(d, "FICHE D'INSCRIPTION", "Club sportif — exemple fictif")
    nom = rng.choice(["Ben Abdallah Trabelsi", "Bouazizi El Mansouri", "Chaouch Ben Romdhane"])
    sport = rng.choice(["Natation", "Judo", "Basket-ball", "Tennis de table"])
    urgence = f"{rng.choice(['Mounir', 'Leila', 'Sami', 'Nadia'])} {p['tel'][:2]} {rng.randint(100, 999)} {rng.randint(100, 999)}"
    adr1 = f"{rng.randint(3, 97)} {rng.choice(STREETS)}"
    adr2 = f"Cité {rng.choice(['El Amal', 'Ennour', 'Essalem', 'Ezzouhour'])}"
    fields = {"Nom": nom, "Prénom": p["prenom"], "Date de naissance": p["naissance"], "Téléphone": p["tel"],
              "Adresse": f"{adr1} {adr2}", "Ville": p["ville"], "Sport choisi": sport,
              "Personne à prévenir": urgence}
    lab = font("arial.ttf", 24)
    # boxes: 2 columns, a small printed label in the top-left corner of each box
    X0, X1, X2 = 110, W // 2, W - 110
    rows = [("Nom", "Prénom"), ("Date de naissance", "Téléphone"), ("Adresse", "Ville"), ("Sport choisi", "Personne à prévenir")]
    top, bh = 330, 150
    for r, (a, b) in enumerate(rows):
        y = top + r * bh
        d.rectangle((X0, y, X1, y + bh), outline=LINE, width=3)
        d.rectangle((X1, y, X2, y + bh), outline=LINE, width=3)
        d.text((X0 + 14, y + 10), a, font=lab, fill=GREY)
        d.text((X1 + 14, y + 10), b, font=lab, fill=GREY)
    y = lambda r: top + r * bh  # noqa: E731
    hand(im, (X0 + 60, y(0) + 38), nom, 64, rng.uniform(-2, 2))                    # too big: runs into the next box
    hand(im, (X1 + 120, y(0) - 30), p["prenom"], 54, 3)                            # above the box, over its top line
    hand(im, (X0 + 30, y(1) + 30), p["naissance"], 58, -7, "segoepr.ttf")          # slanted
    hand(im, (X1 + 30, y(1) + 80), p["tel"], 52)                                   # low: crosses the bottom line
    hand(im, (X0 + 150, y(2) + 22), adr1, 46, 0, "segoesc.ttf")                    # two lines, the second one out
    hand(im, (X0 + 40, y(2) + 95), adr2, 46, -2, "segoesc.ttf")
    hand(im, (X1 + 6, y(2) + 4), p["ville"], 60, 0)                                # over the printed label
    hand(im, (X0 + 20, y(3) + 70), sport, 40, 4, "segoepr.ttf")
    hand(im, (X1 + 40, y(3) + 50), urgence, 48, -3)
    d = ImageDraw.Draw(im)
    d.text((X0, top + 4 * bh + 80), "Je certifie l'exactitude des renseignements ci-dessus.", font=font("arial.ttf", 26), fill=GREY)
    d.text((X2 - 340, top + 4 * bh + 160), "Signature", font=font("arial.ttf", 26), fill=GREY)
    hand(im, (X2 - 380, top + 4 * bh + 190), p["prenom"][0] + ". " + nom.split()[0], 52, 8)
    im = im.rotate(rng.uniform(-1.4, 1.4), resample=Image.BICUBIC, fillcolor=(250, 250, 247))
    return scanned(im, rng), {"kind": "form", "fields": fields}


# ================================================================ INVOICES
def inv_data(rng, n, discount=False):
    rows = []
    for i in range(n):
        name, pu = PRODUCTS[(i * 5 + rng.randint(0, 11)) % len(PRODUCTS)]
        q = rng.randint(1, 30)
        rem = rng.choice([0, 5, 10]) if discount else 0
        net = round(pu * (1 - rem / 100), 3)
        rows.append({"designation": name, "quantite": q, "pu": pu, "remise": rem, "pu_net": net, "total": round(q * net, 3)})
    return rows


def totals_of(rows, fodec=False):
    ht = round(sum(r["total"] for r in rows), 3)
    fo = round(ht * 0.01, 3) if fodec else 0.0
    tva = round((ht + fo) * 0.19, 3)
    return {"total_ht": ht, "fodec": fo, "tva": tva, "timbre": 1.0, "total_ttc": round(ht + fo + tva + 1.0, 3)}


def supplier(d, name, x=110, y=110, right=False):
    a = "ra" if right else "la"
    d.text((x, y), name, font=font("arialbd.ttf", 44), fill=(20, 90, 140), anchor=a)
    d.text((x, y + 60), "MF : 1234567A/M/000 — Tél : 71 000 000", font=font("arial.ttf", 25), fill=GREY, anchor=a)


def i_sans_grille(rng):
    """No ruled table: the columns are only aligned text, a line under the titles."""
    rows = inv_data(rng, rng.randint(6, 9))
    t = totals_of(rows)
    num = f"FA-{rng.randint(100, 999)}/26"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Pharmacie El Amen", "Café Le Jardin", "Garage Ennour", "Cabinet Dr Hamdi"])
    im, d = page()
    supplier(d, "OMEGA DISTRIBUTION")
    d.text((W - 110, 120), f"Facture {num}", font=font("arialbd.ttf", 42), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 320), f"Client : {client}", font=font("arialbd.ttf", 32), fill=INK)
    cols = [(110, "Désignation", "l"), (900, "Qté", "r"), (1180, "Prix unitaire", "r"), (W - 110, "Montant", "r")]
    y = 470
    for x, h, al in cols:
        d.text((x, y), h, font=font("arialbd.ttf", 30), fill=INK, anchor="la" if al == "l" else "ra")
    d.line((110, y + 50, W - 110, y + 50), fill=INK, width=3)
    y += 80
    for r in rows:
        vals = [r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])]
        for (x, _, al), v in zip(cols, vals):
            d.text((x, y), v, font=font("arial.ttf", 29), fill=INK, anchor="la" if al == "l" else "ra")
        y += 62
    d.line((110, y + 10, W - 110, y + 10), fill=GREY, width=1)
    y += 50
    for k, lab in (("total_ht", "Total HT"), ("tva", "TVA 19 %"), ("timbre", "Timbre fiscal"), ("total_ttc", "Total TTC")):
        d.text((1180, y), lab, font=font("arialbd.ttf", 30), fill=INK, anchor="ra")
        d.text((W - 110, y), money(t[k]), font=font("arial.ttf", 30), fill=INK, anchor="ra")
        y += 58
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t}


def ruled_table(d, top, cols, heads, rows_vals, rh=64, size=27, fill=(232, 240, 248), vlines=True, zebra=False):
    d.rectangle((cols[0], top, cols[-1], top + rh), fill=fill)
    for c, h in enumerate(heads):
        d.text(((cols[c] + cols[c + 1]) / 2, top + rh / 2), h, font=font("arialbd.ttf", size), fill=INK, anchor="mm")
    for i, vals in enumerate(rows_vals):
        y = top + rh * (i + 1)
        if zebra and i % 2:
            d.rectangle((cols[0], y, cols[-1], y + rh), fill=(245, 247, 250))
        for c, v in enumerate(vals):
            if c == 0 or not any(ch.isdigit() for ch in v[:1]):
                d.text((cols[c] + 14, y + rh / 2), v, font=font("arial.ttf", size), fill=INK, anchor="lm")
            else:
                d.text((cols[c + 1] - 14, y + rh / 2), v, font=font("arial.ttf", size), fill=INK, anchor="rm")
    bottom = top + rh * (len(rows_vals) + 1)
    d.rectangle((cols[0], top, cols[-1], bottom), outline=LINE, width=3)
    if vlines:
        for x in cols[1:-1]:
            d.line((x, top, x, bottom), fill=LINE, width=2)
    d.line((cols[0], top + rh, cols[-1], top + rh), fill=LINE, width=3)
    for i in range(2, len(rows_vals) + 1):
        d.line((cols[0], top + rh * i, cols[-1], top + rh * i), fill=(185, 190, 200), width=1)
    return bottom


def totals_box(d, x0, x1, x2, y, items):
    d.rectangle((x0, y, x2, y + 66 * len(items)), outline=LINE, width=3)
    d.line((x1, y, x1, y + 66 * len(items)), fill=LINE, width=2)
    for i, (lab, v) in enumerate(items):
        yy = y + 66 * i
        if i:
            d.line((x0, yy, x2, yy), fill=LINE, width=2)
        d.text((x1 - 16, yy + 33), lab, font=font("arialbd.ttf", 27), fill=INK, anchor="rm")
        d.text((x2 - 16, yy + 33), v, font=font("arial.ttf", 27), fill=INK, anchor="rm")
    return y + 66 * len(items)


def i_remise(rng):
    """Discount column + net price + FODEC 1 %."""
    rows = inv_data(rng, rng.randint(5, 8), discount=True)
    t = totals_of(rows, fodec=True)
    num = f"{rng.randint(2026001, 2026999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Société Atlas", "Hôtel Les Pins", "Clinique Essalem", "École Les Etoiles"])
    im, d = page()
    supplier(d, "SIGMA ÉQUIPEMENTS")
    d.text((110, 290), f"FACTURE N° {num}", font=font("arialbd.ttf", 46), fill=INK)
    d.text((W - 110, 300), f"Le {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 380), f"Client : {client}", font=font("arial.ttf", 30), fill=INK)
    cols = [110, 230, 760, 950, 1090, 1270, W - 110]
    heads = ["Qté", "Désignation", "P.U. brut", "Remise %", "P.U. net", "Total HT"]
    vals = [[str(r["quantite"]), r["designation"], money(r["pu"]), f"{r['remise']} %", money(r["pu_net"]), money(r["total"])]
            for r in rows]
    bottom = ruled_table(d, 480, cols, heads, vals, size=26)
    totals_box(d, 900, 1270, W - 110, bottom + 60, [("Total HT", money(t["total_ht"])), ("FODEC 1 %", money(t["fodec"])),
                                                     ("TVA 19 %", money(t["tva"])), ("Timbre", money(1.0)),
                                                     ("Net à payer", money(t["total_ttc"]))])
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t}


def i_client_droite(rng):
    """Client box on the right, zebra rows without vertical lines, totals box on the LEFT."""
    rows = inv_data(rng, rng.randint(5, 8))
    t = totals_of(rows)
    num = f"F{rng.randint(10000, 99999)}"
    date = f"{rng.randint(1, 28):02d}-{rng.randint(1, 12):02d}-2026"
    client = rng.choice(["Boulangerie Ennasr", "Librairie Al Kitab", "Studio Photo Nour"])
    im, d = page()
    supplier(d, "KAPPA TECH")
    d.rectangle((900, 260, W - 110, 470), outline=LINE, width=3)
    d.text((930, 285), "Facturé à :", font=font("arial.ttf", 26), fill=GREY)
    d.text((930, 330), client, font=font("arialbd.ttf", 32), fill=INK)
    d.text((930, 385), f"{rng.choice(STREETS)}, {rng.choice(CITIES)}", font=font("arial.ttf", 27), fill=INK)
    d.text((110, 300), "FACTURE", font=font("arialbd.ttf", 56), fill=(20, 90, 140))
    d.text((110, 390), f"N° {num}   ·   Date {date}", font=font("arial.ttf", 30), fill=INK)
    cols = [110, 820, 1000, 1250, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 560, cols, ["Article", "Quantité", "Prix unitaire", "Montant"], vals, vlines=False, zebra=True,
                         fill=(210, 228, 240))
    totals_box(d, 110, 470, 800, bottom + 60, [("Total HT", money(t["total_ht"])), ("TVA 19 %", money(t["tva"])),
                                              ("Timbre fiscal", money(1.0)), ("Total TTC", money(t["total_ttc"]))])
    return im, {"kind": "invoice", "numero": num, "date": date.replace("-", "/"), "client": client, "rows": rows, **t}


def i_compacte(rng):
    """Many small lines on one page (22 to 26 articles)."""
    rows = inv_data(rng, rng.randint(22, 26))
    t = totals_of(rows)
    num = f"FC-{rng.randint(1000, 9999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Supérette Al Baraka", "Bureau Plus", "Imprimerie Moderne"])
    im, d = page()
    supplier(d, "ZETA GROSSISTE")
    d.text((110, 270), f"Facture n° {num} du {date}", font=font("arialbd.ttf", 36), fill=INK)
    d.text((110, 330), f"Client : {client}", font=font("arial.ttf", 28), fill=INK)
    cols = [110, 860, 1010, 1240, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 400, cols, ["Désignation", "Qté", "P.U. HT", "Total HT"], vals, rh=52, size=23)
    totals_box(d, 960, 1240, W - 110, bottom + 40, [("Total HT", money(t["total_ht"])), ("TVA 19 %", money(t["tva"])),
                                                    ("Timbre", money(1.0)), ("Total TTC", money(t["total_ttc"]))])
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t}


def i_libelles(rng):
    """Other words everywhere: 'Montant hors taxes', 'Montant TVA', 'Net à payer'; Times font."""
    rows = inv_data(rng, rng.randint(5, 7))
    t = totals_of(rows)
    num = f"{rng.randint(100, 999)}/2026"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Mme Salma Ben Ammar", "M. Karim Jaziri", "Ste Medina Trade"])
    im, d = page()
    d.text((W / 2, 140), "ETS. LAMBDA & FILS", font=font("timesbd.ttf", 52), fill=INK, anchor="mm")
    d.text((W / 2, 200), "Matériel électrique — Gros et détail", font=font("timesi.ttf", 30), fill=GREY, anchor="mm")
    d.text((110, 300), f"Facture N° : {num}", font=font("timesbd.ttf", 36), fill=INK)
    d.text((110, 355), f"Date de facturation : {date}", font=font("times.ttf", 32), fill=INK)
    d.text((110, 410), f"Doit : {client}", font=font("times.ttf", 32), fill=INK)
    cols = [110, 260, 900, 1180, W - 110]
    vals = [[str(i + 1), r["designation"], f"{r['quantite']} x {money(r['pu'])}", money(r["total"])] for i, r in enumerate(rows)]
    bottom = ruled_table(d, 500, cols, ["N°", "Libellé", "Quantité x Prix", "Valeur"], vals, size=27)
    y = bottom + 60
    for lab, k in (("Montant hors taxes", "total_ht"), ("Montant TVA (19 %)", "tva"), ("Droit de timbre", "timbre"),
                   ("NET À PAYER", "total_ttc")):
        d.text((1200, y), f"{lab} :", font=font("timesbd.ttf", 31), fill=INK, anchor="ra")
        d.text((W - 110, y), money(t[k]), font=font("times.ttf", 31), fill=INK, anchor="ra")
        y += 60
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, "combined_qty": True, **t}


def i_photo(rng):
    """A normal ruled invoice, taken with a phone: crooked, shadow, blur, noise."""
    rows = inv_data(rng, rng.randint(5, 8))
    t = totals_of(rows)
    num = f"F-26-{rng.randint(100, 999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Restaurant El Bey", "Pharmacie Centrale", "Auto École Rapide"])
    im, d = page()
    supplier(d, "THETA FOURNITURES")
    d.text((110, 290), f"FACTURE N° {num}", font=font("arialbd.ttf", 46), fill=INK)
    d.text((W - 110, 300), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 380), f"Client : {client}", font=font("arial.ttf", 30), fill=INK)
    cols = [110, 830, 1000, 1250, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 480, cols, ["Désignation", "Qté", "P.U. HT", "Total HT"], vals)
    totals_box(d, 960, 1250, W - 110, bottom + 60, [("Total HT", money(t["total_ht"])), ("TVA 19 %", money(t["tva"])),
                                                    ("Timbre", money(1.0)), ("Total TTC", money(t["total_ttc"]))])
    return photo(im, rng), {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t}


# ================================================================ scan / photo look
def scanned(im, rng):
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    px = im.load()
    for _ in range(25000):
        x, y = rng.randrange(W), rng.randrange(H)
        v = rng.randint(150, 235)
        px[x, y] = (v, v, v)
    return im


def photo(im, rng):
    bg = Image.new("RGB", (W + 260, H + 260), (120, 110, 95))
    im = im.rotate(rng.uniform(-3, 3), resample=Image.BICUBIC, expand=True, fillcolor=(120, 110, 95))
    bg.paste(im, ((bg.width - im.width) // 2, (bg.height - im.height) // 2))
    shade = Image.linear_gradient("L").resize(bg.size).rotate(35)
    dark = Image.new("RGB", bg.size, (60, 55, 50))
    bg = Image.composite(bg, Image.blend(bg, dark, 0.35), shade.point(lambda v: 150 + v * 105 // 255))
    bg = bg.filter(ImageFilter.GaussianBlur(1.1))
    return bg.resize((int(bg.width * 0.82), int(bg.height * 0.82)))


LAYOUTS = {
    "formulaire_patient": f_patient, "formulaire_conge_cases": f_conge, "formulaire_grille": f_grille,
    "formulaire_attestation_phrases": f_attestation, "formulaire_peigne": f_peigne, "formulaire_manuscrit_scan": f_manuscrit,
    "facture_sans_grille": i_sans_grille, "facture_remise_fodec": i_remise, "facture_client_droite": i_client_droite,
    "facture_compacte_25_lignes": i_compacte, "facture_autres_libelles": i_libelles, "facture_photo_telephone": i_photo,
    "formulaire_manuscrit_deborde": f_deborde,
}


def main():
    OUT.mkdir(exist_ok=True)
    truth = {}
    for k, (name, fn) in enumerate(LAYOUTS.items()):
        for copy in "ABC":  # C: a 3rd document of the folder (the app compares the 1st one with up to 3 others)
            rng = random.Random(1000 * k + {"A": 1, "B": 2, "C": 3}[copy])
            im, t = fn(rng)
            im.save(OUT / f"{name}_{copy}.png")
            truth[f"{name}_{copy}"] = t
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", len(truth), "documents")


if __name__ == "__main__":
    main()
