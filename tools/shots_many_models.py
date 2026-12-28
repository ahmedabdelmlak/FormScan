"""Screenshots of the start page with many saved models (owner 2026-11-19: how the user scrolls through them).
Copies the 13 test models of demo/out/modeles_variety to a temp folder with fictional names; the window stays
off-screen. python tools/shots_many_models.py <out dir>
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="many_"))
os.environ.update(SCAN_AUTO_DIR=str(TMP / "modeles"), SCAN_STATE_DIR=str(TMP / "state"), SCAN_DEVICE="A1B2-C3D4-E5F6-0718",
                  SCAN_VARIANT="lfm3vl", SCAN_ENGINE="none")

NAMES = ["Sté Bouzid Matériaux", "Pharmacie El Amen", "Quincaillerie Ennour", "Café Les Jasmins (photo)",
         "Distribution Sahel", "Imprimerie Carthage", "Attestation de travail", "Demande de congé",
         "Fiche d'inscription", "Fiche client manuscrite", "Bon de livraison scanné", "Fiche patient", "Formulaire de réclamation"]
src = sorted((ROOT / "demo" / "out" / "modeles_variety").iterdir())
now = time.time()
for k, (d, name) in enumerate(zip(src, NAMES)):
    dst = TMP / "modeles" / d.name
    shutil.copytree(d, dst)
    m = json.loads((dst / "model.json").read_text(encoding="utf-8"))
    m["title"] = name
    (dst / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    os.utime(dst / "model.json", (now - k * 86400 * 3,) * 2)  # used on different days

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

app = QApplication(sys.argv)
import auto_app as aa  # noqa: E402
import factures_app as fa  # noqa: E402
import hardware  # noqa: E402

hardware.edition = lambda: "F"
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
app.setFont(QFont("Segoe UI", 12))
fa.Window = aa.Window
W = aa.Window()
W.resize(1600, 900)
W.move(-5000, 60)
W.show()
W.go(W.START)
for _ in range(30):
    app.processEvents()
    time.sleep(0.05)
def pump(n=15):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.03)


def shot(name):
    pump()
    W.grab().save(str(OUT / f"modeles_v2_{name}.png"))


bar = W.start_scroll.verticalScrollBar()
pump(30)
print("models:", len(NAMES), "columns:", W._cols, "scroll max:", bar.maximum())
shot("1_tous")
bar.setValue(bar.maximum())
shot("2_bas")
W.model_search.setText("pharmacie")
shot("3_recherche")
print("search 'pharmacie':", W.models_count.text())
W.model_search.setText("cafe")
print("search 'cafe' (accent):", W.models_count.text())
W.model_search.setText("formulaire")
shot("4_recherche_formulaires")
print("search 'formulaire':", W.models_count.text())
W.model_search.setText("xyz")
shot("5_aucun")
print("search 'xyz':", W.models_count.text())
W.model_search.clear()
W.resize(1180, 820)
pump(30)
print("narrow columns:", W._cols)
shot("6_fenetre_etroite")
W.fill_start()  # refresh after a search: no leftover cards
pump()
print("after refresh cards:", len(W._cards), "grid items:", W.start_grid.count())
print("ok", OUT)
os._exit(0)
