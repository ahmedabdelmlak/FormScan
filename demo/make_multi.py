"""Fictional test documents with SEVERAL tables on one page (stage 2), 2 copies each (A = first document, B = later).
No real company or person. python demo/make_multi.py -> demo/multi/<layout>_A.png, _B.png + truth.json

facture_deux_tableaux   invoice: articles table + a second table (returnable packaging) + totals
formulaire_avec_tableau form: "label : value" fields + a table of requested items
releve_energie          utility bill: titles box + rows box (one table), a taxes table, amount to pay, due date
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_variety import (CITIES, GREY, INK, LINE, PRODUCTS, STREETS, W, font, inv_data, money, page,  # noqa: E402
                          person, ruled_table, supplier, totals_box, totals_of, title_block)

OUT = Path(__file__).parent / "multi"
PACKS = [("Caisse plastique", 2.5), ("Palette bois", 12.0), ("Bidon 20 L", 4.0), ("Fût métal", 18.0), ("Casier verre", 3.2)]
ITEMS = ["Chaise de bureau", "Écran 24 pouces", "Clavier", "Armoire métallique", "Lampe LED", "Rallonge électrique",
         "Agrafeuse", "Classeur", "Téléphone fixe", "Imprimante laser"]


def i_deux_tableaux(rng):
    rows = inv_data(rng, rng.randint(4, 6))
    packs = []
    for k in range(rng.randint(2, 4)):
        name, dep = PACKS[(k * 2 + rng.randint(0, 4)) % len(PACKS)]
        q = rng.randint(1, 12)
        packs.append({"ref": f"EMB-{rng.randint(10, 99)}", "emballage": name, "quantite": q, "consigne": dep,
                      "montant": round(q * dep, 3)})
    t = totals_of(rows)
    num = f"FD-{rng.randint(1000, 9999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Épicerie Ennour", "Restaurant El Bahja", "Supérette Assalem", "Café des Amis"])
    im, d = page()
    supplier(d, "DELTA BOISSONS")
    d.text((W - 110, 120), f"Facture {num}", font=font("arialbd.ttf", 42), fill=INK, anchor="ra")
    d.text((W - 110, 180), f"Date : {date}", font=font("arial.ttf", 30), fill=INK, anchor="ra")
    d.text((110, 300), f"Client : {client}", font=font("arialbd.ttf", 32), fill=INK)
    cols = [110, 820, 1000, 1250, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    bottom = ruled_table(d, 420, cols, ["Désignation", "Quantité", "Prix unitaire", "Montant"], vals)
    y = bottom + 70
    d.text((110, y), "Emballages consignés", font=font("arialbd.ttf", 32), fill=(20, 90, 140))
    cols2 = [110, 330, 820, 1000, 1250, W - 110]
    vals2 = [[p["ref"], p["emballage"], str(p["quantite"]), money(p["consigne"]), money(p["montant"])] for p in packs]
    bottom2 = ruled_table(d, y + 60, cols2, ["Réf", "Emballage", "Qté", "Consigne", "Montant"], vals2,
                          fill=(240, 232, 220))
    totals_box(d, 900, 1270, W - 110, bottom2 + 70, [("Total HT", money(t["total_ht"])), ("TVA 19 %", money(t["tva"])),
                                                     ("Timbre", money(1.0)), ("Total TTC", money(t["total_ttc"]))])
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t,
                "tables": {"Emballages consignés": packs}}


def f_avec_tableau(rng):
    p = person(rng)
    p["name"] = f"{p['prenom']} {p['nom']}"
    service = rng.choice(["Comptabilité", "Ressources humaines", "Atelier", "Accueil", "Informatique"])
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    motif = rng.choice(["Nouveau bureau", "Remplacement", "Nouvel employé", "Matériel en panne"])
    items = []
    for k in range(rng.randint(3, 5)):
        items.append({"article": ITEMS[(k * 3 + rng.randint(0, 9)) % len(ITEMS)], "quantite": rng.randint(1, 6),
                      "observation": rng.choice(["Urgent", "Normal", "À livrer au 2e étage", "Avant fin du mois"])})
    im, d = page()
    title_block(d, "DEMANDE DE MATÉRIEL", "Service des moyens généraux — exemple fictif")
    y = 330
    for lab, val in (("Nom et prénom", p["name"]), ("Service", service), ("Date de la demande", date), ("Motif", motif)):
        d.text((110, y), f"{lab} :", font=font("arial.ttf", 30), fill=INK)
        d.text((520, y), val, font=font("arialbd.ttf", 30), fill=INK)
        d.line((510, y + 42, W - 110, y + 42), fill=(170, 175, 185), width=1)
        y += 90
    y += 30
    d.text((110, y), "Matériel demandé", font=font("arialbd.ttf", 32), fill=(20, 90, 140))
    cols = [110, 800, 1000, W - 110]
    vals = [[it["article"], str(it["quantite"]), it["observation"]] for it in items]
    bottom = ruled_table(d, y + 60, cols, ["Article", "Quantité", "Observation"], vals)
    d.text((110, bottom + 120), "Signature du demandeur :", font=font("arial.ttf", 28), fill=GREY)
    d.text((1000, bottom + 120), "Visa du responsable :", font=font("arial.ttf", 28), fill=GREY)
    return im, {"kind": "form", "fields": {"Nom et prénom": p["name"], "Service": service, "Date de la demande": date,
                                          "Motif": motif}, "tables": {"Matériel demandé": items}}


def r_energie(rng):
    ref = f"{rng.randint(10000, 99999)} {rng.randint(100, 999)} {rng.randint(0, 9)}"
    num = str(rng.randint(70000000, 79999999))
    pp = person(rng)
    name = f"{pp['prenom']} {pp['nom']}".upper()
    addr = f"{rng.choice(STREETS)}, {rng.choice(CITIES)}"
    old = rng.randint(30000, 60000)
    q = rng.randint(150, 600)
    pu = 0.176
    ht = round(q * pu, 3)
    fixed = 5.6
    conso = round(ht + fixed, 3)
    taxes = [("Contribution CL", 5, 0.4), ("Contribution RTT", 4, 0.8), ("FTE", q, 0.005)]
    taxes = [{"libelle": n, "quantite": qq, "pu": p_, "montant": round(qq * p_, 3)} for n, qq, p_ in taxes]
    tva = round((conso + sum(t["montant"] for t in taxes)) * 0.13, 3)
    taxes.append({"libelle": "TVA 13 %", "quantite": "", "pu": "", "montant": tva})
    total = round(conso + sum(t["montant"] for t in taxes), 3)
    pay = float(round(total))
    due = f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    im, d = page()
    d.text((110, 100), "SDEN", font=font("arialbd.ttf", 54), fill=(20, 90, 140))
    d.text((110, 170), "Société de Distribution d'Énergie du Nord — exemple fictif", font=font("arial.ttf", 25), fill=GREY)
    d.text((W - 110, 110), "FACTURE SUR RELEVÉ", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.rectangle((110, 250, W - 110, 450), outline=LINE, width=3)
    d.text((140, 275), f"Référence : {ref}", font=font("arialbd.ttf", 30), fill=INK)
    d.text((140, 330), name, font=font("arialbd.ttf", 30), fill=INK)
    d.text((140, 380), addr, font=font("arial.ttf", 28), fill=INK)
    d.text((W - 140, 275), f"N° facture : {num}", font=font("arial.ttf", 28), fill=INK, anchor="ra")
    d.text((W - 140, 330), f"Période : 2026-0{rng.randint(1, 4)}-01 au 2026-0{rng.randint(5, 9)}-01",
           font=font("arial.ttf", 28), fill=INK, anchor="ra")
    # the titles in one ruled box, the rows in the next box (like real utility bills)
    cols = [110, 330, 560, 780, 1000, 1220, W - 110]
    heads = ["Index nouveau", "Index ancien", "Quantité (1)", "P.U. (2)", "Montant HT (3)", "Libellés"]
    top = 520
    d.rectangle((cols[0], top, cols[-1], top + 90), fill=(225, 236, 246), outline=LINE, width=3)
    for c, h in enumerate(heads):
        d.text(((cols[c] + cols[c + 1]) / 2, top + 45), h, font=font("arialbd.ttf", 24), fill=INK, anchor="mm")
        if c:
            d.line((cols[c], top, cols[c], top + 90), fill=LINE, width=2)
    r_top = top + 120
    d.rectangle((cols[0], r_top, cols[-1], r_top + 140), outline=LINE, width=3)
    lines = [[str(old + q), str(old), str(q), f"{pu:.3f}", f"{ht:.3f}", "Électricité éclairage"],
             ["", "", "", "", f"{fixed:.3f}", "Redevances fixes"]]
    for i, vals in enumerate(lines):
        yy = r_top + 35 + 65 * i
        for c, v in enumerate(vals):
            d.text(((cols[c] + cols[c + 1]) / 2, yy), v, font=font("arial.ttf", 26), fill=INK, anchor="mm")
    d.text((cols[-1] - 20, r_top + 175), f"Total consommation : {conso:.3f}", font=font("arialbd.ttf", 28), fill=INK,
           anchor="ra")
    # taxes table
    y = r_top + 260
    d.text((110, y), "Taxes et redevances", font=font("arialbd.ttf", 30), fill=(20, 90, 140))
    tcols = [110, 760, 1000, 1250, W - 110]
    tvals = [[t["libelle"], str(t["quantite"]), (f"{t['pu']:.3f}" if t["pu"] != "" else ""), f"{t['montant']:.3f}"]
             for t in taxes]
    bottom = ruled_table(d, y + 55, tcols, ["Libellé", "Quantité", "P.U.", "Montant"], tvals, fill=(236, 236, 236))
    # amount to pay box + due date
    y = bottom + 70
    d.rectangle((110, y, 760, y + 150), outline=(180, 40, 40), width=4)
    d.text((140, y + 25), "Montant à payer", font=font("arialbd.ttf", 30), fill=(180, 40, 40))
    d.text((140, y + 80), f"{pay:.3f} DT", font=font("arialbd.ttf", 40), fill=(180, 40, 40))
    d.text((W - 110, y + 40), f"Montant total : {total:.3f}", font=font("arial.ttf", 28), fill=INK, anchor="ra")
    d.text((W - 110, y + 95), f"Date limite de paiement : {due}", font=font("arialbd.ttf", 28), fill=INK, anchor="ra")
    return im, {"kind": "invoice", "numero": num, "reference": ref, "client": name, "montant_a_payer": pay, "due": due,
                "rows": [{"quantite": q, "pu": pu, "total": ht}], "tables": {"Taxes et redevances": taxes}}


def i_grande(rng):
    """A big invoice: articles (10 lines) + returnable packaging + returns + lots, then totals (4 tables on one page)."""
    rows = inv_data(rng, 10)
    t = totals_of(rows)
    num = f"GF-{rng.randint(10000, 99999)}"
    date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    client = rng.choice(["Hypermarché El Amen", "Centrale d'achat Ennour", "Groupe Assalem"])
    packs = [{"ref": f"EMB-{rng.randint(10, 99)}", "emballage": PACKS[k][0], "quantite": rng.randint(1, 9),
              "consigne": PACKS[k][1]} for k in range(3)]
    for p_ in packs:
        p_["montant"] = round(p_["quantite"] * p_["consigne"], 3)
    rets = [{"bl": f"BL-{rng.randint(100, 999)}", "article": PRODUCTS[k * 2][0], "quantite": rng.randint(1, 5),
             "motif": rng.choice(["Abîmé", "Erreur de commande", "Date courte"])} for k in range(3)]
    lots = [{"article": PRODUCTS[k * 3 + 1][0], "lot": f"L{rng.randint(10000, 99999)}",
             "peremption": f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2027", "quantite": rng.randint(5, 60)}
            for k in range(3)]
    im, d = page()
    supplier(d, "OMEGA GROS")
    d.text((W - 110, 110), f"Facture {num}", font=font("arialbd.ttf", 40), fill=INK, anchor="ra")
    d.text((W - 110, 165), f"Date : {date}", font=font("arial.ttf", 28), fill=INK, anchor="ra")
    d.text((110, 250), f"Client : {client}", font=font("arialbd.ttf", 30), fill=INK)
    cols = [110, 820, 1000, 1250, W - 110]
    vals = [[r["designation"], str(r["quantite"]), money(r["pu"]), money(r["total"])] for r in rows]
    y = ruled_table(d, 320, cols, ["Désignation", "Quantité", "Prix unitaire", "Montant"], vals, rh=50, size=24)
    def block(y, title, heads, cols, vals, fill):
        d.text((110, y + 40), title, font=font("arialbd.ttf", 28), fill=(20, 90, 140))
        return ruled_table(d, y + 85, cols, heads, vals, rh=50, size=24, fill=fill)
    y = block(y, "Emballages consignés", ["Réf", "Emballage", "Qté", "Consigne", "Montant"], [110, 330, 820, 1000, 1250, W - 110],
              [[p_["ref"], p_["emballage"], str(p_["quantite"]), money(p_["consigne"]), money(p_["montant"])] for p_ in packs],
              (240, 232, 220))
    y = block(y, "Retours", ["N° BL", "Article", "Qté", "Motif"], [110, 330, 900, 1050, W - 110],
              [[r["bl"], r["article"], str(r["quantite"]), r["motif"]] for r in rets], (232, 240, 232))
    y = block(y, "Lots et péremption", ["Article", "N° lot", "Péremption", "Qté"], [110, 760, 1000, 1300, W - 110],
              [[l_["article"], l_["lot"], l_["peremption"], str(l_["quantite"])] for l_ in lots], (238, 232, 244))
    totals_box(d, 900, 1270, W - 110, y + 60, [("Total HT", money(t["total_ht"])), ("TVA 19 %", money(t["tva"])),
                                              ("Timbre", money(1.0)), ("Total TTC", money(t["total_ttc"]))])
    return im, {"kind": "invoice", "numero": num, "date": date, "client": client, "rows": rows, **t,
                "tables": {"Emballages consignés": packs, "Retours": rets, "Lots et péremption": lots}}


LAYOUTS = {"facture_deux_tableaux": i_deux_tableaux, "formulaire_avec_tableau": f_avec_tableau,
           "releve_energie": r_energie, "facture_grande_4_tableaux": i_grande}


def main():
    OUT.mkdir(exist_ok=True)
    truth = {}
    for k, (name, fn) in enumerate(LAYOUTS.items()):
        for copy in "AB":
            rng = random.Random(5000 + 1000 * k + (1 if copy == "A" else 2))
            im, t = fn(rng)
            im.save(OUT / f"{name}_{copy}.png")
            truth[f"{name}_{copy}"] = t
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", len(truth), "documents")


if __name__ == "__main__":
    main()
