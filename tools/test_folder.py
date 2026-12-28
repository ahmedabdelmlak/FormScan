"""Read any folder like a user (new model from the 1st document -> « C'est bon » -> the rest) and print every yellow
cell with its reason. Reuses tools/test_100.py (offscreen, temp licence and models).
python tools/test_folder.py "<folder>" F gpu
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
src = src[:src.index("# ---------------- what is right")] + r'''
print("\n================ CASES JAUNES, document par document")
from collections import Counter  # noqa: E402
why = Counter()
for inv in W.results:
    fl = inv["flags"]
    print(f"\n{Path(inv['file']).name} : N° {inv['header'].get('numero', '')!r} · {len(inv['lines'])} articles · "
          f"{len(fl)} à vérifier · totaux {inv['totals']}")
    for k, v in fl.items():
        print(f"    {k:28s} {str(v)[:150]}")
        why[str(v).split(':')[0][:60]] += 1
print("\nRaisons les plus fréquentes :")
for k, n in why.most_common(10):
    print(f"   {n:3d} × {k}")
print("modèle :", [(c["key"], c["name"]) for c in W.read_model.get("columns", [])], [(t["key"], t["name"]) for t in W.read_model.get("totals", [])])
print("erreurs Python :", len(errors))
import json as _j  # noqa: E402
(ROOT / "demo" / "out" / "test_folder.json").write_text(_j.dumps(
    [{k: v for k, v in r.items() if k != "page_image"} for r in W.results], ensure_ascii=False, indent=1, default=str), encoding="utf-8")
try:
    W.worker.reader and W.worker.reader.close()
except Exception:
    pass
os._exit(0)
'''
sys.argv = [str(p)] + sys.argv[1:]
exec(compile(src, str(p), "exec"), {"__file__": str(p), "__name__": "__main__"})
