"""Forms v2 (text + checkboxes + table) with Qwen3.5-2B Q8 alone (the 8 GB setup).

Measures, on the same reads:
  text fields  - plain read / + rules corrections / + crossed-out fix / + names-places database
                 (auto) / + model choosing among the closest names (ask step)
  wrong corrections - a correct read changed into a wrong one by the database (names not in the list)
  checkboxes   - right choice, no AI
  table        - empty cells found without the model; filled cells read
"""
import json
import sys
import time
from pathlib import Path

from PIL import Image

from align import Aligner, crop_fields
from engine import LlamaReader, cer
from lexicon import LISTS, correct, drop_struck, fix_address, plain
from marks import InkMeter
from rules import fix

sys.stdout.reconfigure(encoding="utf-8")
D = Path(sys.argv[1])
tpl = json.loads((D / "template.json").read_text(encoding="utf-8"))
truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
blank = Image.open(D / "blank.png")
al, meter = Aligner(blank), InkMeter(blank)
text_keys = [k for k, f in tpl["fields"].items() if f["type"] == "text"]
cell_keys = [k for k, f in tpl["fields"].items() if f["type"] == "cell"]
crop_tpl = {"size": tpl["size"], "fields": {k: f for k, f in tpl["fields"].items() if "box" in f}}

CHOOSE = ("Ce morceau de formulaire contient le champ « {label} », écrit à la main. Voici des {what} possibles : "
          "{cands}. Si l'un d'eux est écrit, réponds exactement par ce {one}. Sinon, recopie le texte écrit. "
          "Réponds seulement avec le texte.")
WHAT = {"nom": ("noms de famille", "nom"), "prenom": ("prénoms", "prénom"), "ville": ("villes", "nom de ville")}

r = LlamaReader("qwen35")
stages = ["read", "rules", "struck", "db_auto", "db_ask"]
errs = {s: [] for s in stages}
wrong_fix, choice_ok, choice_none = 0, 0, 0
cells = {"empty_right": 0, "empty_total": 0, "false_empty": 0, "errs": [], "model_calls": 0}
secs = {"text": 0.0, "ask": 0.0, "cells": 0.0, "marks": 0.0}
log = []
try:
    for name, ans in truth.items():
        photo = Image.open(D / name)
        page, _ = al.align(photo)
        crops = crop_fields(page, crop_tpl)
        t = time.perf_counter()
        ink = meter.ink_map(page)
        chosen, scores = meter.choice(ink, tpl["fields"]["situation"]["options"])
        secs["marks"] += time.perf_counter() - t
        choice_ok += chosen == ans["situation"]
        choice_none += chosen is None
        log.append(f"{name} situation: read={chosen} truth={ans['situation']} scores={ {k: round(v, 3) for k, v in scores.items()} }")

        for k in text_keys:
            label = tpl["fields"][k]["label"]
            t = time.perf_counter()
            raw = r.read_crop(crops[k], label)
            secs["text"] += time.perf_counter() - t
            v_rules = fix(k, raw)
            v_struck = fix(k, drop_struck(raw))
            v_auto, status, cands = correct(k, v_struck)
            if k == "adresse":
                v_auto = fix_address(v_struck)
            v_ask = v_auto
            if status == "ask":
                what, one = WHAT[k]
                t = time.perf_counter()
                ans_m = r._ask(crops[k], CHOOSE.format(label=label, what=what, cands=", ".join(cands), one=one),
                               max_new_tokens=16, max_side=900).strip().strip('"').strip()
                secs["ask"] += time.perf_counter() - t
                v_ask = next((c for c in cands if plain(c) == plain(ans_m)), ans_m if ans_m else v_auto)
            truth_v = ans[k]
            for s, v in zip(stages, [raw, v_rules, v_struck, v_auto, v_ask]):
                errs[s].append(min(1.0, cer(v, truth_v)))
            if cer(v_struck, truth_v) == 0 and cer(v_ask, truth_v) > 0:
                wrong_fix += 1
            in_db = k not in WHAT or any(plain(truth_v) == plain(e) for e in LISTS[{"nom": "noms", "prenom": "prenoms", "ville": "lieux"}[k]])
            log.append(f"  {k:14} {'' if in_db else '[NOT IN DB] '}truth={truth_v!r} read={raw!r} -> {v_ask!r} ({status})")

        for k in cell_keys:
            truth_v = ans[k]
            t = time.perf_counter()
            is_empty = meter.empty(ink, tpl["fields"][k]["box"])
            if truth_v == "":
                cells["empty_total"] += 1
                cells["empty_right"] += is_empty
            elif is_empty:
                cells["false_empty"] += 1
            v = ""
            if not is_empty:
                cells["model_calls"] += 1
                v = r.read_crop(crops[k], tpl["fields"][k]["label"])
                v = fix("montant", v.replace(" DT", "")).replace(" DT", "") if k.endswith("prix") else v
            secs["cells"] += time.perf_counter() - t
            if truth_v:
                cells["errs"].append(min(1.0, cer(v, truth_v)))
            log.append(f"  {k:14} truth={truth_v!r} read={v!r} {'(empty, no model)' if is_empty else ''}")
finally:
    r.close()

(D / "bench_v2.log").write_text("\n".join(log), encoding="utf-8")
n = len(truth)
print(f"{n} forms v2, Qwen3.5-2B Q8 alone, CPU 4 threads\n")
labels = {"read": "plain read", "rules": "+ rules (formats)", "struck": "+ crossed-out fix",
          "db_auto": "+ names/places database", "db_ask": "+ model chooses among names"}
for s in stages:
    e = errs[s]
    print(f"text {labels[s]:30} {100 * (1 - sum(e) / len(e)):5.1f}% chars | {sum(x == 0 for x in e):2}/{len(e)} fully right")
print(f"right reads made wrong by the database: {wrong_fix}")
print(f"\ncheckboxes: {choice_ok}/{n} right ({choice_none} unsure) | {1000 * secs['marks'] / n:.0f} ms per form, no AI")
ce = cells["errs"]
print(f"table: empty cells found {cells['empty_right']}/{cells['empty_total']}, filled cells taken for empty {cells['false_empty']}, "
      f"filled cells {100 * (1 - sum(ce) / len(ce)):.1f}% chars, {sum(x == 0 for x in ce)}/{len(ce)} fully right, "
      f"model called on {cells['model_calls']}/{len(cell_keys) * n} cells")
print(f"\ntime per form: text {secs['text'] / n:.1f}s + ask step {secs['ask'] / n:.1f}s + table {secs['cells'] / n:.1f}s")
