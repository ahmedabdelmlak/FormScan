"""Invoices of several pages: cutting the files into invoices, the first-invoice check, the reading (fake reader),
the count (one invoice = 1 whatever its pages), the saved model, the export. Run: python tools/test_multipage.py
"""
import json
import re
import os
import time
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="multi_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0002", SCAN_SHOT="1",
                  SCAN_AUTO_DIR=str(tmp / "models"))
from PIL import Image  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import auto_app  # noqa: E402
import export  # noqa: E402
import factures_app as fa  # noqa: E402
import invoice  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


# ---------------------------------------------------------------- sample files
src = Image.open(ROOT / "demo/samples/facture_0413.png").convert("RGB")
d = tmp / "docs"
d.mkdir()


def pdf(name, n):
    pages = [src.copy() for _ in range(n)]
    pages[0].save(d / name, save_all=True, append_images=pages[1:], resolution=100)
    return d / name


def img(name):
    src.save(d / name)
    return d / name


one_pdf = pdf("toutes_9pages.pdf", 9)
seven = pdf("sept_pages.pdf", 7)
per = [pdf(f"facture_{i}.pdf", 3) for i in (1, 2, 3)]
singles = [pdf(f"scan_page_{i}.pdf", 1) for i in range(1, 7)]
imgs = [img(f"facture{i}_p{k}.png") for i in (1, 2, 10) for k in (1, 2, 3)]

print("— découpe en factures")
cnt = lambda p: fa.pdf_count(p) if str(p).lower().endswith(".pdf") else 1  # noqa: E731
P = lambda path: [(str(path), k) for k in range(cnt(path))]  # noqa: E731
sizes = lambda docs: [len(x) for x in docs]  # noqa: E731
g = fa.group_pages(P(one_pdf), 3, cnt)
check("un PDF de 9 pages, 3 par facture : 3 factures (p.1-3, 4-6, 7-9)", sizes(g) == [3, 3, 3] and g[1][0] == (str(one_pdf), 3))
g = fa.group_pages(sum((P(x) for x in per), []), 3, cnt)
check("un PDF par facture (3 PDF de 3 pages) : 3 factures, chacune son PDF", sizes(g) == [3, 3, 3] and all(len({p for p, _ in x}) == 1 for x in g))
g = fa.group_pages(P(seven), 3, cnt)
check("PDF de 7 pages : 3 + 3 + 1 (la dernière incomplète)", sizes(g) == [3, 3, 1])
g = fa.group_pages(sum((P(x) for x in imgs), []), 3, cnt)
check("9 images dans l'ordre : 3 factures de 3 images", sizes(g) == [3, 3, 3] and Path(g[0][2][0]).name == "facture1_p3.png")
g = fa.group_pages(sum((P(x) for x in imgs[:7]), []), 3, cnt)
check("7 images : 3 + 3 + 1", sizes(g) == [3, 3, 1])
g = fa.group_pages(sum((P(x) for x in singles), []), 3, cnt)
check("6 PDF d'une page (scans) : comme des images, 2 factures", sizes(g) == [3, 3] and len({p for p, _ in g[0]}) == 3)
mixed = P(imgs[0]) + P(imgs[1]) + P(per[0]) + sum((P(x) for x in imgs[3:6]), [])
g = fa.group_pages(mixed, 3, cnt)
check("2 images + un PDF de 3 pages + 3 images : [2 incomplète] [PDF] [3 images]", sizes(g) == [2, 3, 3] and g[1][0][0] == str(per[0]))
check("1 page par facture : chaque page seule", sizes(fa.group_pages(P(one_pdf), 1, cnt)) == [1] * 9)
names = sorted([d / "facture10_p1.png", d / "facture2_p1.png", d / "facture1_p1.png"], key=fa.natural_key)
check("ordre naturel : facture1, facture2, facture10", [x.name for x in names] == ["facture1_p1.png", "facture2_p1.png", "facture10_p1.png"])
check("libellé des pages : 1 · 4-6 · 3 fichiers",
      fa.page_label([("a.pdf", 0)]) == 1 and fa.page_label([("a.pdf", 3), ("a.pdf", 4), ("a.pdf", 5)]) == "4-6"
      and fa.page_label([("a.png", 0), ("b.png", 0), ("c.png", 0)]) == "3 fichiers")
job = fa.job_of([("a.pdf", 0), ("a.pdf", 1), ("a.pdf", 2)])
check("une facture de 3 pages = un seul job, pages retrouvées", fa.pages_of(job) == [("a.pdf", 0), ("a.pdf", 1), ("a.pdf", 2)]
      and job[:2] == ("a.pdf", 0) and fa.job_of([("x.png", 0)]) == ("x.png", 0))

print("— fusion des pages")
model = {"id": "test", "title": "Test", "header": [{"key": "numero", "label": "N°", "name": "N°"}, {"key": "client", "label": "Client", "name": "Client"}],
         "columns": [{"key": "designation", "name": "Désignation", "type": "text"}, {"key": "quantite", "name": "Qté", "type": "int"},
                     {"key": "pu", "name": "PU", "type": "num"}, {"key": "total", "name": "Total", "type": "num"}],
         "totals": [{"key": "total_ht", "name": "Total HT"}, {"key": "tva", "name": "TVA"}, {"key": "total_ttc", "name": "TTC"}],
         "rules": {"tva_rate": 0.19}}
L = lambda q, pu: {"designation": "art", "quantite": str(q), "pu": f"{pu:.3f}", "total": f"{q * pu:.3f}"}  # noqa: E731
parts = [{"header": {"numero": "F-77", "client": ""}, "lines": [L(2, 10), L(1, 5)], "totals": {"total_ht": "25,000"}, "raw": {}},
         {"header": {"client": "Pharmacie Amen"}, "lines": [L(3, 10)], "totals": {}, "raw": {}},
         {"header": {}, "lines": [L(1, 45)], "totals": {"total_ht": "100,000", "tva": "19,000", "total_ttc": "119,000"}, "raw": {}}]
inv = invoice.merge_pages(parts, model)
check("en-tête de la page 1, le champ vide pris sur une autre page", inv["header"] == {"numero": "F-77", "client": "Pharmacie Amen"})
check("les articles des 3 pages à la suite (4 lignes)", len(inv["lines"]) == 4)
check("les totaux de la dernière page (pas le sous-total de la page 1)", inv["totals"]["total_ht"] == "100,000")
check("contrôle sur toute la facture : somme des lignes = total HT, rien en jaune", inv["flags"] == {}, inv["flags"])
parts[2]["lines"] = []
check("une page d'articles perdue : la somme ne colle plus, signalé", "totals.total_ht" in invoice.merge_pages(parts, model)["flags"])
big, starts = invoice.stack_pages([src, src.resize((src.width // 2, src.height // 2)), src])
check("vue des pages l'une sous l'autre, même largeur, début de chaque page", big.width == src.width
      and abs(big.height - 3 * src.height) <= 3 and abs(starts[1] - 1 / 3) < 0.01, (big.size, src.size))

# ---------------------------------------------------------------- the window
app = QApplication(sys.argv)
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
print("— icône")
fa.set_taskbar_id()
check("icône FormScan trouvée (barre des tâches)", not fa.app_icon().isNull())
w = auto_app.Window()
w.resize(1300, 850)
w.show()
w.ready = True
w.ask_propose.disconnect()
w.ask_run.disconnect()
check("la fenêtre a l'icône FormScan", not w.windowIcon().isNull())


def later(fn, ms=300):
    QTimer.singleShot(ms, fn)


def run():
    print("— nombre de pages (nouveau modèle)")
    dlg = fa.PageCountDialog(w, 1)
    check("par défaut : une seule page, pas d'explication", dlg.value() == 1 and not dlg.rules.isVisibleTo(dlg))
    dlg.many.setChecked(True)
    dlg.count.setValue(3)
    check("plusieurs pages : 3, explication images / PDF affichée avant OK",
          dlg.value() == 3 and dlg.rules.isVisibleTo(dlg) and "3 par 3" in dlg.rules.text() and "Un PDF par facture" in dlg.rules.text()
          and "toutes les factures" in dlg.rules.text())
    dlg.grab().save(str(ROOT / "invoices/ui_auto/pages_par_facture.png"))
    later(lambda: QApplication.activeModalWidget().reject())
    check("Annuler : rien ne change", fa.PageCountDialog(w, 1).ask() is None)
    later(lambda: QApplication.activeModalWidget().reject())
    w.pick_start(None)
    check("Annuler sur « Nouveau » : on reste sur l'accueil", w.stack.currentIndex() == w.START and w.doc_pages == 1)

    answers = iter([3])
    fa.PageCountDialog.ask = lambda self: next(answers)
    w.pick_start(None)
    check("3 pages par facture : page des fichiers, règles affichées, bouton « Changer »",
          w.stack.currentIndex() == 1 and w.doc_pages == 3 and w.pages_note.isVisibleTo(w) and w.pages_btn.isVisibleTo(w))

    print("— fichiers")
    w.add_paths([one_pdf] + sorted(imgs[:6], key=fa.natural_key))
    check("PDF de 9 pages + 6 images : 5 factures de 3 pages", len(w.jobs) == 5 and w.file_list.count() == 5
          and all(len(fa.pages_of(j)) == 3 for j in w.jobs), [len(fa.pages_of(j)) for j in w.jobs])
    check("texte : « 5 factures de 3 pages »", "5 factures de 3 pages" in w.count_label.text(), w.count_label.text())
    w.add_paths([imgs[6]])
    check("une image en plus : 6e facture incomplète, marquée", len(w.jobs) == 6 and "incomplète" in w.count_label.text()
          and w.file_list.item(5).text().startswith("⚠"))
    w.add_paths([one_pdf])
    check("le même PDF ajouté deux fois : pas en double", len(w.jobs) == 6)
    w.grab().save(str(ROOT / "invoices/ui_auto/factures_3_pages.png"))
    ok = w.fit_pages()
    bad = list(w.order_problems)
    check("facture incomplète : signalée avant la lecture, sans bloquer (lue en dernier, en attente de réponse)",
          ok and len(w.jobs) == 6 and len(bad) == 1 and w.jobs[-1] == bad[0] and w.worker.held == {bad[0]}
          and not w.worker.gate.is_set(), w.order_problems)
    check("le texte dit la page qui manque", "page" in w.order_problems[bad[0]] and "manquante" in w.order_problems[bad[0]],
          w.order_problems)
    os.environ["SCAN_ORDER_WAIT"] = "2"
    w.ask_order()
    check("question non bloquante, compte à rebours", w.order_box is not None and not w.order_box.isModal()
          and "min" in w.order_count.text())
    w.order_box.grab().save(str(ROOT / "invoices/ui_auto/pages_mal_rangees.png"))
    t0 = time.perf_counter()
    while w.order_answer is None and time.perf_counter() - t0 < 6:
        QApplication.processEvents()
        time.sleep(0.05)
    check("pas de réponse : FormScan corrige tout seul et continue", w.order_answer == "timeout" and w.worker.gate.is_set()
          and w.order_box is None)
    inv = {"flags": {}}
    w.page_flag(bad[0], inv)
    check("la facture est marquée en jaune avec la raison", "manquante" in inv["flags"].get("header._pages", ""), inv)
    w.results = [{"x": 1}] * 5 + [None]
    rep = w.order_report()
    check("rapport de fin : la facture incomplète, « pas lu » si arrêté avant", len(rep) == 1 and rep[0].endswith("pas lu"), rep)
    w.fit_pages()
    w.answer_order("stop")
    check("« Arrêter » avant la lecture : la facture incomplète n'est pas lue", len(w.jobs) == 5 and w.worker.gate.is_set())
    w.order_problems, w.job_rank = {}, {}
    w.pool = [x for j in w.jobs for x in fa.pages_of(j)]
    w.fill_file_list()
    check("5 factures complètes", len(w.jobs) == 5 and len(w.pool) == 15)
    w.file_list.clearSelection()
    w.file_list.item(1).setSelected(True)
    w.remove_selected()
    check("retirer la facture 2 : 4 factures, les autres restent groupées", len(w.jobs) == 4 and len(w.pool) == 12
          and fa.pages_of(w.jobs[1])[0] == (str(one_pdf), 6), fa.pages_of(w.jobs[1]))
    w.set_doc_pages(1)
    check("revenir à 1 page : 12 pages = 12 factures", len(w.jobs) == 12 and w.doc_pages == 1 and not w.pages_note.isVisibleTo(w))
    w.set_doc_pages(3)
    check("puis 3 pages : 4 factures de nouveau", len(w.jobs) == 4)

    print("— pages de la première facture")
    pd = fa.PagesDialog(w, fa.pages_of(w.jobs[0]), w.pool, 3, w.file_count)
    check("la fenêtre montre les 3 pages de la facture 1 et les autres pages", pd.top.count() == 3 and pd.bottom.count() == 9
          and "✔" in pd.state.text())
    pd.top.setCurrentRow(2)
    pd.remove()
    check("retirer une page : 2 pages, « vous avez dit 3 »", len(pd.chosen) == 2 and "vous avez dit 3" in pd.state.text())
    pd.bottom.setCurrentRow(0)
    pd.add()
    check("ajouter une page d'en bas : 3 pages ✔", len(pd.chosen) == 3 and "✔" in pd.state.text())
    first = list(pd.chosen)
    pd.top.setCurrentRow(2)
    pd.move(-1)
    check("changer l'ordre : la page passe avant", pd.chosen[1] == first[2] and pd.chosen[2] == first[1])
    extra = img("page_oubliee.png")
    fa.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([str(extra)], ""))
    pd.add_file()
    check("« Ajouter un fichier » : la page oubliée est ajoutée", pd.chosen[-1] == (str(extra), 0) and pd.added == [(str(extra), 0)])
    pd.grab().save(str(ROOT / "invoices/ui_auto/pages_premiere_facture.png"))
    while len(pd.chosen) > 0:
        pd.top.setCurrentRow(0)
        pd.remove()
    check("plus aucune page : « C'est bon » désactivé", not pd.ok.isEnabled())

    # the real check before reading the first invoice: the user adds a 4th page and says yes, 4 pages per invoice
    def answer_dialog(chosen_fn, reply):
        def exec_(self):
            self.chosen = chosen_fn(self.chosen)
            return 1
        fa.PagesDialog.exec = exec_
        real_exec = QMessageBox.exec

        def mb_exec(box):
            for b in box.buttons():
                if b.text().startswith(reply):
                    b.click()
                    return 0
            return real_exec(box)
        QMessageBox.exec = mb_exec
        return real_exec
    real = answer_dialog(lambda c: c + [(str(extra), 0)], "Oui")
    w.pool.append((str(extra), 0))
    ok = w.check_first_pages()
    QMessageBox.exec = real
    check("1re facture avec 4 pages + « Oui, 4 pages par facture » : tout est recoupé par 4",
          ok and w.doc_pages == 4 and len(fa.pages_of(w.jobs[0])) == 4, (w.doc_pages, [len(fa.pages_of(j)) for j in w.jobs]))
    w.set_doc_pages(3)
    real = answer_dialog(lambda c: c[:2], "Non")
    ok = w.check_first_pages()
    QMessageBox.exec = real
    check("1re facture de 2 pages + « Non, garder 3 » : elle garde ses 2 pages, les autres restent par 3",
          ok and w.doc_pages == 3 and len(fa.pages_of(w.jobs[0])) == 2 and all(len(fa.pages_of(j)) == 3 for j in w.jobs[1:-1]),
          [len(fa.pages_of(j)) for j in w.jobs])
    check("la page retirée de la 1re facture n'est plus lue (elle ne décale pas les autres)",
          (str(one_pdf), 2) not in w.pool and all((str(one_pdf), 2) not in fa.pages_of(j) for j in w.jobs))
    real = answer_dialog(lambda c: c, "Annuler")
    fa.PagesDialog.exec = lambda self: 0
    check("Annuler dans la fenêtre des pages : rien ne démarre", not w.check_first_pages())
    QMessageBox.exec = real

    print("— lecture (lecteur simulé) et compteur")
    w.clear_files()
    w.set_doc_pages(3)
    w.add_paths([one_pdf])
    calls = {"first": 0, "more": 0}

    def fake_first(r, image, m):
        calls["first"] += 1
        return {"header": {"numero": f"N{calls['first']}"}, "lines": [L(1, 10)], "totals": {}, "flags": {}, "raw": {},
                "align": {"method": "sift"}, "seconds": 0.0, "page_image": image}

    def fake_more(r, image, m, want):
        calls["more"] += 1
        return {"header": {}, "lines": [L(2, 10)], "totals": {"total_ht": "50,000"}, "raw": {}}
    real_first, real_more = invoice.read_invoice, invoice.read_more_page
    invoice.read_invoice, invoice.read_more_page = fake_first, fake_more
    used0 = w.lic.status()["used"]
    worker = fa.Worker(w.lic)
    got, end = [], []
    worker.progress.connect(lambda i, inv: got.append(inv))
    worker.finished.connect(end.append)
    worker.run(list(w.jobs), model)
    invoice.read_invoice, invoice.read_more_page = real_first, real_more
    check("3 factures de 3 pages : page 1 lue comme une facture, pages 2-3 en suite", calls == {"first": 3, "more": 6}, calls)
    check("résultat : 3 factures, pages 1-3 / 4-6 / 7-9, les articles des 3 pages (3 lignes chacune)",
          len(got) == 3 and [x["page"] for x in got] == ["1-3", "4-6", "7-9"] and all(len(x["lines"]) == 3 for x in got),
          [(x.get("page"), len(x["lines"])) for x in got])
    # owner 2026-11-22: the free trial counts PAGES (a 3-page invoice = 3)
    check("compteur : 9 pages comptées (3 factures de 3 pages)", w.lic.status()["used"] - used0 == 9, w.lic.status()["used"] - used0)
    check("la vue de vérification montre les 3 pages", Image.open(got[0]["view"]).height > 2.5 * Image.open(got[0]["view"]).width / src.width * src.height
          and got[0]["n_pages"] == 3)

    print("— essai gratuit avec des factures de plusieurs pages")
    left = w.lic.status()["pages_left"]
    for _ in range(left - 7):
        w.lic.consume(1)
    w.ask_trial = lambda chk: (seen.append(chk), "keep")[1]
    seen = []
    ok = w.fit_batch()
    check("7 pages gratuites, 3 factures de 3 pages (9 pages) : 2 factures entières gardées (6 pages)",
          ok and seen and seen[0]["n"] == 9 and seen[0]["left"] == 7 and len(w.jobs) == 2 and len(w.pool) == 6, seen)

    print("— modèle enregistré")
    page_png = tmp / "p1.png"
    src.save(page_png)
    w.prop = {"kind": "invoice", "cuts": [0.3, 0.7, 0.9], "raw": {"lines": "", "totals": "", "header": "{}"},
              "page_path": str(page_png), "seconds": 1.0, "known": None, "fields": [], "columns": [], "totals": []}
    w.fields, w.columns, w.totals = [], [{"key": "designation", "name": "Désignation", "type": "text"}], []
    w.title_edit.setText("Fournisseur 3 pages")
    w.confirm()
    saved = json.loads((Path(os.environ["SCAN_AUTO_DIR"]) / "fournisseur_3_pages" / "model.json").read_text(encoding="utf-8"))
    check("le modèle garde « 3 pages par facture »", saved.get("pages") == 3, saved.get("pages"))
    check("la 1re facture est relue en entier (ses 3 pages), pas seulement la page 1", w.offset == 0)
    w.go(w.START)
    app.processEvents()
    texts = [lb.text() for lb in w.stack.widget(w.START).findChildren(fa.QLabel)]
    check("carte du modèle : « 3 pages »", any(re.search(r"\b3 pages\b", t) for t in texts))  # card: « Facture · 3 pages · date »
    m = next(x for x in invoice.load_models(os.environ["SCAN_AUTO_DIR"]) if x["id"] == "fournisseur_3_pages")
    w.set_doc_pages(1)
    w.pick_start(m)
    check("utiliser ce modèle : 3 pages par facture, sans bouton « Changer »", w.doc_pages == 3 and not w.pages_btn.isVisibleTo(w))

    print("— fichier final")
    for k, (fn, ext, _) in export.SAVERS.items():
        out = tmp / f"r{ext}"
        try:
            fn(got, model, str(out))
            check(f"export {k} avec « pages 1-3 »", out.exists() and out.stat().st_size > 0)
        except Exception as e:  # noqa: BLE001
            check(f"export {k} avec « pages 1-3 »", False, repr(e))
    w.reading = False  # confirm() started a (fake) reading: no "quit anyway?" question
    w.close()
    app.quit()


QTimer.singleShot(500, run)
app.exec()
print("\néchecs:", fails, flush=True)
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
