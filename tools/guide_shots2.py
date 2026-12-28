"""Vendor tool: screenshots of the automatic window for the PDF user guide (fictional documents only).
Windows are placed far outside every screen (never visible). Needs the AI engine (GPU if any) for ~1 minute.
python tools/guide_shots2.py <test documents dir (demo/make_video.py output)> <out dir>"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(SCAN_SHOT="1", SCAN_DEVICE="A1B2-C3D4-E5F6-0718", SCAN_AUTO_DIR=tempfile.mkdtemp(prefix="guide_models_"),
                  SCAN_STATE_DIR=tempfile.mkdtemp(prefix="guide_state_"))
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import auto_app  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402
import invoice  # noqa: E402
from engine import LlamaReader  # noqa: E402

DOCS, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
reader = LlamaReader(os.environ.get("SCAN_VARIANT", "lfm3vl"), gpu="Vulkan0")  # edition F by default


def learn(pdf, kind, title):
    page = invoice.open_pages(DOCS / pdf)[0]
    p = al.propose(reader, page, True, None, kind=kind)
    m = al.build_model(kind, p.get("cuts"), p["fields"], p["columns"], p["totals"], p["raw"], title, tables=p.get("tables"))
    al.save_model(m, p["page"], auto_app.AUTO_DIR)
    return p


# 1. three saved models, like a customer who already worked with the app
learn("Factures/1_Meme_modele_8_copies/copie_01.pdf", "invoice", "Sigma équipements")
learn("Factures/2_Client_a_droite/copie_01.pdf", "invoice", "Omega gros")
learn("Formulaires/3_Cases_a_cocher/copie_01.pdf", "form", "Fiche du personnel")
# 2. a first document to check (a new layout), as the check screen shows it
doc = DOCS / "Factures/4_Autres_libelles/copie_01.pdf"
t0 = time.perf_counter()
prop = al.propose(reader, invoice.open_pages(doc)[0], True, None, kind="invoice")
prop["seconds"] = time.perf_counter() - t0
pp = fa.TMP / "premiere.png"
prop.pop("page").save(pp)
prop["page_path"] = str(pp)

w = auto_app.Window()
w.resize(1500, 950)
w.move(-30000, -30000)
w.show()
fa.PageCountDialog.exec = lambda self: 1
QDialog.exec = lambda self: 1


def shot(name):
    for _ in range(10):
        app.processEvents()
    w.grab().save(str(OUT / f"{name}.png"))


w.ready = True
w.ai_pill.setText("●  Prêt à lire  ·  carte graphique")
w.go(w.START)
shot("a_accueil")
w.pick_start(None)
w.add_paths([doc])
w.prop = None
for _ in range(10):
    app.processEvents()
shot("b_ajouter")
w.go(0)
w.on_proposed(prop)
shot("c_verifier_haut")
sc = w.right_scroll.verticalScrollBar()
sc.setValue(sc.maximum())
shot("d_verifier_bas")
w.toggle_advanced()
for _ in range(5):
    app.processEvents()
sc.setValue(sc.maximum())
shot("e_options_avancees")
w.toggle_advanced()
w.confirm()
for _ in range(10):
    app.processEvents()
w.tabs.setCurrentIndex(0)
shot("f_resultat")
reader.close()
print("ok ->", OUT)
