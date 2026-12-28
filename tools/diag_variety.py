"""What the engine returns on the layouts that failed (fields, raw totals). Run: python tools/diag_variety.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image  # noqa: E402

import auto_layout as al  # noqa: E402
from engine import LlamaReader  # noqa: E402

V = ROOT / "demo" / "variety"
r = LlamaReader("qwen35", threads=8)
for name, kind in [("formulaire_attestation_phrases", "form"), ("facture_autres_libelles", "invoice"),
                   ("facture_remise_fodec", "invoice"), ("facture_photo_telephone", "invoice")]:
    p = al.propose(r, Image.open(V / f"{name}_A.png").convert("RGB"), False, None, kind=kind, straight=False)
    print("=====", name, "cuts", p["cuts"], flush=True)
    print("FIELDS", json.dumps([(f["name"], f.get("value")) for f in p["fields"]], ensure_ascii=False), flush=True)
    print("RAW HEADER", p["raw"]["header"][:900], flush=True)
    print("TRANSCRIPT", (p["raw"].get("transcript") or "")[:900], flush=True)
    if kind == "invoice":
        print("RAW TOTALS", repr(p["raw"]["totals"][:500]), flush=True)
        print("TOTALS", p["totals"], flush=True)
r.close()
