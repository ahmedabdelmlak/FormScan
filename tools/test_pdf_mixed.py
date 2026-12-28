"""One PDF of 100 pages (97 invoices of one supplier + a white page + a scanned empty page + another company's
invoice) read like a user: new model -> the PDF folder -> check the 1st -> read the rest -> results -> Excel with one
sheet per invoice -> then « Lire quand même » on the pages put aside.
Checks (owner 2026-11-19): the 3 odd pages are put aside, reported with their page numbers, NOT in the Excel, not
counted; the 97 invoices are all there; reading them anyway works; adding the PDF does not freeze the window.
Reuses the flow of tools/test_100.py (offscreen, temp licence and models).  python tools/test_pdf_mixed.py F gpu
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "tools" / "test_100.py"
src = p.read_text(encoding="utf-8")


def rep(old, new):
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


rep('BATCH = ROOT / "demo" / "batch100"', 'BATCH = ROOT / "demo" / "pdf_mixed"')
rep('TRUTH = json.loads((BATCH / "truth.json")', 'TRUTH = json.loads((BATCH / "pages.json")')
rep('''        elif t == "Enregistrer":
            for rb in w.findChildren(QRadioButton):
                rb.setChecked("seul fichier" in rb.text())''', '''        elif t == "Pages mises de côté":
            from PySide6.QtWidgets import QListWidget
            REPORT.append([w.findChildren(QListWidget)[0].item(k).text() for k in range(w.findChildren(QListWidget)[0].count())])
            print("   [rapport] " + " | ".join(REPORT[-1]))
            QTimer.singleShot(300, lambda ww=w: press(ww, ANSWER[0]))
        elif t == "Enregistrer":
            for rb in w.findChildren(QRadioButton):
                rb.setChecked("une feuille pour chaque" in rb.text())''')
rep("errors = []\n", "errors = []\nREPORT, ANSWER = [], [\"OK, les laisser\"]\n")
src = src[:src.index("# ---------------- what is right")] + r'''
import openpyxl  # noqa: E402

print("\n================ PDF DE 100 PAGES — après la correction")
odd = {k: v["what"] for k, v in TRUTH.items() if v["what"] != "facture"}
in_results = {str(r.get("page")) for r in W.results}
print("factures dans le résultat :", len(W.results), "(attendu 97)")
print("pages bizarres dans le résultat :", sorted(set(odd) & in_results, key=int) or "aucune")
print("pages mises de côté :", [(x["page"], x["skipped"]) for x in W.skipped])
print("rapport montré à l'utilisateur :", bool(REPORT), "·", REPORT[0] if REPORT else "")
print("bouton sur l'écran des résultats :", W.skip_btn.isVisible(), "·", W.skip_btn.text())
print("à vérifier parmi les 97 :", sum(1 for r in W.results if r["flags"]))
print(f"fenêtre bloquée au pire : {freeze['max']:.2f} s ({freeze['over_1s']} fois plus d'1 s)")
print("licence (rien compté) :", W.lic_pill.text())
xlsx = OUT_XLSX.with_suffix(".xlsx")
if xlsx.exists():
    wb = openpyxl.load_workbook(xlsx)
    names = wb.sheetnames
    print(f"Excel : {len(names)} feuilles · résumé {wb.worksheets[0].max_row - 1} lignes · premières : {names[:4]} … {names[-2:]}")
    bad_in_x = [n for n in names if "9999" in n or "INV" in n]
    print("feuilles des pages bizarres dans l'Excel :", bad_in_x or "aucune")
    ws = wb[names[2]] if len(names) > 2 else None
    if ws:
        print("une feuille de facture :", [[c.value for c in row][:5] for row in ws.iter_rows(min_row=1, max_row=4)])
else:
    print("Excel : ABSENT")

# ---- « Lire quand même » : the user wants the pages put aside read anyway
before = len(W.results)
t = time.time()
W.read_skipped()
wait(lambda: not W.reading and W.stack.currentIndex() == 4, 300, "lecture des pages mises de côté")
pump(1)
print(f"\n« Lire quand même » : {before} -> {len(W.results)} documents en {time.time() - t:.0f} s · "
      f"mises de côté maintenant : {len(W.skipped)} · bouton visible : {W.skip_btn.isVisible()}")
for r in W.results[before:]:
    print(f"   page {r.get('page')} : N° {r['header'].get('numero', '')!r} · {len(r['flags'])} à vérifier")
print("erreurs Python :", len(errors))
try:
    W.worker.reader and W.worker.reader.close()
except Exception:
    pass
os._exit(0)
'''
sys.argv = [str(p)] + sys.argv[1:]
exec(compile(src, str(p), "exec"), {"__file__": str(p), "__name__": "__main__"})
