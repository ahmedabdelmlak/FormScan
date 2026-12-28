"""Cascade: LightOnOCR reads every field; a field is accepted when the model is confident (lowest
token probability >= threshold) AND it passes the template rule; otherwise Qwen3.5 reads it.
Uses the saved answers of both models (greedy decoding, so a real run gives the same answers).
Usage: python cascade_study.py hard L1 A4
"""
import json
import math
import sys
from pathlib import Path

from engine import cer
from rules import valid

sys.stdout.reconfigure(encoding="utf-8")
D, fast_name, strong_name = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
fast = json.loads((D / f"results_{fast_name}.json").read_text(encoding="utf-8"))
strong = json.loads((D / f"results_{strong_name}.json").read_text(encoding="utf-8"))
n_forms = len(fast) / 8


def report(label, picks):
    errs = [r["err"] for r in picks]
    print(f"{label:34} {100 * (1 - sum(errs) / len(errs)):5.1f}% chars | "
          f"{sum(e == 0 for e in errs):2}/{len(errs)} fully right", end="")


report(f"{fast_name} alone", fast)
print(f" | {sum(r['secs'] for r in fast) / n_forms:5.1f}s per form")
report(f"{strong_name} alone", strong)
print(f" | {sum(r['secs'] for r in strong) / n_forms:5.1f}s per form")
print()
for th in (0.50, 0.70, 0.80, 0.90, 0.95, 0.98):
    picks, secs, sent = [], 0.0, 0
    for f, s in zip(fast, strong):
        conf = math.exp(min(f["logprobs"])) if f["logprobs"] else 0.0
        secs += f["secs"]
        if conf >= th and valid(f["key"], f["read"]):
            picks.append(f)
        else:
            picks.append(s)
            secs += s["secs"]
            sent += 1
    report(f"cascade threshold {th:.2f}", picks)
    print(f" | {secs / n_forms:5.1f}s per form | {sent}/{len(fast)} fields sent to {strong_name}")

# rules only (no confidence) and confidence only, to see what each part brings
for label, test in (("rules only", lambda f: valid(f["key"], f["read"])),
                    ("confidence>=0.90 only", lambda f: f["logprobs"] and math.exp(min(f["logprobs"])) >= .9)):
    picks, secs, sent = [], 0.0, 0
    for f, s in zip(fast, strong):
        secs += f["secs"]
        if test(f):
            picks.append(f)
        else:
            picks.append(s)
            secs += s["secs"]
            sent += 1
    report(label, picks)
    print(f" | {secs / n_forms:5.1f}s per form | {sent}/{len(fast)} sent")

# the chosen setup: rules decide, then the house corrections (city list, amount format)
from rules import fix  # noqa: E402

picks, secs = [], 0.0
for f, s in zip(fast, strong):
    secs += f["secs"]
    r = f if valid(f["key"], f["read"]) else s
    if r is s:
        secs += s["secs"]
    v = fix(r["key"], r["read"])
    picks.append({"err": min(1.0, cer(v, r["truth"]))})
report("rules + corrections (FINAL)", picks)
print(f" | {secs / n_forms:5.1f}s per form")
picks = [{"err": min(1.0, cer(fix(s["key"], s["read"]), s["truth"]))} for s in strong]
report(f"{strong_name} alone + corrections", picks)
print()

# strict rules decide alone for typed fields; free-text fields also need a high AVERAGE confidence
STRICT = {"date_naissance", "telephone", "montant", "ville"}
print()
for th in (0.80, 0.85, 0.90, 0.95, 1.01):
    picks, secs, sent = [], 0.0, 0
    for f, s in zip(fast, strong):
        secs += f["secs"]
        mean = math.exp(sum(f["logprobs"]) / len(f["logprobs"])) if f["logprobs"] else 0.0
        ok = valid(f["key"], f["read"]) and (f["key"] in STRICT or mean >= th)
        if ok:
            picks.append(f)
        else:
            picks.append(s)
            secs += s["secs"]
            sent += 1
    lab = "strict rules only, free text -> strong" if th > 1 else f"rules + mean conf {th:.2f} on free text"
    report(lab, picks)
    print(f" | {secs / n_forms:5.1f}s per form | {sent}/{len(fast)} sent")
