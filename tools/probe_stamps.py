"""Can LFM say whether a page has stamps, how many, and where? (owner 2026-11-21)
Asks the AI on every page of demo/tampons2 (or tampons) and compares with truth.json "stamps" (page fractions).
python tools/probe_stamps.py [tampons2|tampons] [gpu|cpu] [prompt number]
  count   right number of stamps on the page
  found   a true stamp matched by a box of the AI (overlap ≥ 30 % of the smaller box, or centre inside)
  extra   boxes of the AI matching no stamp"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("SCAN_AUTO_DIR", tempfile.mkdtemp(prefix="probe_"))
import engine  # noqa: E402
import hardware  # noqa: E402
import invoice  # noqa: E402

PROMPTS = [
    "Y a-t-il des tampons (cachets) ou des signatures sur ce document ? Pour chacun, donne la boîte qui l'entoure. "
    "Réponds uniquement en JSON : une liste d'objets {\"label\": \"tampon\" ou \"signature\", \"bbox_2d\": [x1, y1, x2, y2]}. "
    "Réponds [] s'il n'y en a aucun.",
    "Detect every stamp (rubber stamp, seal, round or rectangular ink stamp) and every handwritten signature on this "
    "page. Output JSON only: a list of {\"label\": \"stamp\" or \"signature\", \"bbox_2d\": [x1, y1, x2, y2]}. "
    "Output [] if there is none.",
]


def boxes_of(txt):
    out = []
    for m in re.finditer(r'"bbox_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]', txt or ""):
        x1, y1, x2, y2 = (int(v) / 1000 for v in m.groups())
        if x2 > x1 and y2 > y1:
            out.append([x1, y1, x2, y2])
    return out


def match(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return (small > 0 and ix * iy >= 0.3 * small) or (a[0] <= cx <= a[2] and a[1] <= cy <= a[3])


def main():
    args = sys.argv[1:]
    folder = next((a for a in args if a.startswith("tampons")), "tampons2")
    gpu = None if "cpu" in args else (hardware.gpus() or [{}])[0].get("id")
    pi = next((int(a) for a in args if a.isdigit()), 0)
    S = ROOT / "demo" / folder
    truth = json.loads((S / "truth.json").read_text(encoding="utf-8"))
    r = engine.LlamaReader("lfm3vl", gpu=gpu)
    tot = {"pages": 0, "count": 0, "stamps": 0, "found": 0, "extra": 0, "clean_ok": 0, "clean": 0}
    try:
        for key, tr in sorted(truth.items()):
            want = tr.get("stamps")
            if want is None:
                continue
            page = invoice.open_page(S / f"{key}.pdf", 0)
            txt = r._ask(page, PROMPTS[pi], max_new_tokens=300, max_side=1400, keep_lines=True)
            got = boxes_of(txt)
            hit = [any(match(g, w) or match(w, g) for g in got) for w in want]
            extra = [g for g in got if not any(match(g, w) or match(w, g) for w in want)]
            tot["pages"] += 1
            tot["count"] += len(got) == len(want)
            tot["stamps"] += len(want)
            tot["found"] += sum(hit)
            tot["extra"] += len(extra)
            if not want:
                tot["clean"] += 1
                tot["clean_ok"] += not got
            print(f"{key:40} vrais {len(want)} · IA {len(got)} · trouvés {sum(hit)}/{len(want)} · en trop {len(extra)}"
                  f"   {txt.strip()[:160]!r}", flush=True)
    finally:
        r.close()
    print(f"\nRÉSUMÉ ({folder}, prompt {pi}) : bon nombre {tot['count']}/{tot['pages']} pages · tampons trouvés "
          f"{tot['found']}/{tot['stamps']} · boîtes en trop {tot['extra']} · pages sans tampon dites vides "
          f"{tot['clean_ok']}/{tot['clean']}")


if __name__ == "__main__":
    main()
