"""REAL test with the AI engine (slow: about 20 minutes on the CPU). Run: python tools/real_multipage_test.py
1. The first page of a 3-page invoice (demo/samples/facture_0415_3pages.pdf) is read like in the app (al.propose).
2. Mini test, a column the app did not find: the "Unité" column is taken out, then "drawn by the user" 4 ways
   (the whole column / only some values / too wide / a numeric column without the table grid).
   The app must find the column title and its values by itself.
3. The model (3 pages per invoice, with the drawn column) reads the whole 3-page invoice.
4. The same model reads a PDF holding 2 other invoices of 3 pages (cut 3 by 3).
Every value is compared with demo/samples/multipage_truth.json. Report: demo/out/real_multipage.json
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import auto_layout as al  # noqa: E402
import factures_app as fa  # noqa: E402
import invoice  # noqa: E402
from engine import LlamaReader  # noqa: E402

S = ROOT / "demo" / "samples"
OUT = ROOT / "demo" / "out"
OUT.mkdir(exist_ok=True)
truth = json.loads((S / "multipage_truth.json").read_text(encoding="utf-8"))
T0 = time.perf_counter()
report = {"checks": []}
fails = 0


def log(*a):
    print(f"[{time.perf_counter() - T0:6.0f} s]", *a, flush=True)


def check(name, cond, detail=""):
    global fails
    fails += not cond
    report["checks"].append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
    print("OK  " if cond else "FAIL", name, "" if cond else detail, flush=True)


def n(v):
    x = invoice.num(v)
    return None if x is None else round(x, 3)


def norm(s):
    import unicodedata

    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().strip(" .|")


def compare(inv, t, label):
    """Compare a read invoice with the truth: header, every article, the totals."""
    h = inv["header"]
    check(f"{label} : numéro {t['numero']}", t["numero"].replace(" ", "") in str(h.get("numero", "")).replace(" ", ""), h.get("numero"))
    check(f"{label} : date {t['date']}", h.get("date") == t["date"], h.get("date"))
    lines = inv["lines"]
    check(f"{label} : {t['lines']} articles sur les 3 pages", len(lines) == t["lines"], len(lines))
    keyq = next((k for k in ("quantite", "qte") if lines and k in lines[0]), "quantite")
    good = bad_units = 0
    wrong = []
    for i, row in enumerate(t["rows"]):
        if i >= len(lines):
            break
        ln = lines[i]
        okq = n(ln.get(keyq)) == row["quantite"]
        okt = n(ln.get("total")) == round(row["total"], 3)
        oku = norm(ln.get("unite", "")) == norm(row["unite"])
        good += okq and okt
        bad_units += not oku
        if not (okq and okt and oku):
            wrong.append((i + 1, {k: ln.get(k) for k in (keyq, "total", "unite")}, (row["quantite"], row["total"], row["unite"])))
    check(f"{label} : quantité et total justes sur chaque ligne ({good}/{t['lines']})", good == t["lines"], wrong[:5])
    check(f"{label} : colonne dessinée « Unité » juste sur chaque ligne (pages 1, 2 et 3)", bad_units == 0 and len(lines) >= t["lines"],
          f"{bad_units} fausses; {wrong[:5]}")
    tt = inv["totals"]
    check(f"{label} : total HT {t['total_ht']:.3f} (pris sur la dernière page)", n(tt.get("total_ht")) == round(t["total_ht"], 3), tt.get("total_ht"))
    check(f"{label} : TVA {t['tva']:.3f}", n(tt.get("tva")) == round(t["tva"], 3), tt.get("tva"))
    check(f"{label} : TTC {t['total_ttc']:.3f}", n(tt.get("total_ttc")) == round(t["total_ttc"], 3), tt.get("total_ttc"))
    check(f"{label} : rien en jaune (les calculs de toute la facture collent)", not inv["flags"], dict(list(inv["flags"].items())[:6]))


threads = __import__("engine").default_threads()
log("démarrage du moteur, threads =", threads)
MODEL = "qwen35" if "qwen35" in sys.argv else "lfm3vl"  # F edition model on the GPU (owner 2026-11-20)
GPU = (__import__("hardware").gpus() or [{}])[0].get("id") if "cpu" not in sys.argv else None
reader = LlamaReader(MODEL, threads=threads, gpu=GPU)
log(f"moteur prêt en {reader.load_seconds:.0f} s")

# ---------------------------------------------------------------- 1. first page, like the app
pdf = S / "facture_0415_3pages.pdf"
t15 = truth[pdf.name]
pages = [invoice.open_page(pdf, k) for k in range(3)]
log("1. lecture de la page 1 (comme l'écran « Vérifiez le premier document »)")
prop = al.propose(reader, pages[0], True, None, last=pages[2])  # like the app: totals learnt on the last page
log(f"   type {prop['kind']}, coupes {prop['cuts']}, colonnes {[c['name'] for c in prop['columns']]}, "
    f"{len(prop['fields'])} informations, {prop['seconds']:.0f} s")
report["propose"] = {"kind": prop["kind"], "cuts": prop["cuts"], "columns": [c["name"] for c in prop["columns"]],
                     "fields": [(f["name"], f.get("value")) for f in prop["fields"]], "seconds": prop["seconds"]}
check("page 1 comprise comme une facture avec un tableau", prop["kind"] == "invoice" and prop["cuts"])
page1 = prop["page"]
fields = [dict(f) for f in prop["fields"]]
columns = [dict(c) for c in prop["columns"]]

# ---------------------------------------------------------------- 2. mini test: the user draws a missing column
unit = next((c for c in columns if norm(c["name"]).startswith("unit")), None)
log("2. colonne « Unité » :", "trouvée par l'app, on la retire pour le test" if unit else "PAS trouvée par l'app (cas réel)")
if unit:  # hidden (kept for the cell order of the table) and renamed: the drawn column replaces it
    unit.update(key="_unite_trouvee", hidden=True)
rows1 = invoice.parse_lines(prop["raw"]["lines"], columns)
grid = al.table_grid(page1, prop["cuts"], sum(1 for c in columns if not c.get("box")), len(rows1))
b = t15["boxes"][0]
uc, tb = b["unit_col"], b["table"]
want = [r["unite"] for r in t15["rows"][:12]]
cases = [("tout le cadre de la colonne (titre + valeurs)", [uc[0] + 0.003, uc[1] + 0.002, uc[2] - 0.003, uc[3] - 0.002], grid),
         ("seulement quelques valeurs au milieu, cadre étroit", [uc[0] + 0.02, uc[1] + 0.12, uc[2] - 0.03, uc[1] + 0.25], grid),
         ("cadre trop large (Unité + la moitié de Qté)", [uc[0] - 0.01, uc[1] + 0.05, uc[2] + 0.04, uc[3] - 0.05], grid)]
drawn = None
for name, box, g in cases:
    col = al.read_column(reader, page1, box, g)
    log(f"   « {name} » -> titre « {col['title']} », {len(col['values'])} valeurs : {col['values'][:4]}…")
    ok_t = norm(col["title"]) == "unite"
    ok_v = [norm(v) for v in col["values"]] == [norm(v) for v in want]
    check(f"colonne dessinée, {name} : titre « Unité » trouvé seul", ok_t, col["title"])
    check(f"colonne dessinée, {name} : les 12 valeurs, sans le titre", ok_v, col["values"])
    check(f"colonne dessinée, {name} : cadre recalé sur la colonne", abs(col["box"][0] - uc[0]) < 0.01 and abs(col["box"][1] - uc[2]) < 0.01, col["box"])
    drawn = drawn or (col if ok_t and ok_v else None)
qc = [990 / 1654, tb[1], 1120 / 1654, tb[3]]  # the "Qté" column, drawn without the grid
col = al.read_column(reader, page1, [qc[0] + 0.003, qc[1] + 0.002, qc[2] - 0.003, qc[3] - 0.002], None)
log(f"   sans grille (colonne Qté) -> titre « {col['title']} », valeurs {col['values'][:4]}…")
check("sans grille du tableau, colonne de nombres : titre « Qté » séparé des valeurs",
      norm(col["title"]).startswith("qt") and [n(v) for v in col["values"]] == [r["quantite"] for r in t15["rows"][:12]], col)

if not drawn:
    log("   (pour la suite : la colonne tirée du cadre complet)")
    drawn = al.read_column(reader, page1, cases[0][1], grid)
columns.append({"key": "unite", "name": drawn["title"], "title": drawn["title"], "box": drawn["box"], "values": drawn["values"]})
al.guess_types(columns, prop["raw"]["lines"])

# ---------------------------------------------------------------- 3. the model reads the whole 3-page invoice
model = al.build_model("invoice", prop["cuts"], fields, columns, prop["totals"], prop["raw"], "Alpha 3 pages")
model["pages"] = 3
mdir = al.save_model(model, page1, OUT / "modeles_test")
model["_dir"] = mdir
invoice._ALIGN.pop(str(mdir), None)
log("3. lecture de toute la facture de 3 pages")
inv = al.finish(invoice.read_document(reader, pages, model), model)
inv.pop("page_image").save(OUT / "real_0415_vue.jpg", quality=80)
log(f"   {len(inv['lines'])} articles, en-tête {inv['header']}, totaux {inv['totals']}, {inv['seconds']:.0f} s")
report["facture_0415"] = {k: inv[k] for k in ("header", "totals", "flags", "seconds")} | {"lines": inv["lines"]}
compare(inv, t15, "facture 0415 (3 pages)")

# ---------------------------------------------------------------- 4. a PDF with 2 invoices of 3 pages
pdf2 = S / "factures_0416_0417.pdf"
docs = fa.group_pages([(str(pdf2), k) for k in range(fa.pdf_count(pdf2))], 3, fa.pdf_count)
check("PDF de 6 pages coupé en 2 factures de 3 pages", [len(x) for x in docs] == [3, 3])
for k, (d, t) in enumerate(zip(docs, truth[pdf2.name])):
    log(f"4.{k + 1} lecture de la facture {t['numero']} (pages {fa.page_label(d)})")
    inv = al.finish(invoice.read_document(reader, [invoice.open_page(p, i) for p, i in d], model), model)
    inv.pop("page_image")
    log(f"   {len(inv['lines'])} articles, {inv['seconds']:.0f} s")
    report[t["numero"]] = {k2: inv[k2] for k2 in ("header", "totals", "flags", "seconds")} | {"lines": inv["lines"]}
    compare(inv, t, f"facture {t['numero'][-4:]}")
reader.close()
report["fails"] = fails
report["minutes"] = round((time.perf_counter() - T0) / 60, 1)
(OUT / "real_multipage.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
log(f"fini en {report['minutes']} min — échecs : {fails}")
