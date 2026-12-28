"""Screenshots (owner 2026-11-19): the report of the pages put aside, the results screen with its button, and the save
window with the new choice « une feuille pour chaque document ». Off-screen. python tools/shots_skip.py <out dir>
"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="skipshot_"))
os.environ.update(SCAN_AUTO_DIR=str(TMP / "modeles"), SCAN_STATE_DIR=str(TMP / "state"), SCAN_DEVICE="A1B2-C3D4-E5F6-0718",
                  SCAN_VARIANT="lfm3vl", SCAN_SHOT="1")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

app = QApplication(sys.argv)
import auto_app as aa  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402
import hardware  # noqa: E402
import invoice  # noqa: E402

hardware.edition = lambda: "F"
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
app.setFont(QFont("Segoe UI", 12))
W = aa.Window()
W.resize(1600, 900)
W.move(-5000, 60)
W.show()
m = [x for x in invoice.load_models(ROOT / "demo" / "out" / "modeles_variety") if x["_dir"].name == "facture_client_droite"][0]
m["title"] = "Alpha Bureau"
W.read_model, W.model = m, al.view_model(m)
pdf = str(ROOT / "demo" / "pdf_mixed" / "factures_melangees.pdf")
ex = str(m["_dir"] / m["example"])
W.results = []
for k in range(97):
    W.results.append({"header": {f["key"]: (f"F-2026/{1000 + k}" if f["key"] == "numero" else "Alpha Bureau")
                                 for f in W.model["header"]}, "lines": [], "totals": {}, "flags": {}, "view": ex,
                      "seconds": 3.0, "file": pdf, "page": k + 1})
W.skipped = [{"page": 37, "file": pdf, "skipped": "vide"}, {"page": 62, "file": pdf, "skipped": "autre"},
             {"page": 89, "file": pdf, "skipped": "vide"}]
W.fill_review()
W.go(4)


def pump(n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.02)


def grab_dialog(name):
    def go():
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QDialog) and w.isVisible():
                pump(10)
                w.grab().save(str(OUT / name))
                w.reject()
                return
        QTimer.singleShot(100, go)
    QTimer.singleShot(300, go)


pump()
grab_dialog("pages_mises_de_cote_rapport.png")
W.show_skipped()  # also shows the button on the results screen
pump()
W.grab().save(str(OUT / "pages_mises_de_cote_resultats.png"))
grab_dialog("enregistrer_une_feuille_par_facture.png")
W.save()
pump()
print("ok", OUT)
os._exit(0)
