"""Owner 2026-11-21: (1) window size / full screen kept, (2) Lecture rapide = ONE document whatever its pages,
(3) every start-page choice begins clean, (4) a new model never reuses an old saved model.
No AI needed. Run: QT_QPA_PLATFORM=offscreen python tools/test_clean_session.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="clean_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0003", SCAN_SHOT="1",
                  SCAN_AUTO_DIR=str(tmp / "models"))
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import auto_app  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


src = Image.open(ROOT / "demo/samples/facture_0413.png").convert("RGB")
d = tmp / "docs"
d.mkdir()
imgs = []
for i in range(3):
    src.save(d / f"page{i + 1}.png")
    imgs.append(d / f"page{i + 1}.png")
src.save(d / "deux.pdf", save_all=True, append_images=[src.copy()], resolution=100)

app = QApplication.instance() or QApplication(sys.argv)
fa.Window = auto_app.Window
fa.PageCountDialog.ask = lambda self: self.value()  # no dialog on screen: OK at once
w = auto_app.Window()

# ---- (3) a new model, files added, back, new model again: nothing left
w.pick_start(None)
w.add_paths(imgs)
check("new model: files added", len(w.jobs) == 3, w.jobs)
w.prop, w.fields = {"kind": "invoice"}, [{"key": "adresse", "name": "Adresse"}]
w.worker.second_page = [(str(imgs[1]), 0)]
w.go(w.START)
w.pick_start(None)
check("new model again: no file", not w.jobs and w.file_list.count() == 0, w.jobs)
check("new model again: no old reading", w.prop is None and not w.fields and w.worker.second_page is None)
check("new model: no saved model consulted", w.worker.models_root is None)

# ---- (2) quick reading: every page added = one document
w.pick_start(None, rapid=True)
check("quick: page button hidden", not w.pages_btn.isVisibleTo(w))
w.add_paths(imgs[:1])
check("quick: 1 image = 1 document of 1 page", len(w.jobs) == 1 and w.doc_pages == 1, (w.jobs, w.doc_pages))
w.add_paths(imgs[1:] + [d / "deux.pdf"])
check("quick: 3 images + PDF of 2 = 1 document of 5 pages",
      len(w.jobs) == 1 and w.doc_pages == 5 and len(fa.pages_of(w.jobs[0])) == 5, (w.jobs, w.doc_pages))
check("quick: note says one document", "seule" in w.pages_note.text() and "5 pages" in w.pages_note.text(),
      w.pages_note.text())
w.add_paths(imgs[:1])
check("quick: same page twice not added", w.doc_pages == 5)
w.file_list.selectAll()
w.remove_selected()
check("quick: remove = empty", not w.jobs and w.doc_pages == 1)
dlg = fa.PageCountDialog(w, 1, "invoice", ask_kind=True, rapid=True)
check("quick dialog: no page question", dlg.value() == 1 and not dlg.count.isVisibleTo(dlg)
      and dlg.rapid_note.isVisibleTo(dlg) and "seule" in dlg.rapid_note.text())
dlg2 = fa.PageCountDialog(w, 1, "invoice", ask_kind=True)
check("new model dialog: page question kept", dlg2.one.isVisibleTo(dlg2) and not dlg2.rapid_note.isVisibleTo(dlg2))
w.pick_start(None)
check("after quick, new model is not quick", not w.rapid and w.doc_pages == 1 and not w.jobs)

# ---- (4) an old saved model is never used by a new model; « Revoir » uses that one model only
old = {"id": "copie_01", "title": "copie_01", "kind": "invoice", "header": [{"key": "adresse", "name": "Adresse"}],
       "columns": [], "totals": [], "example": "exemple.png"}
od = al.save_model(old, src, auto_app.AUTO_DIR)
check("recognise: an empty list matches nothing", al.recognise(src, []) is None)
check("recognise: the folder still finds the saved model (ready models)",
      (al.recognise(src, auto_app.AUTO_DIR) or [{}])[0].get("id") == "copie_01")
m = json.loads((od / "model.json").read_text(encoding="utf-8"))
m["_dir"] = od
w.pick_start(m, edit=True)
check("revise: only this model", isinstance(w.worker.models_root, list) and w.worker.models_root[0]["id"] == "copie_01")
w.pick_start(None)
check("new after revise: no model", w.worker.models_root is None)
w.title_edit.setText("copie 01")
check("new model never takes a saved folder", w.new_id() == "copie_01_2", w.new_id())

# ---- (1) window size and full screen kept
fa.WINDOW_FILE = tmp / "fenetre.json"
os.environ.pop("SCAN_SHOT")
w.showNormal()
w.resize(1111, 707)
app.processEvents()
w.save_window()
w2 = auto_app.Window()
check("window: size restored", w2.show_saved() and abs(w2.width() - 1111) < 40 and abs(w2.height() - 707) < 40,
      (w2.width(), w2.height()))
w2.toggle_full()
app.processEvents()
check("window: full screen saved", json.loads(fa.WINDOW_FILE.read_text())["mode"].startswith("full"))
w3 = auto_app.Window()
w3.show_saved()
app.processEvents()
check("window: full screen restored", w3.isFullScreen())
w3.toggle_full()
app.processEvents()
check("window: leaves full screen", not w3.isFullScreen())
check("window: no « Plein écran » button (owner)", not any("Plein" in b.text() for b in w3.findChildren(fa.QPushButton)))
os.environ["SCAN_SHOT"] = "1"

print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"))
for x in (w, w2, w3):
    x.reading = False
    x.close()
sys.exit(1 if fails else 0)
