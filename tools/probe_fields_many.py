"""The informations FormScan learns from the first page of many layouts (al.propose), one engine for all.
python tools/probe_fields_many.py out.json [gpu|cpu]   -> {doc: [[name, value], ...]}"""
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

TV = Path.home() / "OneDrive/Desktop/New folder/paipertopc/Test_video"
DOCS = sorted(TV.glob("Factures/*/copie_01.pdf")) + sorted(TV.glob("Formulaires/*/copie_01.pdf")) + \
    sorted((ROOT / "demo" / "bas_tableaux").glob("*/copie_01.pdf")) + \
    [ROOT / "demo" / "batch100" / "facture_1001.pdf", ROOT / "demo" / "batch100" / "facture_1004.png"]
gpu = (hardware.gpus() or [{}])[0].get("id") if (len(sys.argv) < 3 or sys.argv[2] == "gpu") else None
r = engine.LlamaReader("lfm3vl", gpu=gpu)
out = {}
try:
    for p in DOCS:
        name = f"{p.parent.name}/{p.name}"
        try:
            prop = al.propose(r, invoice.open_page(p, 0), p.suffix.lower() == ".pdf", Path(os.environ["SCAN_AUTO_DIR"]))
            out[name] = [[f["name"], f.get("value")] for f in prop["fields"]]
        except Exception as e:  # noqa: BLE001
            out[name] = [["ERREUR", str(e)]]
        print(name, out[name], flush=True)
finally:
    r.close()
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
