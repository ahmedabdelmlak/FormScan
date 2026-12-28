"""Fictional FORMS whose labels are written in many different ways (owner 2026-11-20: « make sure it works for forms
too »: names = the printed labels, values = what is written, no guessed name). No real person or company.
python demo/make_form_labels.py -> demo/libelles_form/<layout>/copie_0N.pdf + truth.json

truth: for every copy, "kind": "form", "header" = [[printed label, written value], ...]

F1_Abreviations    NOM / PRÉNOM / TEL / CIN N° / DN / ADR. without « : » (values typed)
F2_Anglais         REGISTRATION FORM: Full name: / Date of birth: / Phone: / Email: / Emergency contact:
F3_Libelle_dessus  a grid of boxes, small printed label ABOVE a handwritten value
F4_Plusieurs       « Nom : …   Prénom : … », « Né(e) le : … à : … », « Tél : … — GSM : … » on one line
F5_Rares           « Matr. : », « Grade : », « Affectation : », « Réf. dossier : », « Obs. : »
F6_Pointilles      « Nom et prénom : ........ » dotted lines filled by hand, « Fait à … le … »
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_variety import BLUE_INK, GREY, INK, LINE, W, font, hand, page, person, title_block  # noqa: E402

OUT = Path(__file__).parent / "libelles_form"


def typed(d, x, y, lab, val, sep=" ", size=30):
    fl, fv = font("arialbd.ttf", size), font("arial.ttf", size)
    d.text((x, y), lab + sep, font=fl, fill=INK)
    d.text((x + d.textlength(lab + sep, font=fl), y), val, font=fv, fill=INK)


def abreviations(rng):
    im, d = page()
    p = person(rng)
    title_block(d, "FICHE DE RENSEIGNEMENTS", "Service du personnel")
    head = [["NOM", p["nom"].upper()], ["PRÉNOM", p["prenom"]], ["TEL", p["tel"]], ["CIN N°", p["cin"]],
            ["DN", p["naissance"]], ["ADR.", f"{p['adresse']}, {p['ville']}"]]
    y = 340
    for lab, val in head:
        typed(d, 140, y, lab, val, sep="   ")
        y += 80
    d.text((W - 200, y + 120), "Signature", font=font("arial.ttf", 26), fill=GREY, anchor="rm")
    return im, {"kind": "form", "header": head}


def anglais(rng):
    im, d = page()
    p = person(rng)
    em = f"{p['prenom'].lower()}.{p['nom'].lower().replace(' ', '')}@mail.example"
    other = person(rng)
    title_block(d, "REGISTRATION FORM", "Summer language course")
    head = [["Full name", f"{p['prenom']} {p['nom']}"], ["Date of birth", p["naissance"]], ["Phone", p["tel"]],
            ["Email", em], ["Emergency contact", f"{other['prenom']} {other['nom']} {other['tel']}"]]
    y = 340
    for lab, val in head:
        typed(d, 140, y, lab, val, sep=": ")
        y += 85
    return im, {"kind": "form", "header": head}


def dessus(rng):
    im, d = page()
    p = person(rng)
    title_block(d, "DEMANDE DE CARTE D'ACCÈS")
    head = [["NOM", p["nom"]], ["PRÉNOM", p["prenom"]], ["DATE DE NAISSANCE", p["naissance"]],
            ["N° CIN", p["cin"]], ["GSM", p["tel"]], ["VILLE", p["ville"]]]
    xs, ys = [130, 827, W - 130], [320, 470, 620, 770]
    for i, (lab, val) in enumerate(head):
        x0, x1, y0, y1 = xs[i % 2], xs[i % 2 + 1], ys[i // 2], ys[i // 2 + 1]
        d.rectangle((x0, y0, x1, y1), outline=LINE, width=2)
        d.text((x0 + 14, y0 + 10), lab, font=font("arial.ttf", 22), fill=GREY)
        hand(im, (x0 + 20, y0 + 42), val, size=44)
    return im, {"kind": "form", "header": head}


def plusieurs(rng):
    im, d = page()
    p = person(rng)
    gsm = f"{rng.choice([2, 5, 9])}{rng.randint(0, 9)} {rng.randint(100, 999)} {rng.randint(100, 999)}"
    title_block(d, "BULLETIN D'INSCRIPTION")
    typed(d, 140, 340, "Nom :", p["nom"])
    typed(d, 900, 340, "Prénom :", p["prenom"])
    typed(d, 140, 430, "Né(e) le :", p["naissance"])
    typed(d, 900, 430, "à :", p["ville"])
    typed(d, 140, 520, "Tél :", f"{p['tel']}   —   ")
    typed(d, 900, 520, "GSM :", gsm)
    typed(d, 140, 610, "Adresse :", p["adresse"])
    head = [["Nom", p["nom"]], ["Prénom", p["prenom"]], ["Né(e) le", p["naissance"]], ["à", p["ville"]],
            ["Tél", p["tel"]], ["GSM", gsm], ["Adresse", p["adresse"]]]
    return im, {"kind": "form", "header": head}


def rares(rng):
    im, d = page()
    p = person(rng)
    matr, ref = f"{rng.randint(10000, 99999)}", f"RD-{rng.randint(100, 999)}/26"
    grade = rng.choice(["Technicien", "Ingénieur", "Administrateur", "Agent"])
    aff = rng.choice(["Direction régionale", "Bureau d'ordre", "Atelier central"])
    obs = rng.choice(["Néant", "À revoir", "Dossier complet"])
    title_block(d, "FICHE DE MUTATION")
    head = [["Matr.", matr], ["Nom et prénom", f"{p['nom']} {p['prenom']}"], ["Grade", grade],
            ["Affectation", aff], ["Réf. dossier", ref], ["Obs.", obs]]
    y = 340
    for lab, val in head:
        typed(d, 140, y, lab, val, sep=" : ")
        y += 85
    return im, {"kind": "form", "header": head}


def pointilles(rng):
    im, d = page()
    p = person(rng)
    title_block(d, "ATTESTATION DE PRÉSENCE")
    lab = font("arial.ttf", 32)
    head = [["Nom et prénom", f"{p['prenom']} {p['nom']}"], ["Profession", rng.choice(["Enseignant", "Comptable",
                                                                                         "Infirmière", "Étudiant"])],
            ["Fait à", p["ville"]], ["le", p["date"]]]
    y = 360
    for k, (lb, val) in enumerate(head[:2]):
        d.text((140, y), f"{lb} :", font=lab, fill=INK, anchor="lm")
        x0 = 140 + d.textlength(f"{lb} : ", font=lab)
        d.text((x0, y + 8), "." * int((W - 160 - x0) / 9), font=font("arial.ttf", 18), fill=GREY, anchor="lm")
        hand(im, (x0 + 30, y - 46), val, size=46)
        y += 110
    y += 40
    d.text((140, y), "Fait à", font=lab, fill=INK, anchor="lm")
    d.text((240, y + 8), "." * 40, font=font("arial.ttf", 18), fill=GREY, anchor="lm")
    hand(im, (260, y - 46), head[2][1], size=46)
    d.text((700, y), "le", font=lab, fill=INK, anchor="lm")
    d.text((740, y + 8), "." * 40, font=font("arial.ttf", 18), fill=GREY, anchor="lm")
    hand(im, (760, y - 46), head[3][1], size=46)
    d.text((W - 200, y + 160), "Signature et cachet", font=font("arial.ttf", 26), fill=GREY, anchor="rm")
    return im, {"kind": "form", "header": head}


def phrases(rng):
    """An attestation in sentences: every blank changes from one copy to the next, even the training's name."""
    im, d = page()
    p = person(rng)
    ville2 = rng.choice(["Tunis", "Ariana", "Mahdia", "Tozeur"])
    form = rng.choice(["comptabilité avancée", "secourisme", "langue anglaise", "soudure à l'arc"])
    title_block(d, "DÉCLARATION SUR L'HONNEUR")
    txt = [f"Je soussigné(e) {p['prenom']} {p['nom']}, né(e) le {p['naissance']} à {p['ville']},",
           f"demeurant au {p['adresse']}, déclare participer à la formation {form}.",
           "Je m'engage à respecter le règlement intérieur.", "", f"Fait à {ville2}, le {p['date']}."]
    y = 340
    for line in txt:
        d.text((140, y), line, font=font("times.ttf", 36), fill=INK)
        y += 70
    d.text((W - 200, y + 100), "Signature", font=font("timesi.ttf", 32), fill=GREY, anchor="rm")
    head = [["Je soussigné(e)", f"{p['prenom']} {p['nom']}"], ["né(e) le", p["naissance"]], ["à", p["ville"]],
            ["demeurant au", p["adresse"]], ["participer à la formation", form], ["Fait à", ville2], ["le", p["date"]]]
    return im, {"kind": "form", "header": head}


def phrases_motif(rng):
    """Copies 1 and 2 give the SAME reason (« dans le cadre de … »), copy 3 another one: only the 3rd shows it is filled."""
    phrases_motif.n = getattr(phrases_motif, "n", -1) + 1
    im, d = page()
    p = person(rng)
    motif = "une inscription universitaire" if phrases_motif.n % 3 < 2 else "un dossier de logement"
    title_block(d, "ATTESTATION SUR L'HONNEUR")
    txt = [f"Je soussigné(e) {p['prenom']} {p['nom']}, né(e) le {p['naissance']} à {p['ville']},",
           "atteste sur l'honneur l'exactitude des renseignements fournis",
           f"dans le cadre de {motif}.", "", f"Fait à Tunis, le {p['date']}."]
    y = 340
    for line in txt:
        d.text((140, y), line, font=font("times.ttf", 36), fill=INK)
        y += 70
    head = [["Je soussigné(e)", f"{p['prenom']} {p['nom']}"], ["né(e) le", p["naissance"]], ["à", p["ville"]],
            ["dans le cadre de", motif], ["le", p["date"]]]
    return im, {"kind": "form", "header": head}


LAYOUTS = [("F1_Abreviations", abreviations), ("F2_Anglais", anglais), ("F3_Libelle_dessus", dessus),
           ("F4_Plusieurs", plusieurs), ("F5_Rares", rares), ("F6_Pointilles", pointilles), ("F7_Phrases", phrases), ("F8_Motif_3e", phrases_motif)]


def main():
    truth = {}
    for k, (folder, fn) in enumerate(LAYOUTS):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c in range(3):
            im, tr = fn(random.Random(95000 + 100 * k + c))
            name = f"copie_{c + 1:02d}"
            im.convert("RGB").save(dd / f"{name}.pdf", resolution=200)
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
