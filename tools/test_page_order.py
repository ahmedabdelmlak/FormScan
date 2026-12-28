"""Pages not well organised (demo/disorder, made by demo/make_disorder.py): does page_order find every problem,
build the right documents, and say nothing when the folder is clean? No AI. Also the time it costs per page.
Run: python tools/test_page_order.py"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import page_order as po  # noqa: E402
from factures_app import pdf_count  # noqa: E402

D = ROOT / "demo" / "disorder"
truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
fails = []


def check(name, ok, info=""):
    print(("  OK  " if ok else "  FAUX") + f"  {name}" + (f"   ->  {info}" if not ok and info else ""))
    if not ok:
        fails.append(name)


def templates(kind, only_first=False):
    folder = D / ("_modele_facture" if kind == "facture" else "_modele_formulaire")
    ps = sorted(folder.glob("p*.png"))
    return [po.page_sig(p) for p in (ps[:1] if only_first else ps)]


t_sig, n_sig = 0.0, 0
for only_first in (False, True):
    print(f"\n===== modèle {'avec la page 1 seulement (ancien modèle)' if only_first else 'avec toutes ses pages'}")
    for case, t in truth.items():
        folder = D / case
        if "pdf" in t:
            pdf = str(folder / t["pdf"])
            pages = [(pdf, k) for k in range(pdf_count(pdf))]
            want = [[(pdf, k) for k in d["pages"]] for d in t["docs"]]
        else:
            pages = [(str(p), 0) for p in sorted(folder.iterdir())]
            want = [[(str(folder / nm), 0) for nm in d["pages"]] for d in t["docs"]]
        t0 = time.perf_counter()
        sigs = {x: po.page_sig(*x) for x in pages}
        t_sig += time.perf_counter() - t0
        n_sig += len(pages)
        docs, probs = po.plan(pages, t["n"], pdf_count, sigs, templates(t["kind"], only_first))
        letters = [d["doc"] for d in t["docs"]]
        got_missing = {letters[i]: p.get("missing") for i, p in probs.items() if i < len(letters)}
        got_count = {letters[i]: p.get("n_missing") for i, p in probs.items() if i < len(letters)}
        want_bad = set(t["missing"]) | set(t["moved"])
        ok_docs = docs == want
        ok_bad = set(got_missing) == want_bad
        # page 1 missing must be named; another page may be said as "1 page manquante" (pages 2, 3 look alike)
        ok_miss = all(got_missing.get(k) == v or (1 not in v and got_missing.get(k) == [] and got_count.get(k) == len(v))
                      for k, v in t["missing"].items())
        check(f"{case}: documents", ok_docs, f"{[[Path(x[0]).name + ('#' + str(x[1]) if x[0].endswith('.pdf') else '') for x in d] for d in docs]}")
        check(f"{case}: problèmes trouvés = {sorted(want_bad) or 'aucun'}", ok_bad, f"trouvé {got_missing}")
        check(f"{case}: pages manquantes {t['missing'] or ''}", ok_miss, f"{got_missing}")
        for i, p in probs.items():
            print("        ·", po.describe(docs[i], p, t["n"]))

print(f"\nTemps : {1000 * t_sig / n_sig:.0f} ms par page (signature), pas d'IA.")
print(f"\n{'TOUT EST BON' if not fails else str(len(fails)) + ' échec(s)'}")
sys.exit(1 if fails else 0)
