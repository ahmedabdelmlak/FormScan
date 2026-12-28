"""Owner 2026-11-22: on the results screen, a click in an other table (« Détail TVA ») framed the cell selected in
« Articles » on the page. Now the frame goes on that table, on the row clicked; the yellow reason is the one of that
cell. No AI. Run: QT_QPA_PLATFORM=offscreen python tools/test_xtable_click.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="xtab_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0066", SCAN_SHOT="1",
                  SCAN_AUTO_DIR=str(tmp / "models"), SCAN_NO_OPTIM="1")
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import auto_app  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail, flush=True)


app = QApplication.instance() or QApplication(sys.argv)
fa.Window = auto_app.Window
W = auto_app.Window()
W.resize(1400, 900)
W.show()
page = tmp / "p.png"
Image.new("RGB", (1000, 1400), "white").save(page)
model = {"kind": "invoice", "title": "kappa", "cuts": [0.2, 0.5, 0.7],
         "header": [{"key": "numero", "name": "Facture N°"}], "boxes": {"numero": [0.6, 0.05, 0.9, 0.08]},
         "columns": [{"key": "designation", "name": "Désignation", "type": "text"},
                     {"key": "quantite", "name": "Quantité", "type": "num"},
                     {"key": "pu", "name": "Prix unitaire", "type": "num"}],
         "totals": [{"key": "total_ht", "name": "Total HT"}],
         "tables": [{"key": "tva", "title": "Détail TVA", "box": [0.05, 0.75, 0.45, 0.87],
                     "columns": [{"key": "taux", "name": "Taux"}, {"key": "base", "name": "Base HT"},
                                 {"key": "montant", "name": "Montant TVA"}]}],
         "rules": {}}
inv = {"file": str(page), "view": str(page), "header": {"numero": "FB-4501"},
       "lines": [{"designation": "A", "quantite": "18", "pu": "89,000"}, {"designation": "B", "quantite": "21", "pu": "4,750"},
                 {"designation": "C", "quantite": "30", "pu": "39,900"}],
       "totals": {"total_ht": "3 049,000"},
       "tables": {"tva": [{"taux": "19 %", "base": "2 439,000", "montant": "463,410"},
                          {"taux": "7 %", "base": "609,750", "montant": "42,683"}]},
       "flags": {"tables.tva.1.montant": "Montant à vérifier (test)"}}
W.read_model, W.model = model, al.view_model(model)
W.results = [inv]
W.fill_review()
W.go(4)
app.processEvents()
W.view_grids[str(page)] = None  # no articles grid needed for this test


def frame():
    hl = getattr(W.view, "hl", None)
    if hl is None or not hl.isVisible():
        return None
    r = hl.rect()
    pm = W.view.item.pixmap()
    return [round(r.left() / pm.width(), 3), round(r.top() / pm.height(), 3), round(r.right() / pm.width(), 3),
            round(r.bottom() / pm.height(), 3)]


# 1. a cell of Articles selected first (as in the owner's picture: row 3, Prix unitaire)
W.tabs.setCurrentIndex(1)
W.t_lines.setCurrentCell(2, 2)
W.show_reason()
art = frame()
# 2. then Détail TVA, row 1 (19 %)
xt = W.xtabs["tva"]
W.tabs.setCurrentWidget(xt)
xt.setCurrentCell(0, 2)
W.show_reason()
f1 = frame()
check("Détail TVA ligne 1 : le cadre est dans le tableau TVA (pas sur les articles)",
      f1 is not None and 0.74 <= f1[1] and f1[3] <= 0.88 and f1 != art, (f1, art))
check("Détail TVA ligne 1 : la 2e bande du tableau (sous les titres)", f1 is not None and abs(f1[1] - 0.79) < 0.02, f1)
xt.setCurrentCell(1, 2)
W.show_reason()
f2 = frame()
check("Détail TVA ligne 2 : le cadre descend d'une ligne", f2 is not None and f1 is not None and f2[1] > f1[1] + 0.02,
      (f1, f2))
check("Détail TVA : la raison jaune est celle de la case cliquée", "test" in W.reason.text(), W.reason.text())
xt.setCurrentCell(0, 0)
W.show_reason()
check("Détail TVA : une case sans jaune ne montre pas la raison d'une autre", "test" not in W.reason.text().split(":")[0],
      W.reason.text())
# 3. back to Articles: still the articles cell
W.tabs.setCurrentIndex(1)
W.show_reason()
check("retour Articles : le cadre revient sur la case des articles", frame() == art, (frame(), art))
print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"), flush=True)
os._exit(1 if fails else 0)
