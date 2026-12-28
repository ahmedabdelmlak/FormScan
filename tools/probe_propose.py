"""Learn a model from one page (al.propose) and print fields (zone, value), totals, other tables, and where the AI puts
the totals. python tools/probe_propose.py <pdf or image> [gpu|cpu]"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("SCAN_AUTO_DIR", tempfile.mkdtemp(prefix="probe_"))
import auto_layout as al  # noqa: E402
import engine  # noqa: E402
import hardware  # noqa: E402
import invoice  # noqa: E402

path = Path(sys.argv[1])
gpu = (hardware.gpus() or [{}])[0].get("id") if (len(sys.argv) < 3 or sys.argv[2] == "gpu") else None
r = engine.LlamaReader("lfm3vl", gpu=gpu)
try:
    page = invoice.open_page(path, 0)
    prop = al.propose(r, page, path.suffix.lower() == ".pdf", Path(os.environ["SCAN_AUTO_DIR"]), kind=os.environ.get("KIND", "invoice"))
    print("cuts", prop["cuts"])
    for f in prop["fields"]:
        print(f"  field {f['name']!r:22} zone={f.get('zone')!s:7} value={f.get('value')!r}")
    print("  totals", [(x["name"], x.get("value")) for x in prop["totals"]])
    for t in prop["tables"]:
        print("  table", repr(t["title"]), [round(v, 3) for v in t["box"]], [c["name"] for c in t["columns"]])
    if os.environ.get("RAW"):
        print(json.dumps({k: v for k, v in prop["raw"].items() if isinstance(v, str)}, ensure_ascii=False, indent=1)[:6000])
    todo = [{"key": "tot." + x["key"], "name": x["name"]} for x in prop["totals"]]
    print("  locate totals", al.locate(r, prop["page"], "invoice", prop["cuts"], todo))
finally:
    r.close()
