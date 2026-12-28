"""REAL test with the AI engine on 12 very different layouts (demo/variety, made by demo/make_variety.py).
For each layout, like the app: copy A = the first document (type chosen by the user, model learnt on it),
copy B = a later document read with that model. Every value is compared with demo/variety/truth.json.
Run: python tools/real_variety_test.py [layout names...]   (about 45 minutes for all)
Report: demo/out/real_variety.json + a table at the end.
"""
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image  # noqa: E402

import auto_layout as al  # noqa: E402
import invoice  # noqa: E402
from engine import LlamaReader  # noqa: E402

V = ROOT / "demo" / "variety"
OUT = ROOT / "demo" / "out"
truth = json.loads((V / "truth.json").read_text(encoding="utf-8"))
T0 = time.perf_counter()


def log(*a):
    print(f"[{time.perf_counter() - T0:6.0f} s]", *a, flush=True)


def n(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def digits(s):
    return re.sub(r"\D", "", str(s))


def same(found, want):
    a, b = n(found), n(want)
    if not a or not b:
        return False
    if a == b:
        return True
    if len(digits(want)) >= 4 and digits(found) == digits(want):
        return True
    return (len(b) >= 4 and b in a and len(a) <= len(b) + 12) or (len(a) >= 8 and a in b and len(b) <= len(a) + 6)


def num(v):
    x = invoice.num(v)
    return None if x is None else round(x, 3)


# ---------------------------------------------------------------- scoring
def score_form(values: dict, names: dict, t):
    """values / names: {key: value} / {key: name} read by the app. Each truth field must be found (and well named)."""
    got, named, missing = 0, 0, []
    for lab, want in t["fields"].items():
        hit = [k for k, v in values.items() if same(v, want)]
        if hit:
            got += 1
            ok_names = [lab] + t.get("printed", {}).get(lab, [])  # the truth's name, or the words printed before it
            named += any(n(x)[:5] in n(names.get(k, "")) or (n(names.get(k, ""))[:5] or "#") in n(x)
                         for k in hit for x in ok_names)
        else:
            missing.append(f"{lab}={want}")
    return {"found": got, "total": len(t["fields"]), "well_named": named, "missing": missing}


def score_invoice(inv, t):
    h = inv["header"]
    vals = list(h.values())
    out = {"numero": any(digits(t["numero"]) and digits(t["numero"]) in digits(v) for v in vals),
           "date": any(digits(v) == digits(t["date"]) for v in vals),
           "client": any(same(v, t["client"]) for v in vals)}
    lines = inv["lines"]
    out["lines"] = f"{len(lines)}/{len(t['rows'])}"
    good, bad = 0, []
    for i, r in enumerate(t["rows"]):
        if i >= len(lines):
            break
        ln = lines[i]
        totv = num(ln.get("total"))
        q_ok = num(ln.get("quantite")) == r["quantite"] or any(f"{r['quantite']} x" in str(v) for v in ln.values())
        if totv is None:  # the total column may have another key: any cell equal to the line total
            totv = next((num(v) for v in ln.values() if num(v) == round(r["total"], 3)), None)
        if q_ok and totv == round(r["total"], 3):
            good += 1
        else:
            bad.append((i + 1, {k: v for k, v in ln.items() if not k.startswith("_")}, (r["quantite"], r["total"])))
    out["rows_ok"] = f"{good}/{len(t['rows'])}"
    tt = inv["totals"]
    for k in ("total_ht", "tva", "total_ttc") + (("fodec",) if t.get("fodec") else ()):
        out[k] = num(tt.get(k)) == round(t[k], 3)
    out["yellow"] = len(inv.get("flags", {}))
    out["flags"] = dict(list(inv.get("flags", {}).items())[:4])
    out["bad_rows"] = bad[:3]
    out["perfect"] = (out["numero"] and out["date"] and good == len(t["rows"]) == len(lines)
                      and out["total_ht"] and out["tva"] and out["total_ttc"])
    return out


# ---------------------------------------------------------------- run
threads = __import__("engine").default_threads()
names = sorted({k[:-2] for k in truth})
ARGS = [a for a in sys.argv[1:] if a not in ("gpu", "cpu", "lfm3vl", "qwen35", "show")]
if ARGS:
    names = [x for x in names if any(a in x for a in ARGS)]
log("moteur…")
MODEL = "qwen35" if "qwen35" in sys.argv else "lfm3vl"  # the F edition's model by default (owner 2026-11-20: on the GPU)
GPU = (__import__("hardware").gpus() or [{}])[0].get("id") if "cpu" not in sys.argv else None
reader = LlamaReader(MODEL, threads=threads, gpu=GPU)
log(f"   {MODEL} · {'GPU ' + str(GPU) if GPU is not None else 'CPU'}")
report = {}
for name in names:
    ta, tb = truth[f"{name}_A"], truth[f"{name}_B"]
    kind = ta["kind"]
    log(f"=== {name} ({'facture' if kind == 'invoice' else 'formulaire'})")
    r = {"kind": kind}
    try:
        img_a = Image.open(V / f"{name}_A.png").convert("RGB")
        img_b0 = [Image.open(V / f"{name}_{c}.png").convert("RGB") for c in "BC" if (V / f"{name}_{c}.png").exists()]
        prop = al.propose(reader, img_a, False, None, second=img_b0)  # like the app: the next documents of the folder
        r["detected_kind"] = prop["kind"]
        if prop["kind"] != kind:  # the user said what he reads: the app reads the page again with that type
            log(f"   type vu : {prop['kind']} -> relu comme {kind}")
            prop = al.propose(reader, prop["page"], True, None, kind=kind, straight=True, second=img_b0)
        fields = [dict(f) for f in prop["fields"]]
        cols = [dict(c) for c in prop["columns"]]
        model = al.build_model(kind, prop["cuts"], fields, cols, prop["totals"], prop["raw"], name)
        first = al.finish(al.parse_with(model, prop["raw"], fields), model)
        r["A_seconds"] = round(prop["seconds"])
        r["A_columns"] = [c["name"] for c in cols]
        if kind == "form":
            r["A"] = score_form({f["key"]: f.get("value") or "" for f in fields}, {f["key"]: f["name"] for f in fields}, ta)
        else:
            r["A"] = score_invoice(first, ta)
        log(f"   A : {r['A_seconds']} s · {json.dumps({k: v for k, v in r['A'].items() if k not in ('missing', 'bad_rows', 'flags')}, ensure_ascii=False)}")
        mdir = al.save_model(model, prop["page"], OUT / "modeles_variety")
        model["_dir"] = mdir
        invoice._ALIGN.pop(str(mdir), None)
        img_b = Image.open(V / f"{name}_B.png").convert("RGB")
        t = time.perf_counter()
        inv = al.finish(invoice.read_invoice(reader, img_b, model), model)
        inv.pop("page_image", None)
        r["B_seconds"] = round(time.perf_counter() - t)
        r["B_align"] = inv.get("align", {}).get("method")
        if "show" in sys.argv:  # what was read on B, field by field
            log("   B lu :", {f["name"]: inv["header"].get(f["key"]) for f in model["header"]})
        if kind == "form":
            r["B"] = score_form(inv["header"], {f["key"]: f["name"] for f in model["header"]}, tb)
        else:
            r["B"] = score_invoice(inv, tb)
        log(f"   B : {r['B_seconds']} s · aligné {r['B_align']} · {json.dumps({k: v for k, v in r['B'].items() if k not in ('missing', 'bad_rows', 'flags')}, ensure_ascii=False)}")
        for part in ("A", "B"):
            if r[part].get("missing"):
                log(f"   {part} manque : {r[part]['missing']}")
            if r[part].get("bad_rows"):
                log(f"   {part} lignes fausses : {r[part]['bad_rows']}")
            if r[part].get("flags"):
                log(f"   {part} jaune : {r[part]['flags']}")
    except Exception as e:  # noqa: BLE001
        import traceback

        r["error"] = repr(e)
        log("   ERREUR", traceback.format_exc())
    report[name] = r
    (OUT / "real_variety.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
reader.close()

print("\n" + "=" * 100)
print(f"{'modèle':34} {'A (1er document)':28} {'B (lu avec le modèle)':28}")
for name, r in report.items():
    def cell(x):
        if not x:
            return "ERREUR"
        if "found" in x:
            return f"{x['found']}/{x['total']} infos ({x['well_named']} bien nommées)"
        return f"{'PARFAIT' if x['perfect'] else 'à revoir'} · lignes {x['rows_ok']} · jaune {x['yellow']}"
    print(f"{name:34} {cell(r.get('A')):28} {cell(r.get('B')):28}")
log(f"fini en {(time.perf_counter() - T0) / 60:.1f} min")
