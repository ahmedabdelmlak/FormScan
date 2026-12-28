"""Qwen3.5-2B Q8 reading the WHOLE page of the hard forms (raw photo, then aligned page),
to compare with reading the cut fields (bench_opt.py A10)."""
import json
import sys
import time
from pathlib import Path

from PIL import Image

from align import Aligner
from engine import LlamaReader, cer

sys.stdout.reconfigure(encoding="utf-8")
D = Path(sys.argv[1])
tpl = json.loads((D / "template.json").read_text(encoding="utf-8"))
truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
al = Aligner(Image.open(D / "blank.png"))
r = LlamaReader("qwen35")
res = {"raw page": [], "aligned page": []}
secs = {"raw page": 0.0, "aligned page": 0.0}
try:
    for name, ans in truth.items():
        photo = Image.open(D / name)
        for mode in res:
            img = photo if mode == "raw page" else al.align(photo)[0]
            t = time.perf_counter()
            got = r.read_page(img, tpl)
            secs[mode] += time.perf_counter() - t
            for k, v in ans.items():
                res[mode].append(min(1.0, cer(got.get(k, ""), v)))
            print(name, mode, got, flush=True)
finally:
    r.close()
n = len(truth)
for mode, errs in res.items():
    print(f"{mode:13} {100 * (1 - sum(errs) / len(errs)):5.1f}% chars | {sum(e == 0 for e in errs):2}/{len(errs)} fields fully right | "
          f"{secs[mode] / n:5.1f}s per form")
