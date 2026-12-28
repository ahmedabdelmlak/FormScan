"""Owner 2026-11-20: FormScan names every information with the label PRINTED on the page (« TEL » stays « TEL ») and
reads exactly what is printed. The real window learns the 1st copy of each layout of demo/libelles (make_labels.py),
then reads the others; compared with truth.json:
  name   the printed label is the name of an information (spaces, case, accents, dots and « : » ignored)
  value  on the other copies, that information holds the printed value
  totals the totals keep their printed labels and the right amounts
python tools/test_labels.py F gpu [layout ...]"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# python tools/test_labels.py F gpu [form|bizarre] [layout ...]: form = demo/libelles_form, bizarre = demo/bizarre
SETS = {"form": "libelles_form", "bizarre": "bizarre", "faibles": "faibles", "inclinees": "inclinees", "tampons": "tampons", "tampons2": "tampons2"}
CHOSEN = next((a for a in sys.argv[3:4] if a in SETS), None)
if CHOSEN:
    sys.argv.remove(CHOSEN)
SET = ROOT / "demo" / SETS.get(CHOSEN, "libelles")
TRUTH = json.loads((SET / "truth.json").read_text(encoding="utf-8"))


def n(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    return re.sub(r"[^a-z0-9@]", "", "".join(c for c in s if not unicodedata.combining(c)).lower())


def run_layout(folder, args, form=False):
    out = Path(tempfile.mkdtemp()) / "res.json"
    p = ROOT / "tools" / "test_100.py"
    src = p.read_text(encoding="utf-8")
    pairs = [('BATCH = ROOT / "demo" / "batch100"', f'BATCH = Path(r"{folder}")'),
                     ('TRUTH = json.loads((BATCH / "truth.json").read_text(encoding="utf-8"))', "TRUTH = {}")]
    if form:
        pairs.append(("w.inv.setChecked(True)", "w.frm.setChecked(True)"))
    for old, new in pairs:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    src = src[:src.index("# ---------------- what is right")] + rf'''
import json as _j
_res = {{"model": [[f["key"], f["name"]] for f in W.read_model["header"]],
        "totals_model": [[t["key"], t["name"]] for t in W.read_model["totals"]],
        "columns": [c["name"] for c in W.read_model.get("columns", [])],
        "boxes": W.read_model.get("boxes") or {{}}, "example": str(Path(W.read_model["_dir"]) / W.read_model["example"]) if W.read_model.get("example") else None,
        "lines": [[{{k: v for k, v in ln.items() if not k.startswith("_")}} for ln in i["lines"]][:2] for i in W.results],
        "results": [{{"file": Path(i["file"]).stem, "header": i["header"],
                     "totals": {{k: v for k, v in i["totals"].items() if not k.startswith("_")}},
                     "flags": dict(i["flags"])}} for i in W.results],
        "errors": len(errors)}}
Path(r"{out}").write_text(_j.dumps(_res, ensure_ascii=False), encoding="utf-8")
try:
    W.worker.reader and W.worker.reader.close()
except Exception:
    pass
import os as _os
_os._exit(0)
'''
    script = out.parent / "run.py"
    script.write_text(f"import sys\nsys.argv = {[str(p)] + args!r}\n__file__ = {str(p)!r}\n" + src, encoding="utf-8")
    subprocess.run([sys.executable, str(script)], cwd=str(ROOT), timeout=1500, capture_output=True)
    return json.loads(out.read_text(encoding="utf-8")) if out.exists() else None


def num(v):  # the app's own number reader (« 1.234,500 DT », « -120,000 »)
    sys.path.insert(0, str(ROOT))
    import invoice
    return invoice.num(v)


def main():
    args = sys.argv[1:3] or ["F", "gpu"]
    only = sys.argv[3:]
    tot = {"name": [0, 0], "value": [0, 0], "tname": [0, 0], "tvalue": [0, 0], "flags": 0, "errors": 0, "silent": 0}
    for folder in sorted(d for d in SET.iterdir() if d.is_dir()):
        if only and folder.name not in only:
            continue
        first = TRUTH[f"{folder.name}/copie_01"]
        FORM = first.get("kind") == "form"
        r = run_layout(folder, args, FORM)
        print(f"\n####### {folder.name}")
        if not r:
            print("  (no result)")
            tot["errors"] += 1
            continue
        names = {n(name): key for key, name in r["model"]}
        print("  informations :", [name for _, name in r["model"]])
        print("  totaux       :", [name for _, name in r["totals_model"]])
        print("  repérées     :", r.get("boxes"), r.get("example"))
        print("  colonnes     :", r.get("columns"), " 1re ligne lue :", (r.get("lines") or [[None]])[-1][:1])
        first = TRUTH[f"{folder.name}/copie_01"]
        miss_name = []
        for lab, _ in first["header"]:
            tot["name"][1] += 1
            if n(lab) in names:
                tot["name"][0] += 1
            else:
                miss_name.append(lab)
        tn = {n(name) for _, name in r["totals_model"]}
        miss_t = [lab for lab, _ in first.get("totals", []) if n(lab) not in tn]
        tot["tname"][0] += len(first.get("totals", [])) - len(miss_t)
        tot["tname"][1] += len(first.get("totals", []))
        print("  libellés imprimés absents :", miss_name, " totaux absents :", miss_t)
        for res in r["results"]:
            tr = TRUTH.get(f"{folder.name}/{res['file']}")
            if not tr or res["file"] == "copie_01":
                continue
            bad = []
            for lab, val in tr["header"]:
                key = names.get(n(lab))
                if not key:
                    continue
                tot["value"][1] += 1
                got = res["header"].get(key, "")
                if n(got) == n(val):
                    tot["value"][0] += 1
                else:
                    bad.append(f"{lab}={got!r} (imprimé {val!r})")
                    if not any(key in fk for fk in res["flags"]):
                        tot["silent"] += 1
                        bad[-1] += " [NON COLORÉ]"
            for k in () if FORM else ("total_ht", "tva", "total_ttc"):
                tot["tvalue"][1] += 1
                g = num(res["totals"].get(k))
                if g is not None and abs(g - tr[k]) < 0.002:
                    tot["tvalue"][0] += 1
                else:
                    bad.append(f"{k}={res['totals'].get(k)!r} (vrai {tr[k]})")
                    if not res["flags"]:
                        tot["silent"] += 1
                        bad[-1] += " [NON COLORÉ]"
            tot["flags"] += bool(res["flags"])
            print(f"  {res['file']}: {'OK' if not bad else 'faux : ' + ' · '.join(bad)}"
                  f"{'  à vérifier ' + str(res['flags']) if res['flags'] else ''}")
        tot["errors"] += r["errors"]
    print("\n================ RÉSUMÉ")
    print(f"noms = libellé imprimé : {tot['name'][0]}/{tot['name'][1]} · valeurs lues justes : {tot['value'][0]}/{tot['value'][1]}"
          f" · noms des totaux imprimés : {tot['tname'][0]}/{tot['tname'][1]} · montants justes : {tot['tvalue'][0]}/{tot['tvalue'][1]}")
    print(f"copies marquées « à vérifier » : {tot['flags']} · erreurs Python : {tot['errors']}"
          f" · erreurs NON colorées : {tot['silent']}")


if __name__ == "__main__":
    main()
