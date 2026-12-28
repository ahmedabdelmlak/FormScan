"""Empty boxes (owner 2026-11-21): a box left empty on the paper is NOT flagged; a box with writing that the AI
returned empty IS flagged. No AI needed (unread_flags only looks at ink). Run: python tools/test_unread.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import invoice  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


W, H = 1240, 1754
font = ImageFont.truetype("arial.ttf", 30)
hand = ImageFont.truetype("segoepr.ttf" if Path("C:/Windows/Fonts/segoepr.ttf").exists() else "arial.ttf", 34)
LABELS = [("nom", "Nom :", 300), ("tel", "Téléphone :", 400), ("ville", "Ville :", 500), ("motif", "Motif :", 600)]


def page(values, dx=0, dy=0, dust=False, rule=False):
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((80 + dx, 120 + dy), "FICHE DE RENSEIGNEMENTS", font=font, fill="black")
    for k, lab, y in LABELS:
        d.text((80 + dx, y + dy), lab, font=font, fill="black")
        d.line((300 + dx, y + 40 + dy, 1100 + dx, y + 40 + dy), fill=(120, 120, 120), width=1)  # dotted line to write on
        v = values.get(k)
        if v:
            d.text((320 + dx, y - 4 + dy), v, font=hand, fill=(20, 40, 160))
    if dust:
        import random
        rnd = random.Random(3)
        for _ in range(400):
            x, y = rnd.randrange(W), rnd.randrange(H)
            d.point((x, y), fill=(90, 90, 90))
    if rule:  # a scanner line across the Ville box
        d.line((60, 520 + dy, 1180, 521 + dy), fill=(60, 60, 60), width=2)
    return im


tmp = Path(tempfile.mkdtemp(prefix="unread_"))
first = page({"nom": "Sami Ben Ali", "tel": "98 123 456", "ville": "Sfax", "motif": "Inscription"})
first.save(tmp / "exemple.png")
boxes = {k: [300 / W, (y - 8) / H, 720 / W, (y + 44) / H] for k, _, y in LABELS}
model = {"_dir": tmp, "example": "exemple.png", "boxes": boxes,
         "header": [{"key": k, "name": lab.rstrip(" :")} for k, lab, _ in LABELS], "totals": [], "columns": []}
ALL_EMPTY = {k: "" for k, _, _ in LABELS}

# 1. a copy with every box filled, all read: nothing
p = page({"nom": "Leila Trabelsi", "tel": "22 555 777", "ville": "Tunis", "motif": "Stage"})
check("tout rempli et lu : rien en jaune", invoice.unread_flags(p, model, {"nom": "x", "tel": "x", "ville": "x", "motif": "x"}) == [])
# 2. optional boxes left empty on the paper, read empty: nothing (the owner's real-world case)
p = page({"nom": "Leila Trabelsi"})
check("cases vraiment vides : rien en jaune", invoice.unread_flags(p, model, {**ALL_EMPTY, "nom": "Leila"}) == [],
      invoice.unread_flags(p, model, {**ALL_EMPTY, "nom": "Leila"}))
# 3. written, but the AI gave "": flagged
p = page({"nom": "Leila Trabelsi", "ville": "Gabès", "motif": "Bourse"})
got = invoice.unread_flags(p, model, {**ALL_EMPTY, "nom": "Leila"})
check("écrit mais non lu : jaune sur Ville et Motif seulement", sorted(got) == ["header.motif", "header.ville"], got)
# 4. a short value (2 digits) written, missed
p = page({"tel": "12"})
check("valeur courte non lue : jaune", invoice.unread_flags(p, model, ALL_EMPTY) == ["header.tel"],
      invoice.unread_flags(p, model, ALL_EMPTY))
# 5. empty page shifted a few pixels (scan not exactly on the 1st document): nothing
p = page({}, dx=9, dy=-7)
check("page décalée, cases vides : rien", invoice.unread_flags(p, model, ALL_EMPTY) == [],
      invoice.unread_flags(p, model, ALL_EMPTY))
# 6. scanner dust and a scanner line on empty boxes: nothing
p = page({}, dust=True, rule=True)
check("poussière + trait de scanner, cases vides : rien", invoice.unread_flags(p, model, ALL_EMPTY) == [],
      invoice.unread_flags(p, model, ALL_EMPTY))
# 6b. shifted page, a value written and missed: still flagged
p = page({"motif": "Bourse"}, dx=9, dy=-7)
check("page décalée, valeur non lue : jaune", invoice.unread_flags(p, model, ALL_EMPTY) == ["header.motif"],
      invoice.unread_flags(p, model, ALL_EMPTY))
# 6c. a TYPED form: the value in the same font as the 1st document's, at the same place
im = page({})
ImageDraw.Draw(im).text((320, 396), "98 123 457", font=font, fill="black")
check("valeur tapée (même police), non lue : jaune", invoice.unread_flags(im, model, ALL_EMPTY) == ["header.tel"],
      invoice.unread_flags(im, model, ALL_EMPTY))
# 7. through read: check() shows the reason, a value typed by the user removes it
inv = {"header": {**ALL_EMPTY}, "lines": [], "totals": {}, "_unread": ["header.ville"]}
fl = invoice.check(inv, {**model, "columns": [], "totals": []})
check("check() : raison affichée", fl.get("header.ville") == invoice.UNREAD_WHY, fl)
inv["header"]["ville"] = "Gabès"
check("valeur corrigée par l'utilisateur : plus de jaune", "header.ville" not in invoice.check(inv, {**model, "columns": [], "totals": []}))
# 8. no places learnt (an old model): nothing, no crash
check("modèle sans places : rien", invoice.unread_flags(p, {**model, "boxes": {}}, ALL_EMPTY) == [])

# ---- 2026-11-22 (100-invoice test): the SAME text as on the 1st document (a supplier's address on every invoice)
# printed again but read empty -> yellow; only when the 1st document had a value there (« filled »), never a logo
filled = {**model, "header": [dict(h, filled=True) for h in model["header"]]}
p = page({"ville": "Sfax"})  # « Sfax » exactly like the 1st document
got = invoice.unread_flags(p, filled, ALL_EMPTY)
check("même texte que le 1er document, non lu : jaune", got == ["header.ville"], got)
got = invoice.unread_flags(p, model, ALL_EMPTY)
check("... ancien modèle (sans la marque « rempli ») : rien, comme avant", got == [], got)
nofill = {**model, "header": [dict(h, filled=False) for h in model["header"]]}
check("... le 1er document n'avait rien lu là (un logo) : rien", invoice.unread_flags(p, nofill, ALL_EMPTY) == [])
check("même texte, mais lu : rien", invoice.unread_flags(p, filled, {**ALL_EMPTY, "ville": "Sfax"}) == [])
p = page({})
check("cases vides (1er document rempli) : rien", invoice.unread_flags(p, filled, ALL_EMPTY) == [],
      invoice.unread_flags(p, filled, ALL_EMPTY))
p = page({}, dust=True, rule=True, dx=6, dy=4)
check("poussière + trait + décalage, cases vides (1er rempli) : rien", invoice.unread_flags(p, filled, ALL_EMPTY) == [],
      invoice.unread_flags(p, filled, ALL_EMPTY))
p = page({"nom": "Sami Ben Ali", "ville": "Sfax"}, dust=True)
got = invoice.unread_flags(p, filled, {**ALL_EMPTY, "nom": "Sami Ben Ali"})
check("même ville, scan poussiéreux, non lue : jaune", got == ["header.ville"], got)


def money(value):
    """A box with a printed « DT » at its end: the value is written before it."""
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((80, 120), "BON DE CAISSE", font=font, fill="black")
    d.text((80, 300), "Montant :", font=font, fill="black")
    d.text((640, 300), "DT", font=font, fill="black")
    if value:
        d.text((320, 296), value, font=hand, fill=(20, 40, 160))
    return im


money("1 254,600").save(tmp / "exemple2.png")
m2 = {"_dir": tmp, "example": "exemple2.png", "boxes": {"montant": [300 / W, 292 / H, 720 / W, 344 / H]},
      "header": [{"key": "montant", "name": "Montant", "filled": True}], "totals": [], "columns": []}
got = invoice.unread_flags(money(""), m2, {"montant": ""})
check("case vide avec un « DT » imprimé dedans : rien", got == [], got)
got = invoice.unread_flags(money("80"), m2, {"montant": ""})
check("« 80 » écrit avant le « DT », non lu : jaune", got == ["header.montant"], got)

# ---- 2026-11-22: a missed value is asked again on its small piece of the page (reread_missed)
class Ask:
    def __init__(self, answer):
        self.answer, self.crops = answer, []

    def _ask(self, image, prompt, tokens, side):
        self.crops.append(image.size)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


p = page({"ville": "Gabès", "motif": "Bourse"})
for answer, want_left, want_val, name in [
        ("Gabès", [], "Gabès", "relu : valeur remplie, plus de jaune"),
        ("Ville : Gabès", [], "Gabès", "relu avec le libellé devant : libellé enlevé"),
        ("VIDE", ["header.ville"], "", "relu, rien trouvé : reste jaune"),
        ("", ["header.ville"], "", "relu, réponse vide : reste jaune"),
        (RuntimeError("moteur arrêté"), ["header.ville"], "", "moteur en panne pendant la relecture : reste jaune")]:
    hd = {**ALL_EMPTY}
    where = {}
    keys = invoice.unread_flags(p, model, hd, where)
    a = Ask(answer)
    left = invoice.reread_missed(a, p, model, hd, [k for k in keys if k == "header.ville"], where)
    check(name, left == want_left and hd["ville"] == want_val and a.crops and a.crops[0][1] >= 80,
          (left, hd["ville"], a.crops))
check("relecture : seulement les cases signalées", len(where) == 4 and sorted(keys) == ["header.motif", "header.ville"])
check("lecteur sans relecture possible : rien ne change",
      invoice.reread_missed(object(), p, model, {}, ["header.ville"], where) == ["header.ville"])

shutil.rmtree(tmp, ignore_errors=True)
print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"))
sys.exit(1 if fails else 0)
