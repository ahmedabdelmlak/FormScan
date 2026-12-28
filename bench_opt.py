"""Try every speed/accuracy option on the hard forms (CPU, llama-server, 4 threads).

For each configuration: accuracy (characters right, spaces ignored), fields fully right, seconds per
form (8 fields), peak RAM. Raw answers are saved to results_<name>.json for the cascade study.
Usage: python bench_opt.py hard [config-name-substring ...]
"""
import base64
import io
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil
from PIL import Image

from align import Aligner, crop_fields, trim, trim_pad
from engine import cer

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent
D = Path(sys.argv[1])
SERVER = HERE / "llama" / "llama-server.exe"
M = HERE / "models"
Q35 = M / "Qwen3.5-2B-GGUF"
LON = M / "LightOnOCR-3-0.8B-GGUF"
URL = "http://127.0.0.1:8092"

LONG = ('Ce morceau de formulaire contient le champ « {label} ». Recopie exactement le texte écrit à la main, '
        "avec les accents. Réponds seulement avec ce texte, sans le nom du champ.")
SHORT_PREFIX = ("Texte manuscrit en français, alphabet latin. Recopie-le exactement, sans les mots barrés. "
                "Réponds seulement avec ce texte. Champ : ")

# name: (model, mmproj, extra server flags, crop, prompt style, max_tokens)
CONFIGS = {
    "A0 qwen35-q8 no-align":        (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "loose", "long-img-first", 40),
    "A1 qwen35-q8 aligned":         (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-img-first", 40),
    "A2 +trim":                     (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "trim", "long-img-first", 40),
    "A3 +short prompt first":       (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "trim", "short-text-first", 40),
    "A4 +max 24 tokens":            (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "trim", "short-text-first", 24),
    "A5 +image<=64 tokens":         (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", ["--image-max-tokens", "64"], "trim", "short-text-first", 24),
    "A6 aligned+short prompt":      (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "short-text-first", 24),
    "A7 trim+pad+short prompt":     (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "trimpad", "short-text-first", 24),
    "A8 aligned+short, img<=96":    (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", ["--image-max-tokens", "96"], "aligned", "short-text-first", 24),
    "A9 aligned+long text first":   (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-text-first", 24),
    "A10 aligned+long, max 24":     (Q35 / "Qwen3.5-2B-Q8_0.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-img-first", 24),
    "L2 lighton aligned":          (LON / "LightOnOCR-3-0.8B.Q8_0.gguf", LON / "LightOnOCR-3-0.8B.mmproj-q8_0.gguf", [], "aligned", "image-only", 40),
    "L3 lighton trim+pad":          (LON / "LightOnOCR-3-0.8B.Q8_0.gguf", LON / "LightOnOCR-3-0.8B.mmproj-q8_0.gguf", [], "trimpad", "image-only", 40),
    "B6 qwen35-q6":                (Q35 / "Qwen3.5-2B-Q6_K.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-img-first", 24),
    "B5 qwen35-q5":                 (Q35 / "Qwen3.5-2B-Q5_K_M.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-img-first", 24),
    "B4 qwen35-q4":                 (Q35 / "Qwen3.5-2B-Q4_K_M.gguf", Q35 / "mmproj-F16.gguf", [], "aligned", "long-img-first", 24),
    "L0 lighton no-align":          (LON / "LightOnOCR-3-0.8B.Q8_0.gguf", LON / "LightOnOCR-3-0.8B.mmproj-q8_0.gguf", [], "loose", "image-only", 40),
    "L1 lighton aligned+trim":      (LON / "LightOnOCR-3-0.8B.Q8_0.gguf", LON / "LightOnOCR-3-0.8B.mmproj-q8_0.gguf", [], "trim", "image-only", 40),
}


def jpeg(img: Image.Image) -> str:
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=92)
    return base64.b64encode(b.getvalue()).decode()


def build_items():
    tpl = json.loads((D / "template.json").read_text(encoding="utf-8"))
    truth = json.loads((D / "truth.json").read_text(encoding="utf-8"))
    al = Aligner(Image.open(D / "blank.png"))
    items, align_secs = [], []
    for name, ans in truth.items():
        photo = Image.open(D / name)
        t = time.perf_counter()
        page, _ = al.align(photo)
        crops = crop_fields(page, tpl)
        trimmed = {k: trim(v) for k, v in crops.items()}
        padded = {k: trim_pad(v) for k, v in crops.items()}
        align_secs.append(time.perf_counter() - t)
        sx, sy = photo.width / tpl["size"][0], photo.height / tpl["size"][1]
        for key, f in tpl["fields"].items():
            x0, y0, x1, y1 = f["box"]
            loose = photo.crop((int(x0 * sx) - 30, int(y0 * sy) - 30, int(x1 * sx) + 30, int(y1 * sy) + 30))
            items.append({"form": name, "key": key, "label": f["label"], "text": ans[key],
                          "loose": jpeg(loose), "aligned": jpeg(crops[key]), "trim": jpeg(trimmed[key]),
                          "trimpad": jpeg(padded[key])})
    return items, sum(align_secs) / len(align_secs)


def ask(b64, style, label, max_tokens):
    img = {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
    if style == "image-only":
        content = [img]
    elif style == "long-img-first":
        content = [img, {"type": "text", "text": LONG.format(label=label)}]
    elif style == "long-text-first":
        content = [{"type": "text", "text": LONG.format(label=label)}, img]
    else:  # constant instruction first so llama.cpp can reuse it from the cache, then the label, then the image
        content = [{"type": "text", "text": SHORT_PREFIX + label}, img]
    body = {"messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": max_tokens,
            "logprobs": True, "top_logprobs": 1, "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        ch = json.load(r)["choices"][0]
    toks = (ch.get("logprobs") or {}).get("content") or []
    return ch["message"]["content"] or "", [t["logprob"] for t in toks]


def clean(s):
    import re
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    s = re.sub(r"[*#`]+", " ", s)
    return " ".join(s.split()).lstrip(": ").strip().strip('"')


def start(model, mmproj, flags):
    log = open(D / "server.log", "w")
    p = subprocess.Popen([str(SERVER), "-m", str(model), "--mmproj", str(mmproj), "-t", "4", "-c", "4096",
                          "-np", "1", "--port", "8092", "--no-warmup", "--jinja", *flags], stdout=log, stderr=log)
    while True:
        try:
            urllib.request.urlopen(URL + "/health", timeout=2)
            return p
        except Exception:
            if p.poll() is not None:
                raise RuntimeError("server failed, see server.log")
            time.sleep(0.3)


if __name__ == "__main__":
    items, align_s = build_items()
    print(f"{len(items)} fields from {len(items) // 8} hard forms; alignment+cutting {align_s:.2f}s per form\n")
    wanted = sys.argv[2:]
    summary = []
    for name, (model, mmproj, flags, crop, style, mt) in CONFIGS.items():
        if wanted and not any(w in name for w in wanted):
            continue
        p = start(model, mmproj, flags)
        rows = []
        for it in items:
            t = time.perf_counter()
            raw, lps = ask(it[crop], style, it["label"], mt)
            secs = time.perf_counter() - t
            got = clean(raw)
            rows.append({"form": it["form"], "key": it["key"], "truth": it["text"], "read": got,
                         "err": min(1.0, cer(got, it["text"])), "secs": secs, "logprobs": lps})
        peak = psutil.Process(p.pid).memory_info().peak_wset / 2**30
        p.terminate()
        p.wait()
        (D / f"results_{name.split()[0]}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
        n_forms = len(rows) / 8
        acc = 100 * (1 - sum(r["err"] for r in rows) / len(rows))
        exact = sum(r["err"] == 0 for r in rows)
        per_form = sum(r["secs"] for r in rows) / n_forms
        line = f"{name:26} {acc:5.1f}% chars | {exact:2}/{len(rows)} fields fully right | {per_form:5.1f}s per form | RAM {peak:.1f} GB"
        print(line, flush=True)
        summary.append(line)
    print("\n==== SUMMARY\n" + "\n".join(summary))
