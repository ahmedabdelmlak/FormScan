"""The real window and the real worker thread, with fake reads (no AI): pages not well organised.
- the documents with a page problem are read LAST; the good ones are read without waiting for the user
- then the worker waits for the answer; no answer -> FormScan corrects and continues by itself
- at the end: the results are back in the order of the files, a report lists every problem, yellow notes
- « Arrêter »: what is read is kept, the documents with a problem are not read, the report says so
Run: python tools/test_order_flow.py      (SCAN_ORDER_WAIT is set to a few seconds instead of 15 minutes)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="ordre_ui_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0002", SCAN_SHOT="1",
                  SCAN_AUTO_DIR=str(tmp / "models"), SCAN_ORDER_WAIT="4")
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import license as lic  # noqa: E402

lic.TRIAL_DOCS = 1000  # this test is about the order of the pages, not the free trial (30 pages since 2026-11-22)

import factures_app as fa  # noqa: E402
import invoice  # noqa: E402
import page_order as po  # noqa: E402

D = ROOT / "demo" / "disorder"
truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail, flush=True)


read_order, read_at = [], []


def fake_open(path, page=0):
    return Image.new("RGB", (40, 56), "white")


def fake_read(reader, imgs, model):
    time.sleep(0.4)
    return {"header": {"numero": "?"}, "lines": [], "totals": {}, "flags": {}, "page_image": imgs[0], "seconds": 0.4}


invoice.open_page = fake_open
invoice.read_document = fake_read

app = QApplication(sys.argv)
fa.apply_theme(app)
w = fa.Window()
w.resize(1300, 850)
w.show()
w.ready = True
started = []
w.worker.page_started.connect(lambda i: (read_order.append(w.jobs[i]), read_at.append(time.perf_counter())))
waited = []
w.worker.waiting.connect(lambda: waited.append(time.perf_counter()))
sigs = [[float(v) for v in po.page_sig(p)] for p in sorted((D / "_modele_facture").glob("p*.png"))]
w.model = {"id": "test", "name": "Test", "kind": "invoice", "pages": 3, "page_sigs": sigs,
           "header": [{"key": "numero", "name": "N°", "label": "N°"}], "columns": [], "totals": []}
case = D / "facture_deux_problemes"
letters = {}
for d in truth["facture_deux_problemes"]["docs"]:
    for nm in d["pages"]:
        letters[(str(case / nm), 0)] = d["doc"]


def letter(job):
    return letters[fa.pages_of(job)[0]]


def wait_until(cond, secs):
    t0 = time.perf_counter()
    while not cond() and time.perf_counter() - t0 < secs:
        app.processEvents()
        time.sleep(0.02)
    return cond()


def setup():
    w.go(1)
    w.jobs, w.pool, w.first_doc = [], [], None
    w.doc_pages = 3
    w.pool = [(str(p), 0) for p in sorted(case.iterdir())]
    w.regroup()
    read_order.clear()
    read_at.clear()
    waited.clear()


# ---------------------------------------------------------------- 1. no answer: corrected by itself
setup()
t0 = time.perf_counter()
w.start()
check("question « pages mal rangées » ouverte, la lecture a démarré quand même",
      w.order_box is not None and w.reading and not w.order_box.isModal())
check("3 factures signalées : a (pages inversées), b (page manquante), d (page manquante)",
      sorted(letter(j) for j in w.order_problems) == ["a", "b", "d"], {letter(j): t for j, t in w.order_problems.items()})
w.order_box.grab().save(str(ROOT / "invoices/ui_auto/pages_mal_rangees_lecture.png"))
ok = wait_until(lambda: not w.reading, 30)
check("lecture finie", ok)
check("les bonnes factures (c, e) sont lues d'abord, sans attendre la réponse",
      [letter(j) for j in read_order[:2]] == ["c", "e"] and read_at[1] - t0 < 2.5, [letter(j) for j in read_order])
check("puis le programme attend la réponse (seulement quand il ne reste rien d'autre)", len(waited) == 1
      and waited[0] > read_at[1], (waited, read_at))
check("pas de réponse en 4 s (15 min en vrai) : corrigé tout seul, a, b, d lues ensuite",
      w.order_answer == "timeout" and [letter(j) for j in read_order[2:]] == ["a", "b", "d"]
      and read_at[2] - waited[0] >= 3.0, [round(x - t0, 1) for x in read_at])
check("résultats remis dans l'ordre des fichiers : a b c d e",
      [letter(j) for j in w.jobs] == list("abcde") and len(w.results) == 5, [letter(j) for j in w.jobs])
check("a, b, d marquées en jaune avec la raison",
      [bool(r["flags"].get("header._pages")) for r in w.results] == [True, True, False, True, False],
      [r["flags"] for r in w.results])
box = getattr(w, "order_report_box", None)
check("rapport de fin : 3 factures, « corrigé et lu », pas de réponse = corrigé tout seul",
      box is not None and box.isVisible() and box.text().count("corrigé et lu") == 3 and "15 minutes" in box.text(),
      box.text() if box else None)
if box:
    box.grab().save(str(ROOT / "invoices/ui_auto/pages_rapport_fin.png"))
    print("   ", box.text().replace("\n", "\n    "))
    box.close()
check("revue ouverte avec les 5 factures", w.stack.currentIndex() == 4 and w.inv_list.count() == 5)

# ---------------------------------------------------------------- 2. « Arrêter »
setup()
w.start()
check("en attente de la réponse : le texte le dit", wait_until(lambda: "En attente de votre réponse" in w.read_now.text(), 10),
      w.read_now.text())
w.answer_order("stop")
ok = wait_until(lambda: not w.reading, 15)
check("« Arrêter » : la lecture s'arrête, c et e gardées", ok and [letter(j) for j in read_order] == ["c", "e"]
      and len(w.results) == 2, [letter(j) for j in read_order])
box = getattr(w, "order_report_box", None)
check("rapport : les 3 factures « pas lu », dire de ranger les fichiers puis relancer",
      box is not None and box.text().count("pas lu") == 3 and "relancez" in box.text(), box.text() if box else None)
if box:
    box.close()

# ---------------------------------------------------------------- 3. clean folder: no question, nothing in the way
case = D / "facture_propre"
for d in truth["facture_propre"]["docs"]:
    for nm in d["pages"]:
        letters[(str(case / nm), 0)] = d["doc"]
setup()
t0 = time.perf_counter()
w.start()
check("dossier bien rangé : aucune question", w.order_box is None and not w.order_problems)
wait_until(lambda: not w.reading, 15)
check("4 factures lues dans l'ordre, sans attente", [letter(j) for j in read_order] == list("abcd") and not waited
      and time.perf_counter() - t0 < 4, [letter(j) for j in read_order])
check("pas de rapport", getattr(w, "order_report_box", None) is None or not w.order_report_box.isVisible())

w.reading = False
w.close()
print(f"\néchecs: {fails}")
sys.exit(1 if fails else 0)
