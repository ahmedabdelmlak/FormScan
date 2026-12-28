"""Final check of the REAL app code (engine.read_form through make_reader) on the v2 forms."""
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image

from engine import cer, make_reader

sys.stdout.reconfigure(encoding="utf-8")
D = Path(sys.argv[1])
tpl = json.loads((D / "template.json").read_text(encoding="utf-8"))
tpl["_dir"], tpl["blank"] = D, "blank.png"
truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
r = make_reader()
groups = {"text": [], "choice": [], "cell_filled": [], "cell_empty": []}
secs = 0.0
try:
    for name, ans in truth.items():
        t = time.perf_counter()
        got = r.read_fields(Image.open(D / name), tpl)
        secs += time.perf_counter() - t
        for k, f in tpl["fields"].items():
            kind = f.get("type", "text")
            if kind == "cell":
                kind = "cell_filled" if ans[k] else "cell_empty"
            e = (0.0 if got[k] == ans[k] else 1.0) if kind in ("choice", "cell_empty") else min(1.0, cer(got[k], ans[k]))
            groups[kind].append(e)
finally:
    r.close()
print(f"{type(r).__name__} (mode {os.environ.get('SCAN_MODE', 'single')}), {len(truth)} forms v2")
for g, e in groups.items():
    print(f"{g:12} {100 * (1 - sum(e) / len(e)):5.1f}% | {sum(x == 0 for x in e):2}/{len(e)} fully right")
print(f"{secs / len(truth):.1f}s per form (8 text fields + 1 checkbox group + 9 table cells)")
