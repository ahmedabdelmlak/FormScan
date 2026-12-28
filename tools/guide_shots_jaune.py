"""Vendor tool: guide pictures of the results screen with yellow cells (saved reading of demo/video_jaune, no engine).
Needs demo/video_jaune/_etat (python tools/video_demo.py prepare). Windows far outside every screen.
python tools/guide_shots_jaune.py <out dir>"""
import json
import os
import pickle
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
TMP = Path(tempfile.mkdtemp(prefix="guide_jaune_"))
os.environ.update(SCAN_AUTO_DIR=str(TMP / "modeles"), SCAN_STATE_DIR=str(TMP / "state"), SCAN_SHOT="1",
                  SCAN_NO_OPTIM="1", SCAN_DEVICE="A1B2-C3D4-E5F6-0718")
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
import auto_app as aa  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402

fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
app.setFont(QFont("Segoe UI", 12))
fa.Window = aa.Window
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
STATE = ROOT / "demo" / "video_jaune" / "_etat"
st = pickle.loads((STATE / "etat.pkl").read_bytes())
mdir = Path(os.environ["SCAN_AUTO_DIR"]) / "atlas"
shutil.copytree(STATE / "modele", mdir)
model = json.loads((mdir / "model.json").read_text(encoding="utf-8"))
model["_dir"] = mdir
fa.PageCountDialog.ask = lambda self: 1
W = aa.Window()
W.resize(1500, 950)
W.move(-30000, -30000)
W.show()
W.pick_start(None)
W.add_paths([Path(f) for f in st["files"]])
for inv in st["results"]:
    if inv.get("view") and not Path(inv["view"]).is_absolute():
        inv["view"] = str(STATE / inv["view"])
W.read_model, W.model = model, al.view_model(model)
W.results = st["results"]
W.fill_review()
W.go(4)


def shot(name):
    for _ in range(15):
        app.processEvents()
    W.grab().save(str(OUT / f"{name}.png"))


lst = W.done_list if hasattr(W, "done_list") and W.done_list.count() else None
flagged = [i for i, r in enumerate(W.results) if r and r.get("flags")]
print("à vérifier :", flagged)
names = [n for n in ("review_list", "doc_list", "inv_list") if hasattr(W, n)]
print("listes :", names)
lw = getattr(W, names[0]) if names else None
if lw is not None and flagged:
    lw.setCurrentRow(flagged[0])
shot("g_jaune")
for tab in range(W.tabs.count()):  # the tab that holds the yellow cell, if any
    W.tabs.setCurrentIndex(tab)
    shot(f"g_jaune_onglet{tab}")
W.tabs.setCurrentIndex(1)  # Articles: the yellow line, clicked to see why
t = W.t_lines
t.setCurrentCell(1, 1)
W.show_reason()
shot("g_jaune_pourquoi")
print("ok ->", OUT)
os._exit(0)
