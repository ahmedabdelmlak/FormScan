"""Fictional forms with tick boxes (squares and round ones, ticked with ✓, X, a filled dot or a pen stroke), 3 copies:
A = first document, B = other answers, C = other answers + scan noise. No real person or company.
python demo/make_boxes.py -> demo/boxes/<layout>_A/B/C.png + truth.json  (truth: question -> ticked options)"""
import json
import random
import sys
from pathlib import Path

from PIL import ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from make_variety import BLUE_INK, GREY, INK, W, font, page, person, scanned, title_block  # noqa: E402

OUT = Path(__file__).parent / "boxes"

QUESTIONS = [
    ("Situation de famille", ["Célibataire", "Marié(e)", "Divorcé(e)", "Veuf(ve)"], 1),
    ("Type de contrat", ["CDI", "CDD", "Stage"], 1),
    ("Moyen de transport", ["Voiture", "Bus", "Train", "À pied"], 2),
    ("Avez-vous un véhicule de service", ["Oui", "Non"], 1),
    ("Langues parlées", ["Arabe", "Français", "Anglais", "Italien"], 3),
]


def mark(d, x, y, s, how, color):
    if how == "check":
        d.line((x + s * 0.18, y + s * 0.55, x + s * 0.42, y + s * 0.8), fill=color, width=max(3, s // 7))
        d.line((x + s * 0.42, y + s * 0.8, x + s * 0.9, y + s * 0.15), fill=color, width=max(3, s // 7))
    elif how == "x":
        d.line((x + s * 0.15, y + s * 0.15, x + s * 0.85, y + s * 0.85), fill=color, width=max(3, s // 7))
        d.line((x + s * 0.85, y + s * 0.15, x + s * 0.15, y + s * 0.85), fill=color, width=max(3, s // 7))
    elif how == "dot":
        d.ellipse((x + s * 0.25, y + s * 0.25, x + s * 0.75, y + s * 0.75), fill=color)
    else:  # a pen stroke that goes out of the box
        d.line((x - s * 0.2, y + s * 0.6, x + s * 0.5, y + s * 0.9), fill=color, width=max(3, s // 6))
        d.line((x + s * 0.5, y + s * 0.9, x + s * 1.3, y - s * 0.3), fill=color, width=max(3, s // 6))


def f_cases(rng, round_boxes=False, inline=False):
    p = person(rng)
    im, d = page()
    title_block(d, "FICHE DU PERSONNEL" if not round_boxes else "QUESTIONNAIRE D'INSCRIPTION",
                "Service des ressources humaines — exemple fictif")
    f, fb = font("arial.ttf", 30), font("arialbd.ttf", 30)
    y = 330
    name = f"{p['prenom']} {p['nom']}"
    d.text((130, y), "Nom et prénom :", font=fb, fill=INK, anchor="lm")
    d.text((420, y), name, font=f, fill=INK, anchor="lm")
    y += 110
    truth = {"Nom et prénom": name}
    s = 34
    for q, opts, most in QUESTIONS:
        k = rng.randint(1, most)
        chosen = rng.sample(opts, k)
        truth[q] = [o for o in opts if o in chosen]
        if inline:  # "Question :  □ A   □ B   □ C" on one line
            d.text((130, y), f"{q} :", font=fb, fill=INK, anchor="lm")
            x = 130 + d.textlength(f"{q} :  ", font=fb) + 20
            rows = [(x, y)]
            for o in opts:
                if x + 60 + d.textlength(o, font=f) > W - 130:
                    y += 70
                    x = 180 + d.textlength(f"{q} :  ", font=fb)
                bx = (x, y - s // 2, x + s, y + s // 2)
                (d.ellipse if round_boxes else d.rectangle)(bx, outline=INK, width=3)
                if o in chosen:
                    mark(d, x, y - s // 2, s, rng.choice(["check", "x", "dot", "pen"]) if not round_boxes else "dot",
                         rng.choice([INK, BLUE_INK]))
                d.text((x + s + 16, y), o, font=f, fill=INK, anchor="lm")
                x += s + 16 + d.textlength(o, font=f) + 60
            y += 100
        else:  # the question, then the options under it, two per line
            d.text((130, y), f"{q} :", font=fb, fill=INK, anchor="lm")
            y += 66
            for i, o in enumerate(opts):
                x = 170 + (i % 2) * 640
                yy = y + (i // 2) * 64
                bx = (x, yy - s // 2, x + s, yy + s // 2)
                (d.ellipse if round_boxes else d.rectangle)(bx, outline=INK, width=3)
                if o in chosen:
                    mark(d, x, yy - s // 2, s, rng.choice(["check", "x", "dot", "pen"]), rng.choice([INK, BLUE_INK]))
                d.text((x + s + 18, yy), o, font=f, fill=INK, anchor="lm")
            y += 64 * ((len(opts) + 1) // 2) + 50
    d.text((W - 200, y + 80), "Signature :", font=font("arial.ttf", 26), fill=GREY, anchor="rm")
    return im, {"kind": "form", "fields": {k: v for k, v in truth.items()}}


LAYOUTS = {"cases_carrees": lambda r: f_cases(r), "cases_rondes_en_ligne": lambda r: f_cases(r, round_boxes=True, inline=True),
           "cases_carrees_en_ligne": lambda r: f_cases(r, inline=True)}


def main():
    OUT.mkdir(exist_ok=True)
    truth = {}
    for k, (name, fn) in enumerate(LAYOUTS.items()):
        for copy in "ABC":
            rng = random.Random(9000 + 100 * k + "ABC".index(copy))
            im, t = fn(rng)
            if copy == "C":
                im = scanned(im, rng)
            im.save(OUT / f"{name}_{copy}.png")
            truth[f"{name}_{copy}"] = t
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", len(truth), "documents")


if __name__ == "__main__":
    main()
