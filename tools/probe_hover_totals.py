"""The real window on a folder: which orange frames exist on the 1st invoice (informations, totals, other tables), a
picture of the page with every frame drawn, then the other copies read: totals, other tables, yellow flags.
python tools/probe_hover_totals.py "<folder>" F gpu  [out picture: %TEMP%/hover_<folder>.png]"""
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
wait(lambda: bool(W.boxes), 300, "repérage")
pump(1)
print("\n================ CADRES ORANGE (1re facture)")
print("  informations :", [f["name"] for f in W.fields])
miss = [f["name"] for f in W.fields if not W.boxes.get(f["key"])]
print("  informations sans cadre :", miss)
TOT = []
for r in range(W.tot_table.rowCount()):
    b = W.boxes.get(W.tot_key(r))
    TOT.append(b)
    print(f"  total {W.tot_table.item(r, 0).text()!r:14} = {W.tot_table.item(r, 1).text()!r:14} cadre: {b}")
for k, t in enumerate(W.xtables):
    print(f"  tableau {t.get('title')!r:28} cadre: {[round(v, 3) for v in t.get('box')]}  lignes {len((t.get('_grid') or {}).get('rows', []))}"
          f"  colonnes {[c['name'] for c in t['columns']]}")
from PIL import Image as _I, ImageDraw as _D
_pg = _I.open(W.prop["page_path"]).convert("RGB")
_w, _h = _pg.size
_d = _D.Draw(_pg)
for f in W.fields:
    b = W.boxes.get(f["key"])
    if b:
        _d.rectangle([b[0] * _w - 6, b[1] * _h - 5, b[2] * _w + 6, b[3] * _h + 5], outline=(0, 120, 255), width=4)
for b in TOT:
    if b:
        _d.rectangle([b[0] * _w - 6, b[1] * _h - 5, b[2] * _w + 6, b[3] * _h + 5], outline=(255, 140, 0), width=6)
for t in W.xtables:
    b = t["box"]
    _d.rectangle([b[0] * _w - 10, b[1] * _h - 10, b[2] * _w + 10, b[3] * _h + 10], outline=(0, 170, 0), width=4)
_pg.thumbnail((900, 1300))
_pg.save(str(Path(__import__("os").environ["TEMP"]) / f"hover_{BATCH.name}.png"))
''' + src[a:]
src = src[:src.index("# ---------------- what is right")] + r'''
print("\n================ LES AUTRES COPIES")
for inv in W.results:
    tots = {k: v for k, v in inv["totals"].items() if not k.startswith("_")}
    tabs = {k: len(v) for k, v in (inv.get("tables") or {}).items()}
    print(f"{Path(inv['file']).name}: {dict((k, v) for k, v in inv['header'].items())} · totaux {tots} · tableaux {tabs} · "
          f"{len(inv['lines'])} articles · à vérifier {dict(inv['flags'])}")
print("informations du modèle :", [f["name"] for f in W.read_model["header"]])
print("erreurs Python :", len(errors))
try:
    W.worker.reader and W.worker.reader.close()
except Exception:
    pass
import os as _os
_os._exit(0)
'''
sys.argv = [str(p)] + sys.argv[1:]
exec(compile(src, str(p), "exec"), {"__file__": str(p), "__name__": "__main__"})
