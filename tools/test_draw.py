"""The user draws boxes by hand on the 1st invoice (informations and a column the reading did not take), then reads the
others: is the label kept apart from the value, on the 1st AND on the next invoices? (owner 2026-11-19)
python tools/test_draw.py "<folder>" F gpu  [box sets: SIGMA invoices of Test_video/Factures/1_Meme_modele_8_copies]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = sys.argv.pop(1)
p = ROOT / "tools" / "test_100.py"
src = p.read_text(encoding="utf-8")
for old, new in [('BATCH = ROOT / "demo" / "batch100"', f'BATCH = Path(r"{FOLDER}")'),
                 ('TRUTH = json.loads((BATCH / "truth.json").read_text(encoding="utf-8"))', "TRUTH = {}")]:
    assert src.count(old) == 1, old
    src = src.replace(old, new)
a = src.index('W.confirm_btn.click()')
src = src[:a] + r'''
# ---------------- the user draws boxes (page fractions of the SIGMA invoice: label + value inside each box)
BOXES = [("MF + Tél (une ligne, deux libellés)", [0.06, 0.066, 0.37, 0.088]),
         ("Client : École…", [0.06, 0.155, 0.30, 0.182]),
         ("FACTURE N° … (sans « : »)", [0.06, 0.120, 0.38, 0.152]),
         ("Le 20/11/2026 (sans « : »)", [0.79, 0.124, 0.95, 0.150]),
         ("colonne Remise % (avec son titre)", [0.575, 0.206, 0.66, 0.424])]
before_f, before_c = len(W.fields), len(W.columns)
for what, box in BOXES:
    n_f, n_c = len(W.fields), len(W.columns)
    W.lay_note.setText("")
    W.area_selected(box)
    wait(lambda: W.lay_note.text().startswith(("✔", "⚠", "ℹ")), 120, "zone lue")
    pump(0.3)
    new_f = W.fields[n_f:]
    new_c = W.columns[n_c:]
    print(f"\n[dessin] {what}")
    for f in new_f:
        print(f"    information : nom « {f['name']} »  ·  valeur « {f.get('value')} »")
    for c in new_c:
        print(f"    colonne : titre « {c['name']} »  ·  valeurs {c.get('values')}")
    if not new_f and not new_c:
        print("    rien :", W.lay_note.text()[:160])
DRAWN = [f["key"] for f in W.fields[before_f:]]
DRAWN_C = [c["key"] for c in W.columns[before_c:]]
''' + src[a:]
src = src[:src.index("# ---------------- what is right")] + r'''
print("\n================ LES AUTRES FACTURES : ce qui est lu dans les cadres dessinés")
names = {f["key"]: f["name"] for f in W.read_model["header"]}
cnames = {c["key"]: c["name"] for c in W.read_model["columns"]}
for inv in W.results:
    vals = " · ".join(f"{names.get(k, k)} = {inv['header'].get(k, '')!r}" for k in DRAWN)
    col = " · ".join(f"{cnames.get(k, k)} = {[ln.get(k) for ln in inv['lines']][:4]}" for k in DRAWN_C)
    print(f"{Path(inv['file']).name} : {vals}  |  {col}  |  {len(inv['flags'])} à vérifier {dict(inv['flags'])}")
print("erreurs Python :", len(errors))
try:
    W.worker.reader and W.worker.reader.close()
except Exception:
    pass
os._exit(0)
'''
sys.argv = [str(p)] + sys.argv[1:]
exec(compile(src, str(p), "exec"), {"__file__": str(p), "__name__": "__main__"})
