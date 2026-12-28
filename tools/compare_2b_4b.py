"""Quick comparison Qwen3.5-2B (Q8, the shipped one) vs Qwen3.5-4B (Q4_K_M, dev only) on the same 4 documents:
2 simple printed ones (a form, an invoice) and 2 handwritten ones (a scanned form, a form filled over its boxes).
For each: what is read right, seconds, RAM of the engine (peak), CPU use while reading, engine start time.
Run: python tools/compare_2b_4b.py   -> demo/out/compare_2b_4b.json + a table
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import psutil  # noqa: E402
from PIL import Image  # noqa: E402

import auto_layout as al  # noqa: E402
import invoice  # noqa: E402
from engine import LlamaReader  # noqa: E402

V = ROOT / "demo" / "variety"
truth = json.loads((V / "truth.json").read_text(encoding="utf-8"))
DOCS = [("formulaire_patient_A", "imprimé"), ("facture_client_droite_A", "imprimé"),
        ("formulaire_manuscrit_scan_A", "manuscrit"), ("formulaire_manuscrit_deborde_A", "manuscrit")]
THREADS = __import__("engine").default_threads()


def n(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def same(found, want):
    a, b = n(found), n(want)
    if not a or not b:
        return False
    if a == b or (len(re.sub(r"\D", "", str(want))) >= 4 and re.sub(r"\D", "", str(found)) == re.sub(r"\D", "", str(want))):
        return True
    return (len(b) >= 4 and b in a and len(a) <= len(b) + 12) or (len(a) >= 8 and a in b and len(b) <= len(a) + 6)


def score(name, prop):
    t = truth[name]
    if t["kind"] == "form":
        vals = [f.get("value") or "" for f in prop["fields"]]
        got = sum(1 for w in t["fields"].values() if any(same(v, w) for v in vals))
        return got, len(t["fields"])
    fields = [dict(f) for f in prop["fields"]]
    cols = [dict(c) for c in prop["columns"]]
    model = al.build_model("invoice", prop["cuts"], fields, cols, prop["totals"], prop["raw"], "cmp")
    inv = al.finish(al.parse_with(model, prop["raw"], fields), model)
    vals = list(inv["header"].values())
    pts = [any(re.sub(r"\D", "", t["numero"]) in re.sub(r"\D", "", v) for v in vals),
           any(re.sub(r"\D", "", v) == re.sub(r"\D", "", t["date"]) for v in vals),
           any(same(v, t["client"]) for v in vals)]
    for i, r in enumerate(t["rows"]):
        ln = inv["lines"][i] if i < len(inv["lines"]) else {}
        pts.append(any(invoice.num(v) is not None and round(invoice.num(v), 3) == round(r["total"], 3) for v in ln.values()))
    for k in ("total_ht", "tva", "total_ttc"):
        v = inv["totals"].get(k)
        pts.append(invoice.num(v) is not None and round(invoice.num(v), 3) == round(t[k], 3))
    return sum(pts), len(pts)


class Watch:
    """Samples the engine process: peak RAM, CPU % of the whole PC while it reads."""
    def __init__(self, pid):
        self.p = psutil.Process(pid)
        self.peak, self.cpu, self.run = 0, [], True
        self.p.cpu_percent(None)
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while self.run:
            try:
                self.peak = max(self.peak, self.p.memory_info().rss)
                c = self.p.cpu_percent(0.5) / psutil.cpu_count()
                if c > 5:
                    self.cpu.append(c)
            except psutil.Error:
                return

    def stop(self):
        self.run = False
        self.t.join(2)
        return self.peak / 1e9, (sum(self.cpu) / len(self.cpu) if self.cpu else 0)


OUTF = ROOT / "demo/out/compare_2b_4b.json"
VARIANTS = sys.argv[1:] or ["qwen35", "qwen35_4b"]   # only these are run; the others keep their saved results
LABEL = {"qwen35_08b": "0.8B CPU", "qwen35": "2B CPU", "qwen35_4b": "4B CPU",
         "qwen35_08b@gpu": "0.8B GPU", "qwen35@gpu": "2B GPU", "qwen35_4b@gpu": "4B GPU"}


def vram_used():
    """GB of video memory used on the NVIDIA card (dev measure only), None elsewhere."""
    import subprocess
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        return int(out.split()[0]) / 1024
    except Exception:
        return None
saved = json.loads(OUTF.read_text(encoding="utf-8")) if OUTF.exists() else {}
report = saved | {"pc": {"cpu": f"{psutil.cpu_count(False)} cœurs / {psutil.cpu_count()} fils", "ram_go": round(psutil.virtual_memory().total / 1e9, 1),
                 "threads": THREADS}}
for key in VARIANTS:
    variant, _, dev = key.partition("@")
    model_file, mmproj = LlamaReader.MODELS[variant]
    disk = sum((ROOT / "models" / f).stat().st_size for f in (model_file, mmproj)) / 1e9
    print(f"\n===== {key}  ({model_file.split('/')[-1]}, {disk:.2f} Go sur le disque)", flush=True)
    v0 = vram_used()
    r = LlamaReader(variant, threads=THREADS, gpu="Vulkan0" if dev == "gpu" else None)
    v1 = vram_used()
    w = Watch(r.proc.pid)
    res = {"disk_go": round(disk, 2), "load_s": round(r.load_seconds, 1), "docs": {},
           "vram_go": round(v1 - v0, 2) if (v0 is not None and v1 is not None and dev) else 0}
    for name, kind in DOCS:
        img = Image.open(V / f"{name}.png").convert("RGB")
        t0 = time.perf_counter()
        prop = al.propose(r, img, False, None)
        want = truth[name]["kind"]
        if prop["kind"] != want:
            prop = al.propose(r, prop["page"], True, None, kind=want, straight=True)
        secs = time.perf_counter() - t0
        got, tot = score(name, prop)
        res["docs"][name] = {"type": kind, "ok": got, "total": tot, "seconds": round(secs)}
        print(f"   {name:34} {kind:9} {got}/{tot}   {secs:5.0f} s", flush=True)
    res["ram_peak_go"], res["cpu_pct"] = (round(x, 2) for x in w.stop())
    r.close()
    report[key] = res
    print(f"   démarrage {res['load_s']} s · RAM max {res['ram_peak_go']} Go · CPU {res['cpu_pct']:.0f} %", flush=True)
    time.sleep(3)

OUTF.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
cols = [v for v in LABEL if v in report]
print("\n" + "=" * (36 + 20 * len(cols)))
print(f"{'':36}" + "".join(f"{LABEL[v]:>20}" for v in cols))
for name, kind in DOCS:
    print(f"{name[:34]:36}" + "".join(f"{report[v]['docs'][name]['ok']:>9}/{report[v]['docs'][name]['total']:<3}{report[v]['docs'][name]['seconds']:>5} s" for v in cols))
for k, lab in (("load_s", "démarrage (s)"), ("ram_peak_go", "RAM max (Go)"), ("cpu_pct", "CPU moyen (%)"), ("disk_go", "disque (Go)"), ("vram_go", "mémoire carte (Go)")):
    print(f"{lab:36}" + "".join(f"{report[v].get(k, 0):>20}" for v in cols))
