"""Screens of the invoices window for the explainer video, with the fictional demo invoices and their real reading results.
python demo/video_shots.py -> demo/shots/*.png + rects.json (where the cursor must click)
"""
import json
import os
import sys
import time
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent))
os.environ["SCAN_SHOT"] = "1"
os.environ["SCAN_DEVICE"] = "DEMO-0000"
os.environ["SCAN_FORM_DIR"] = str(D / "form")
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

import factures_app as fa  # noqa: E402

OUT = D / "shots"
OUT.mkdir(exist_ok=True)
app = QApplication(sys.argv)
fa.apply_theme(app)
w = fa.Window()
fake = {"device": "A1B2-C3D4-E5F6-0718", "customer": "", "expires": None, "pages_left": 20, "mode": "trial",
        "can_read": True, "reason": "", "clock_back": False, "message": "Essai gratuit : 20 pages restantes sur 20"}
w.lic.status = lambda: dict(fake)
w.refresh_license()
w.ai_pill.setText("●  Prêt à lire")
w.resize(1600, 900)
w.show()
R = {}


def rect(shot, name, wd):
    p = wd.mapTo(w, QPoint(0, 0))
    R.setdefault(shot, {})[name] = [p.x(), p.y(), wd.width(), wd.height()]


def item_rect(shot, name, view, r):
    p = view.viewport().mapTo(w, r.topLeft())
    R.setdefault(shot, {})[name] = [p.x(), p.y(), r.width(), r.height()]


def shot(name):
    QApplication.processEvents()
    w.grab().save(str(OUT / f"{name}.png"))


def btn(text):
    return next(b for b in w.findChildren(QPushButton) if text in b.text())


def run():
    res = json.loads((D / "results.json").read_text(encoding="utf-8"))
    m = w.models[0]
    w.go(0)
    QApplication.processEvents()
    rect("model", "choose", btn("Choisir ce modèle"))
    shot("model")
    w.pick_model(m)
    QApplication.processEvents()
    rect("files0", "folder", btn("Choisir un dossier"))
    shot("files0")
    w.add_paths([Path(r["file"]) for r in res])
    QApplication.processEvents()
    rect("files1", "next", w.files_next)
    rect("files1", "list", w.file_list)
    shot("files1")
    w.go(2)
    w.pick_fmt("excel")
    QApplication.processEvents()
    rect("format", "excel", w.fmt_cards["excel"])
    rect("format", "run", w.run_btn)
    shot("format")
    w.results = [None] * 3
    w.bar.setRange(0, 3)
    w.bar.setFormat("%v / %m")
    w.go(3)
    w.started = time.perf_counter() - 45
    w.on_progress(0, dict(res[0]))
    w.on_page_started(1)
    w.read_eta.setText("Environ 1 min restante  ·  45 s par facture")
    QApplication.processEvents()
    rect("reading", "bar", w.bar)
    shot("reading")
    w.results = res
    w.fill_review()
    w.go(4)
    w.inv_list.setCurrentRow(0)
    w.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    shot("review_ok")
    w.inv_list.setCurrentRow(1)
    w.tabs.setCurrentIndex(1)
    w.t_lines.setCurrentCell(1, 4)
    w.show_reason()
    w.t_lines.clearSelection()
    QApplication.processEvents()
    item_rect("review_bad", "item", w.inv_list, w.inv_list.visualItemRect(w.inv_list.item(1)))
    item_rect("review_bad", "cell", w.t_lines, w.t_lines.visualItemRect(w.t_lines.item(1, 4)))
    rect("review_bad", "reason", w.reason)
    rect("review_bad", "save", w.save_btn)
    shot("review_bad")
    (OUT / "rects.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
    print("ok", list(R))
    app.quit()


QTimer.singleShot(900, run)
app.exec()
