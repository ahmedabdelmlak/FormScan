"""Read the demo samples with the real engine, save results (demo/results.json), page images and the Excel/Word/PDF exports."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import invoice, export
from engine import LlamaReader
D = Path(__file__).parent
m = invoice.load_models(D / "form" / "modeles")[0]
r = LlamaReader("qwen35", threads=8)
res = []
for k, f in enumerate(["facture_0412.pdf", "facture_0413.png", "facture_0414_photo.jpg"]):
    pg = invoice.open_pages(D / "samples" / f)[0]
    inv = invoice.read_invoice(r, pg, m)
    img = inv.pop("page_image"); v = D / "out" / f"page_{k}.jpg"; v.parent.mkdir(exist_ok=True); img.save(v, quality=90)
    inv.update(file=str(D / "samples" / f), page=1, view=str(v))
    print(f, round(inv["seconds"]), inv["header"], inv["totals"], len(inv["lines"]), "FLAGS", inv["flags"], flush=True)
    res.append(inv)
r.close()
(D / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
for key, (fn, ext, _) in export.SAVERS.items():
    fn(res, m, str(D / "out" / f"factures{ext}"))
print("done")
