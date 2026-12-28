"""Full-pipeline comparison of reading models (dev only): the REAL first-document reading of FormScan (al.propose:
finds the type, the zones, the table, the other tables, the tick boxes, reads everything), then al.locate (where each
information is on the page) on the documents whose true boxes are known.

python tools/compare_lfm.py lfm3vl            -> demo/out/compare_lfm.json (one variant per run, results merged)
python tools/compare_lfm.py qwen35_4b
python tools/compare_lfm.py --table           -> prints the side-by-side table only

Documents: demo/variety (13 copies A), demo/multi (4 A), demo/boxes (3 A), demo/hard_scan (6 very hard scans).
Score = number of true values found at the right place: header informations, each cell of the articles table (by row),
totals, each cell of the other tables (best matching row), ticked boxes; boxes = located centre inside the true box.
"""
import json
import re
import sys
import threading
import time
import traceback
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import psutil  # noqa: E402
from PIL import Image  # noqa: E402

import auto_layout as al  # noqa: E402
import invoice  # noqa: E402

D = ROOT / "demo"
OUTF = D / "out" / "compare_lfm.json"


AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": ""})


def n(s):
    """Letters and digits only, accents dropped; Arabic letters kept (alef forms, ة/ه, ى/ي folded)."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().translate(AR_FOLD)
    return re.sub(r"[\W_]", "", s)


def num(v):
    if isinstance(v, (int, float)):
        return round(float(v), 3)
    x = invoice.num(str(v)) if v not in (None, "") else None
    return None if x is None else round(x, 3)


MONTHS = {m: i + 1 for i, m in enumerate(["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
                                            "septembre", "octobre", "novembre", "decembre"])}


def dates(s):
    """Every (day, month, year) a written date can mean: 02/07/2015, 2-7-2015, 02 Juillet 2015, 2015-07-02, 03/20/2023."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    out = set()
    for d, m, y in re.findall(r"\b(\d{1,2})\s*(?:[/.\-]|\s)\s*([a-z]+|\d{1,2})\s*(?:[/.\-]|\s)\s*(\d{4})\b", s):
        m = MONTHS.get(m) if not m.isdigit() else int(m)
        if m:
            out |= {(int(d), m, int(y)), (m, int(d), int(y))}
    for y, m, d in re.findall(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", s):
        out.add((int(d), int(m), int(y)))
    return out


def same(found, want):
    if dates(want) and dates(found) and dates(want) & dates(found):
        return True
    if isinstance(want, (int, float)) or re.fullmatch(r"-?[\d\s]+([,.]\d+)?", str(want).strip() or "x"):
        w = num(want)
        return w is not None and num(found) == w
    a, b = n(found), n(want)
    if not a or not b:
        return False
    if a == b or (len(re.sub(r"\D", "", str(want))) >= 4 and re.sub(r"\D", "", str(found)) == re.sub(r"\D", "", str(want))):
        return True
    return (len(b) >= 4 and b in a and len(a) <= len(b) + 14) or (len(a) >= 6 and a in b and len(b) <= len(a) + 6)


# ------------------------------------------------------------------ truths in one shape
def load_docs():
    docs = []
    t = json.loads((D / "variety/truth.json").read_text(encoding="utf-8"))
    for k, v in t.items():
        if k.endswith("_A"):
            docs.append(("variety", k, D / "variety" / f"{k}.png", conv(v)))
    t = json.loads((D / "multi/truth.json").read_text(encoding="utf-8"))
    for k, v in t.items():
        if k.endswith("_A"):
            docs.append(("multi", k, D / "multi" / f"{k}.png", conv(v)))
    t = json.loads((D / "boxes/truth.json").read_text(encoding="utf-8"))
    for k, v in t.items():
        if k.endswith("_A"):
            docs.append(("boxes", k, D / "boxes" / f"{k}.png", conv(v)))
    t = json.loads((D / "hard_scan/truth.json").read_text(encoding="utf-8"))
    for k, v in t.items():
        docs.append(("hard_scan", k, D / "hard_scan" / f"{k}.png", v))
    t = json.loads((D / "real_fr/truth.json").read_text(encoding="utf-8"))
    for k, v in t.items():
        if v["langue"] == "nl":  # the owner: Dutch is not counted (2026-11-19)
            continue
        # the clean copy is the PDF itself, opened like the app does; the scanned copy is a picture
        docs.append(("real_" + v["langue"], k, D / "real_fr" / (f"{k}.png" if k.endswith("_scan") else f"{k}.pdf"), v))
    t = json.loads((D / "real_forms/truth.json").read_text(encoding="utf-8"))  # official Cerfa forms filled by hand
    for k, v in t.items():
        docs.append(("cerfa_" + v["langue"], k, D / "real_forms" / f"{k}.png", v))
    t = json.loads((D / "real_ar/truth.json").read_text(encoding="utf-8"))  # CORU Arabic receipt photos (CC-BY-4.0)
    for k, v in t.items():
        docs.append(("coru_ar", k, D / "real_ar" / f"{k}.jpg", v))
    t = json.loads((D / "special/truth.json").read_text(encoding="utf-8"))  # no header / no totals / Arabic / special form
    for k, v in t.items():
        docs.append(("special_" + v["langue"], k, D / "special" / f"{k}.png", v))
    t = json.loads((D / "real_fnfe/truth.json").read_text(encoding="utf-8"))  # official Factur-X examples (FNFE)
    for k, v in t.items():
        docs.append(("fnfe_" + v["langue"], k, D / "real_fnfe" / (f"{k}.png" if k.endswith("_scan") else f"{k}.pdf"), v))
    return docs


def conv(v):
    """Old truth files (variety, multi, boxes) -> {kind, header, rows, totals, tables, ticks}."""
    out = {"kind": v["kind"], "header": {}, "rows": [], "totals": {}, "tables": v.get("tables", {}), "ticks": {}}
    for k, x in v.get("fields", {}).items():
        (out["ticks"] if isinstance(x, list) else out["header"])[k] = x
    for k in ("numero", "date", "client", "reference", "due"):
        if k in v:
            out["header"][k] = v[k]
    for r in v.get("rows", []):
        out["rows"].append({k: r[k] for k in ("designation", "quantite", "pu", "total") if k in r})
    for k in ("total_ht", "fodec", "tva", "timbre", "total_ttc", "montant_a_payer"):
        if v.get(k):
            out["totals"][k] = v[k]
    return out


# ------------------------------------------------------------------ scoring
def score(truth, prop, located):
    fields = [dict(f) for f in prop["fields"]]
    kind = prop["kind"]
    try:
        model = al.build_model(kind, prop["cuts"], fields, [dict(c) for c in prop["columns"]], prop["totals"], prop["raw"],
                               "cmp", tables=prop["tables"])
        inv = al.finish(al.parse_with(model, prop["raw"], fields), model) if kind == "invoice" else \
            {"header": al.first_values(fields, prop["raw"]), "lines": [], "totals": {},
             "tables": {t["key"]: invoice.parse_lines(prop["raw"].get("tables", {}).get(t["key"], ""), t["columns"])
                        for t in model.get("tables", [])}}
    except Exception as e:  # noqa: BLE001
        inv = {"header": {f["key"]: f.get("value") or "" for f in fields}, "lines": [], "totals": {}, "tables": {}, "err": str(e)}
    vals = [f.get("value") or "" for f in fields] + list(inv["header"].values())
    s = {}
    miss = []
    got = [w for w in truth["header"].values() if any(same(v, w) for v in vals)]
    s["infos"] = (len(got), len(truth["header"]))
    miss += [f"info:{w}" for w in truth["header"].values() if w not in got]
    ok = tot = 0
    for i, r in enumerate(truth.get("rows", [])):
        ln = inv["lines"][i] if i < len(inv["lines"]) else {}
        if truth.get("rows_any_order"):  # real invoices: section titles / subtotal rows sit between the articles
            ln = max(inv["lines"], default={}, key=lambda fr: sum(1 for w in r.values() if any(same(v, w) for v in fr.values())))
        for c, w in r.items():
            if c in ("ref", "tva"):
                continue
            tot += 1
            if any(same(v, w) for v in ln.values()):
                ok += 1
            elif len(miss) < 40:
                miss.append(f"l{i + 1}.{c}={w}")
    s["articles"] = (ok, tot)
    tv = list(inv["totals"].values())
    got = [w for w in truth.get("totals", {}).values() if any(num(v) == num(w) for v in tv)]
    s["totaux"] = (len(got), len(truth.get("totals", {})))
    if truth.get("no_totals"):  # no totals printed: 1 point if none is invented
        made = [v for v in tv if num(v) not in (None,)]
        s["totaux"] = (0 if made else 1, 1)
        if made:
            miss.append(f"totaux inventés:{made[:3]}")
    miss += [f"tot:{w}" for w in truth.get("totals", {}).values() if w not in got]
    ok = tot = 0
    rows_found = [r for rows in inv.get("tables", {}).values() for r in rows]
    for title, rows in truth.get("tables", {}).items():
        for r in rows:
            cells = [x for x in r.values() if str(x).strip()]
            tot += len(cells)
            best = max((sum(1 for w in cells if any(same(v, w) for v in fr.values())) for fr in rows_found), default=0)
            ok += best
            if best < len(cells):
                miss.append(f"tab:{title[:12]}:{cells[0]}")
    s["autres_tableaux"] = (ok, tot)
    ok = tot = 0
    for q, labels in truth.get("ticks", {}).items():
        for lab in labels:
            tot += 1
            if any(n(lab) in n(v) for v in vals):
                ok += 1
            else:
                miss.append(f"case:{q[:15]}={lab}")
    s["cases"] = (ok, tot)
    if truth.get("boxes"):
        ok = 0
        for w, b in truth["boxes"].items():
            keys = [f["key"] for f in fields if same(f.get("value") or "", w)]
            hit = False
            for k in keys:
                lb = located.get(k)
                if lb:
                    cx, cy = (lb[0] + lb[2]) / 2, (lb[1] + lb[3]) / 2
                    hit = hit or (b[0] - 0.03 <= cx <= b[2] + 0.03 and b[1] - 0.015 <= cy <= b[3] + 0.015)
            ok += hit
            if not hit:
                miss.append(f"boîte:{w}")
        s["positions"] = (ok, len(truth["boxes"]))
    return s, miss, kind


class Watch:
    def __init__(self, pid):
        self.p = psutil.Process(pid)
        self.peak, self.run = 0, True
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while self.run:
            try:
                self.peak = max(self.peak, self.p.memory_info().rss)
            except psutil.Error:
                return
            time.sleep(0.5)

    def stop(self):
        self.run = False
        return round(self.peak / 1e9, 2)


def vram_used():
    import subprocess
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        return int(out.split()[0]) / 1024
    except Exception:  # noqa: BLE001
        return None


CATS = ["infos", "articles", "totaux", "autres_tableaux", "cases", "positions"]
LABEL = {"lfm3vl": "LFM3-VL-2B", "qwen35_4b": "Qwen3.5-4B", "qwen35": "Qwen3.5-2B",
         "lfm3vl@gpu": "LFM3-VL-2B GPU", "qwen35_4b@gpu": "Qwen3.5-4B GPU", "qwen35@gpu": "Qwen3.5-2B GPU"}


def table(rep):
    vs = [v for v in LABEL if v in rep]
    print("\n" + "=" * 100)
    print(f"{'document':40}" + "".join(f"{LABEL[v]:>28}" for v in vs))
    docs = list(rep[vs[0]]["docs"]) if vs else []
    for d in docs:
        line = f"{d[:40]:40}"
        for v in vs:
            x = rep[v]["docs"].get(d)
            if not x:
                line += f"{'-':>28}"
                continue
            ok = sum(c[0] for k, c in x["score"].items() if k != "positions")
            tt = sum(c[1] for k, c in x["score"].items() if k != "positions")
            pos = x["score"].get("positions")
            line += f"{ok:>8}/{tt:<4}{x['seconds']:>6}s" + (f"  pos {pos[0]}/{pos[1]}" if pos else " " * 10)
        print(line)
    print("-" * 100)
    for c in CATS:
        line = f"{'TOTAL ' + c:40}"
        for v in vs:
            ok = sum(x["score"].get(c, (0, 0))[0] for x in rep[v]["docs"].values())
            tt = sum(x["score"].get(c, (0, 0))[1] for x in rep[v]["docs"].values())
            line += f"{ok:>12}/{tt:<5}{(100 * ok / tt if tt else 0):>6.0f} %    "
        print(line)
    for k, lab in (("ram_peak_go", "RAM max moteur (Go)"), ("vram_go", "mémoire carte (Go)"), ("total_s", "temps total (s)"), ("load_s", "démarrage (s)")):
        print(f"{lab:40}" + "".join(f"{rep[v].get(k, 0):>28}" for v in vs))


if __name__ == "__main__":
    rep = json.loads(OUTF.read_text(encoding="utf-8")) if OUTF.exists() else {}
    for v in rep.values():  # results of documents no longer in the test (Dutch) are not counted
        if isinstance(v, dict) and "docs" in v:
            v["docs"] = {d: x for d, x in v["docs"].items() if not d.startswith("real_nl/")}
    if sys.argv[1:] == ["--table"]:
        table(rep)
        sys.exit()
    from engine import LlamaReader, default_threads

    variant = sys.argv[1]  # "lfm3vl" = processor, "lfm3vl@gpu" = graphics card (Vulkan0)
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    base, _, dev = variant.partition("@")
    v0 = vram_used()
    r = LlamaReader(base, threads=default_threads(), gpu="Vulkan0" if dev == "gpu" else None)
    v1 = vram_used()
    w = Watch(r.proc.pid)
    res = rep.get(variant, {}) if only else {}
    res.setdefault("docs", {})
    res["load_s"] = round(r.load_seconds, 1)
    if dev and v0 is not None and v1 is not None:
        res["vram_go"] = round(v1 - v0, 2)
    print(f"===== {variant}  démarrage {r.load_seconds:.0f} s", flush=True)
    for group, name, path, truth in load_docs():
        if only and only not in group + "/" + name:
            continue
        is_pdf = path.suffix.lower() == ".pdf"
        img = invoice.open_pages(path)[0].convert("RGB") if is_pdf else Image.open(path).convert("RGB")
        t0 = time.perf_counter()
        try:
            prop = al.propose(r, img, is_pdf, None)
            if prop["kind"] != truth["kind"]:  # the user would pick the right type: read again with it
                prop = al.propose(r, prop["page"], True, None, kind=truth["kind"], straight=True)
            located = {}
            if truth.get("boxes"):
                fl = [f for f in prop["fields"] if f.get("value") and not f.get("choices")]
                located = al.locate(r, prop["page"], prop["kind"], prop["cuts"], fl) if fl else {}
            sc, miss, kind = score(truth, prop, located)
            dump = D / "out" / "compare_lfm_raw" / variant.replace("@", "_")
            dump.mkdir(parents=True, exist_ok=True)
            (dump / f"{name}.json").write_text(json.dumps(
                {"kind": prop["kind"], "cuts": prop["cuts"], "raw": prop["raw"], "located": located,
                 "fields": [{k: f.get(k) for k in ("name", "value")} for f in prop["fields"]],
                 "columns": [{k: c.get(k) for k in ("name", "key", "type")} for c in prop["columns"]]},
                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            sc, miss, kind = {c: (0, 0) for c in CATS[:5]}, ["ERREUR"], "?"
        secs = round(time.perf_counter() - t0)
        res["docs"][f"{group}/{name}"] = {"score": sc, "seconds": secs, "miss": miss[:40], "kind": kind}
        ok = sum(c[0] for k, c in sc.items() if k != "positions")
        tt = sum(c[1] for k, c in sc.items() if k != "positions")
        print(f"  {group + '/' + name:52} {ok:>3}/{tt:<3} {secs:>4} s  {sc}", flush=True)
        if miss:
            print("      manque:", "; ".join(miss[:12]), flush=True)
        rep[variant] = res
        OUTF.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    res["ram_peak_go"] = w.stop()
    res["total_s"] = sum(x["seconds"] for x in res["docs"].values())
    r.close()
    rep[variant] = res
    OUTF.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    table(rep)
