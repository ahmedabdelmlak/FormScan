"""Read some pages of demo/pdf_mixed with a saved model and show what comes out (empty / foreign pages).
python tools/test_odd_pages.py <model dir> 12 21 27 5
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
os.environ.setdefault("SCAN_VARIANT", "lfm3vl")
import invoice  # noqa: E402
from engine import LlamaReader  # noqa: E402

mdir = Path(sys.argv[1])
model = [m for m in invoice.load_models(mdir.parent) if m["_dir"] == mdir][0]
pdf = ROOT / "demo" / "pdf_mixed" / "factures_melangees.pdf"
info = json.loads((pdf.parent / "pages.json").read_text(encoding="utf-8"))
r = LlamaReader(os.environ["SCAN_VARIANT"])
for pg in map(int, sys.argv[2:]):
    t = time.time()
    inv = invoice.read_invoice(r, invoice.open_page(str(pdf), pg - 1), model)
    flags = inv["flags"]
    print(f"\n=== page {pg} [{info[str(pg)]['what']}]  {time.time() - t:.0f} s · à vérifier : {len(flags)}")
    print("  infos   :", {k: v for k, v in inv["header"].items()})
    print("  articles:", len(inv["lines"]), inv["lines"][:2])
    print("  totaux  :", inv["totals"])
    items = list(flags.items()) if isinstance(flags, dict) else list(enumerate(flags))
    for k, v in items[:5]:
        print("   flag", k, ":", str(v)[:140])
r.close()
os._exit(0)
