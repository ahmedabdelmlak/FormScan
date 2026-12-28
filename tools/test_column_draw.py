"""A column the app did not find, drawn by the user on the page (no AI engine: a fake reader answers what is in the box).
Run: python tools/test_column_draw.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image  # noqa: E402

import auto_layout as al  # noqa: E402
import invoice  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


S = ROOT / "demo" / "samples"
truth = json.loads((S / "multipage_truth.json").read_text(encoding="utf-8"))["facture_0415_3pages.pdf"]
page = Image.open(S / "_0415_p1.png").convert("RGB")
W, H = page.size
COLS = [110, 300, 820, 990, 1120, 1300, W - 110]
uc, tb = truth["boxes"][0]["unit_col"], truth["boxes"][0]["table"]
cuts = al.detect_cuts(page)
grid = al.table_grid(page, cuts, 5, 12)  # 5 columns known: the "Unité" column is the missing one
check("grille du tableau trouvée (12 lignes)", grid and len(grid["rows"]) == 12, grid)
head_bottom = grid["rows"][0][0]


class Fake:
    """Answers like the engine: the text of the table cells inside the asked box."""
    def __init__(self):
        self.asked = []

    def _ask(self, image, prompt, max_new_tokens, max_side, keep_lines=False):
        return ""


rows = truth["rows"][:12]
cells = {0: [r["ref"] for r in rows], 1: [r["designation"] for r in rows], 2: [r["unite"] for r in rows],
         3: [str(r["quantite"]) for r in rows]}
titles = ["Réf", "Désignation", "Unité", "Qté", "P.U. HT", "Total HT"]
asked = []


def fake_area(reader, pg, box, lines=False):
    asked.append(box)
    cx = (box[0] + box[2]) / 2 * W
    c = max(i for i in range(6) if COLS[i] <= cx)
    out = []
    if box[1] < head_bottom - 0.005:
        out.append(titles[c])
    if box[3] > head_bottom + 0.01:
        out += cells.get(c, ["0"] * 12)
    return out if lines else " ".join(out)


invoice.read_area = fake_area
cases = [("tout le cadre", [uc[0] + 0.003, uc[1] + 0.002, uc[2] - 0.003, uc[3] - 0.002]),
         ("quelques valeurs au milieu", [uc[0] + 0.02, uc[1] + 0.12, uc[2] - 0.03, uc[1] + 0.25]),
         ("trop large, sur Qté aussi", [uc[0] - 0.01, uc[1] + 0.05, uc[2] + 0.04, uc[3] - 0.05]),
         ("juste le titre", [uc[0] + 0.01, uc[1] + 0.005, uc[2] - 0.01, uc[1] + 0.02])]
for name, box in cases:
    col = al.read_column(None, page, box, grid)
    check(f"{name} : cadre recalé sur la colonne Unité", abs(col["box"][0] - uc[0]) < 0.006 and abs(col["box"][1] - uc[2]) < 0.006, col["box"])
    check(f"{name} : titre « Unité » lu dans la ligne des titres", col["title"] == "Unité" and col["title_found"], col["title"])
    check(f"{name} : 12 valeurs, sans le titre", col["values"] == cells[2], col["values"][:3])
col = al.read_column(None, page, [COLS[3] / W + 0.003, tb[1] + 0.002, COLS[4] / W - 0.003, tb[3] - 0.002], None)
check("sans grille, colonne de nombres : titre « Qté » + 12 nombres", col["title"] == "Qté" and col["values"] == cells[3], col)
col = al.read_column(None, page, [COLS[3] / W + 0.003, head_bottom + 0.01, COLS[4] / W - 0.003, tb[3] - 0.002], None)
check("sans grille, seulement les nombres : « Nouvelle colonne », le nom est demandé", col["title"] == "Nouvelle colonne"
      and not col["title_found"] and col["values"] == cells[3], col)

print("— pages suivantes : la ligne des titres répétée ou pas")
c = {"key": "unite", "name": "Unité", "title": "Unité", "type": "text"}
check("page qui répète les titres : « Unité » retiré", invoice.column_values(["Unité", "Pièce", "Boîte"], c) == ["Pièce", "Boîte"])
check("page sans ligne de titres : rien n'est perdu", invoice.column_values(["Pièce", "Boîte"], c) == ["Pièce", "Boîte"])
check("colonne renommée par l'utilisateur : le titre imprimé est quand même retiré",
      invoice.column_values(["UNITÉ", "Pièce"], dict(c, name="Conditionnement")) == ["Pièce"])
q = {"key": "quantite", "name": "Quantité", "type": "int"}
check("colonne de nombres : un titre non numérique est retiré", invoice.column_values(["Qté", "2", "7"], q) == ["2", "7"])
print("\néchecs:", fails)
sys.exit(1 if fails else 0)
