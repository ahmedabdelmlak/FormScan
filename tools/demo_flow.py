"""Demo of the whole flow, step by step, 10 s per step, with answers prepared in advance (no AI engine, no waiting).
Run: python tools/demo_flow.py [seconds per step]
The readings shown are the REAL results of tools/real_multipage_test.py (demo/out/real_multipage.json).
Nothing is saved: the trial counter and the models go to a temporary folder.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMPD = Path(tempfile.mkdtemp(prefix="formscan_demo_"))
os.environ.update(SCAN_STATE_DIR=str(TMPD / "state"), SCAN_AUTO_DIR=str(TMPD / "modeles"), SCAN_SHOT="1",
                  SCAN_DEVICE="DE40-DE40-DE40-0001")
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

import auto_app  # noqa: E402
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402
import invoice  # noqa: E402

STEP = int(float(sys.argv[1]) * 1000) if len(sys.argv) > 1 else 10_000
S = ROOT / "demo" / "samples"
truth = json.loads((S / "multipage_truth.json").read_text(encoding="utf-8"))
real = json.loads((ROOT / "demo" / "out" / "real_multipage.json").read_text(encoding="utf-8"))
PDF1, PDF2 = S / "facture_0415_3pages.pdf", S / "factures_0416_0417.pdf"


def money(v):
    return f"{v:,.3f}".replace(",", " ").replace(".", ",")


# ---------------------------------------------------------------- prepared answers
def prepared_prop():
    t = truth[PDF1.name]
    page1 = invoice.open_page(PDF1, 0)
    path = fa.TMP / "demo_page1.png"
    page1.save(path)
    rows = "\n".join(f"| {r['ref']} | {r['designation']} | {r['unite']} | {r['quantite']} | {money(r['pu'])} | {money(r['total'])} |"
                     for r in t["rows"][:12])
    raw = {"header": "{}", "header_mode": "discover", "transcript": "",
           "lines": "| Réf | Désignation | Unité | Qté | P.U. HT | Total HT |\n" + rows,
           "totals": f"| TOTAL HT | {money(t['total_ht'])} |\n| TVA 19 % | {money(t['tva'])} |\n| TIMBRE FISCAL | 1,000 |\n"
                     f"| TOTAL TTC | {money(t['total_ttc'])} |"}
    used, fields = set(), []
    for name, value in real["propose"]["fields"]:
        f = al.make_field(name, value, used, "invoice")
        used.add(f["key"])
        fields.append(f)
    return {"kind": "invoice", "cuts": real["propose"]["cuts"], "raw": raw, "fields": fields,
            "columns": al.columns_from_raw(raw["lines"]), "totals": al.totals_from_raw(raw["totals"]), "known": None,
            "title": "", "page_path": str(path), "seconds": real["propose"]["seconds"]}


def prepared_results(jobs):
    out = []
    for i, (job, key) in enumerate(zip(jobs, ["facture_0415", "F-2026/0416", "F-2026/0417"])):
        r = real[key]
        pages = fa.pages_of(job)
        imgs = [invoice.open_page(p, k) for p, k in pages]
        big, starts = invoice.stack_pages(imgs)
        big.thumbnail((1400, 6000))
        view = fa.TMP / f"demo_view_{i}.jpg"
        big.save(view, quality=82)
        lines = []
        for ln in r["lines"]:
            ln = dict(ln)
            if "p_u_ht" in ln:  # the first real run named the price column so
                ln["pu"] = ln.pop("p_u_ht")
            lines.append(ln)
        out.append({"header": r["header"], "lines": lines, "totals": r["totals"], "flags": {}, "raw": {},
                    "align": {"method": "sift"}, "seconds": r["seconds"], "view": str(view), "file": pages[0][0],
                    "page": fa.page_label(pages), "n_pages": len(pages), "files": [p for p, _ in pages], "page_starts": starts})
    return out


# ---------------------------------------------------------------- the window, the banner, the steps
app = QApplication(sys.argv)
fa.set_taskbar_id()
app.setWindowIcon(fa.app_icon())
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
app.setFont(QFont("Segoe UI", 12))
w = auto_app.Window()
w.ready = True
w.ai_pill.setText("●  Démo : réponses préparées")
for sig in (w.ask_propose, w.ask_run, w.ask_area):
    sig.disconnect()
w.showMaximized()

banner = QLabel(w)
banner.setStyleSheet("background:#0b3d5c;color:white;font-size:18px;font-weight:700;padding:10px 22px;border-radius:14px")
banner.setAttribute(Qt.WA_TransparentForMouseEvents)
state = {"left": 0, "text": ""}


def show_banner():
    banner.setText(f"DÉMO  ·  {state['text']}" + (f"   ({state['left']} s)" if state["left"] > 0 else ""))
    banner.adjustSize()
    banner.move(max(10, (w.width() - banner.width()) // 2), 92)
    banner.raise_()
    for dlg in QApplication.topLevelWidgets():  # also on the dialogs
        if dlg is not w and dlg.isVisible() and getattr(dlg, "_demo_banner", None):
            dlg._demo_banner.setText(banner.text())
            dlg._demo_banner.adjustSize()


def tick():
    if state["left"] > 0:
        state["left"] -= 1
    show_banner()


clock = QTimer()
clock.timeout.connect(tick)
clock.start(1000)


def announce(text):
    state["text"], state["left"] = text, STEP // 1000
    show_banner()


def dialog_banner(dlg):
    lb = QLabel(dlg)
    lb.setStyleSheet("background:#0b3d5c;color:white;font-size:15px;font-weight:700;padding:6px 14px;border-radius:10px")
    lb.setAttribute(Qt.WA_TransparentForMouseEvents)
    lb.move(12, 6)
    lb.show()
    dlg._demo_banner = lb
    show_banner()


def timed_exec(dlg, accept=True):
    dialog_banner(dlg)
    QTimer.singleShot(STEP, dlg.accept if accept else dlg.reject)
    return type(dlg).__mro__[1].exec(dlg)


# the dialogs stay 10 s, already filled like a user would
def page_count_ask(self):
    self.inv.setChecked(True)
    self.many.setChecked(True)
    self.count.setValue(3)
    return self.value() if timed_exec(self) else None


fa.PageCountDialog.ask = page_count_ask
fa.PagesDialog.exec = lambda self: timed_exec(self)

steps = []


def step(text):
    def deco(fn):
        steps.append((text, fn))
        return fn
    return deco


@step("1/9  L'accueil : les modèles prêts, ou un nouveau modèle")
def s1():
    w.go(w.START)


@step("2/9  Nouveau modèle : des factures, 3 pages par facture (les règles s'affichent avant OK)")
def s2():
    w.pick_start(None)  # the dialog stays STEP, then the files page
    return 0


@step("3/9  Les fichiers : un PDF d'une facture de 3 pages + un PDF de 2 factures (6 pages) = 3 factures")
def s3():
    w.add_paths([PDF1, PDF2])


@step("4/9  Les pages de la première facture : on vérifie, on peut retirer / ajouter / déplacer")
def s4():
    w.files_go()  # PagesDialog stays STEP, then the check screen starts reading
    w.on_proposed(prepared_prop())
    return 0


@step("5/9  Vérifiez la première facture : informations, colonnes, totaux de la dernière page")
def s5():
    w.go(0)


@step("6/9  Colonne oubliée : l'utilisateur encadre « Unité » sur la page, le titre et les valeurs sont trouvés seuls")
def s6():
    t = truth[PDF1.name]
    for c in w.columns:
        if c["key"] == "unite":
            c.update(key="_unite_trouvee", hidden=True)
    w.fill_cols()
    w.refresh_preview()
    uc = t["boxes"][0]["unit_col"]
    w.cut_view.highlight([uc[0] + 0.02, uc[1] + 0.12, uc[2] - 0.03, uc[1] + 0.25])  # what the user drew
    QTimer.singleShot(STEP // 2, lambda: w.on_area_read({
        "mode": "column", "box": uc, "page_path": w.prop["page_path"],
        "column": {"title": "Unité", "values": [r["unite"] for r in t["rows"][:12]], "box": [uc[0], uc[2]], "title_found": True}}))


@step("7/9  Lecture des 3 factures (chaque facture = 3 pages, comptée 1 fois)")
def s7():
    w.confirm()
    res = prepared_results(w.jobs)
    for i, inv in enumerate(res):
        QTimer.singleShot(int(STEP * (i + 0.2) / 3.2), lambda i=i: w.on_page_started(i))
        last = i == len(res) - 1
        QTimer.singleShot(int(STEP * (i + 0.95) / 3.2),
                          lambda i=i, inv=inv, last=last: (w.on_progress(i, dict(inv)), last and w.on_finished("")))


@step("8/9  Vérification : 3 factures, 30 + 28 + 26 articles, totaux de la dernière page")
def s8():
    w.inv_list.setCurrentRow(0)
    QTimer.singleShot(STEP // 3, lambda: w.inv_list.setCurrentRow(1))
    QTimer.singleShot(2 * STEP // 3, lambda: (w.inv_list.setCurrentRow(2), w.tabs.setCurrentIndex(1)))


@step("9/9  Enregistrer : Excel, Word ou PDF")
def s9():
    def close_it():
        d = QApplication.activeModalWidget()
        if d:
            d.reject()
    real_exec = fa.QDialog.exec

    def ex(d):
        dialog_banner(d)
        QTimer.singleShot(STEP, close_it)
        return real_exec(d)
    fa.QDialog.exec = ex
    w.save()
    fa.QDialog.exec = real_exec
    return 0


def run(k=0):
    if k >= len(steps):
        announce("Fin de la démo — vous pouvez fermer la fenêtre")
        state["left"] = 0
        show_banner()
        return
    text, fn = steps[k]
    announce(text)
    wait = fn()
    QTimer.singleShot(STEP if wait is None else 50, lambda: run(k + 1))


QTimer.singleShot(800, run)
w.reading = False
sys.exit(app.exec())
