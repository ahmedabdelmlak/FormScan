"""Read a form photo with a small local vision model, on the CPU only.

Two ways:
  page   - the whole photo goes to the model, which answers all fields as JSON.
  fields - the template says where each field is; each field is cut out and read alone.
"""
import json
import os
import re
import time
from pathlib import Path

from PIL import Image

MODEL_ID = os.environ.get("SCAN_VL_MODEL", "")  # PyTorch path (dev only, torch is excluded from the build)
import sys

# packaged app (PyInstaller): llama/, models/, data/ sit next to FormScan.exe
HERE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
# llama.cpp + models: next to the app, else SCAN_ENGINE_DIR (dev builds use the project's copy, no 4 GB duplicate)
ENGINE_DIR = HERE if (HERE / "llama").exists() else Path(os.environ.get("SCAN_ENGINE_DIR", HERE))
CPU_SHARE = 0.80  # the reading uses at most 80 % of the PC: the rest stays free for the user


def catalog() -> dict:
    """{variant: [model file, image file]} read from models/catalog.json (paths relative to models/). The dev tree
    lists every variant by its real path; the shipped build writes a neutral one. No model name is written in code."""
    try:
        return {k: tuple(v) for k, v in json.loads((ENGINE_DIR / "models" / "catalog.json").read_text("utf-8")).items()}
    except Exception:  # noqa: BLE001
        return {}


def model_files(variant: str):
    """The (model, image) files for this variant. The shipped catalog has one generic entry (keyed by edition, not by
    model name), so when the exact variant is absent and only one model is installed, that one is used."""
    cat = catalog()
    return cat.get(variant) or (next(iter(cat.values())) if len(cat) == 1 else None)


def default_threads() -> int:
    """Threads for the reading engine on THIS PC: 80 % of its threads, never more (4 -> 3, 8 -> 6, 12 -> 9, 16 -> 12).
    SCAN_THREADS overrides it (tests, support)."""
    if os.environ.get("SCAN_THREADS"):
        return max(1, int(os.environ["SCAN_THREADS"]))
    return max(1, int((os.cpu_count() or 4) * CPU_SHARE))



# FormScan never uses the Internet: its only « network » talk is with its own AI engine on THIS PC (127.0.0.1).
# urllib would send even that through a proxy set in Windows (companies, cafés): the reading would then fail. No proxy.
import urllib.request as _urlreq  # noqa: E402

_LOCAL = _urlreq.build_opener(_urlreq.ProxyHandler({}))

class Reader:
    """PyTorch fallback (dev only). torch is imported here, not at the top, so the customer package
    (llama.cpp) does not need PyTorch at all (~1 GB less)."""

    def __init__(self, model_id: str = MODEL_ID):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        torch.set_num_threads(max(1, (torch.get_num_threads() or 4)))

        t = time.perf_counter()
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_id, dtype=getattr(torch, os.environ.get("SCAN_DTYPE", "bfloat16")), device_map="cpu"
        ).eval()
        self.load_seconds = time.perf_counter() - t

    def _ask(self, image: Image.Image, prompt: str, max_new_tokens: int, max_side: int) -> str:
        image = image.convert("RGB")
        image.thumbnail((max_side, max_side))
        messages = [{"role": "user", "content": [{"type": "image", "image": image}, {"type": "text", "text": prompt}]}]
        inputs = self.processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt"
        )
        import torch

        with torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        new = out[0][inputs["input_ids"].shape[1]:]
        return self.processor.decode(new, skip_special_tokens=True).strip()

    def read_page(self, image: Image.Image, template: dict) -> dict:
        fields = template["fields"]
        listing = "\n".join(f'- "{k}": {v["label"]}' for k, v in fields.items())
        prompt = (
            "Cette photo est un formulaire français rempli à la main. "
            "Recopie exactement ce qui est écrit à la main pour chaque champ, avec les accents. "
            "Réponds uniquement avec un objet JSON qui a ces clés :\n" + listing
        )
        raw = self._ask(image, prompt, max_new_tokens=300, max_side=1280)
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            data = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            data = {}
        return {k: str(data.get(k, "")).strip() for k in fields}

    def read_crop(self, crop: Image.Image, label: str) -> str:
        prompt = (
            f"Ce morceau de formulaire contient le champ « {label} ». "
            "Recopie exactement le texte écrit à la main, avec les accents. "
            "Réponds seulement avec ce texte, sans le nom du champ."
        )
        # 24 tokens is enough for any field and stops a model that starts repeating itself
        v = self._ask(crop, prompt, max_new_tokens=24, max_side=900).strip().strip('"').strip()
        if re.search(r"[Ѐ-ӿ]", v):
            # small images sometimes make the model answer in Cyrillic: ask once more, saying it is French
            v = self._ask(crop, prompt + " Le texte est en français, écrit avec l'alphabet latin.",
                          max_new_tokens=24, max_side=900).strip().strip('"').strip()
        return v

    def read_fields(self, image: Image.Image, template: dict) -> dict:
        return read_form(image, template, self.read_crop, self)


_ALIGNERS: dict = {}
CHOOSE = ("Ce morceau de formulaire contient le champ « {label} », écrit à la main. Voici des {what} possibles : "
          "{cands}. Si l'un d'eux est écrit, réponds exactement par ce {one}. Sinon, recopie le texte écrit. "
          "Réponds seulement avec le texte.")
WHAT = {"nom": ("noms de famille", "nom"), "prenom": ("prénoms", "prénom"), "ville": ("villes", "nom de ville")}


def _tools(template: dict):
    """Aligner + ink meter of the template's blank form (built once, kept)."""
    from align import Aligner
    from marks import InkMeter

    blank = template["blank"]
    path = str(template.get("_dir", HERE) / blank) if not os.path.isabs(blank) else blank
    if path not in _ALIGNERS:
        img = Image.open(path)
        _ALIGNERS[path] = (Aligner(img), InkMeter(img))
    return _ALIGNERS[path]


def cut_fields(image: Image.Image, template: dict) -> dict:
    """Cut every answer box. With a blank form in the template, the photo is first aligned on it
    (perspective, tilt, distance): on the hard test forms this took accuracy from 60% to 79%."""
    boxed = {k: f for k, f in template["fields"].items() if "box" in f}
    if template.get("blank"):
        from align import crop_fields

        page, _ = _tools(template)[0].align(image)
        return crop_fields(page, {"fields": boxed})
    sx, sy = image.width / template["size"][0], image.height / template["size"][1]
    return {k: image.crop((int(f["box"][0] * sx), int(f["box"][1] * sy), int(f["box"][2] * sx), int(f["box"][3] * sy)))
            for k, f in boxed.items()}


def read_form(image: Image.Image, template: dict, read_text, asker) -> dict:
    """Read every field of a form by its type.

    text   - model read -> crossed-out start dropped -> formats (date, phone, amount) -> names/places
             database; when a few names are plausible the model chooses among them, looking again
    choice - the ticked box, found by ink (no AI, ~20 ms)
    cell   - a table cell: empty cells are found by ink and skipped (no model call)
    Hard forms v2 (8 forms): text 80% -> 85% characters right, checkboxes 8/8, empty cells 30/30.
    """
    from lexicon import correct, drop_struck, fix_address, plain
    from rules import fix

    fields = template["fields"]
    out = {}
    page = ink = meter = None
    if template.get("blank"):
        aligner, meter = _tools(template)
        page, _ = aligner.align(image)
        ink = meter.ink_map(page)
    if page is not None:
        from align import crop_fields

        crops = crop_fields(page, {"fields": {k: f for k, f in fields.items() if "box" in f}})
    else:
        crops = cut_fields(image, template)
    for key, f in fields.items():
        kind = f.get("type", "text")
        if kind == "choice":
            out[key] = (meter.choice(ink, f["options"])[0] or "") if meter else ""
            continue
        if kind == "cell":
            if meter and meter.empty(ink, f["box"]):
                out[key] = ""
                continue
            out[key] = fix(key, read_text(crops[key], f["label"]))
            continue
        v = fix(key, drop_struck(read_text(crops[key], f["label"])))
        if key == "adresse":
            v = fix_address(v)
        v, status, cands = correct(key, v)
        if status == "ask" and asker is not None:
            what, one = WHAT[key]
            a = asker._ask(crops[key], CHOOSE.format(label=f["label"], what=what, cands=", ".join(cands), one=one),
                           max_new_tokens=16, max_side=900).strip().strip('"').strip()
            v = next((c for c in cands if plain(c) == plain(a)), a or v)
        out[key] = v
    return out


# The free CamScanner app stamps « Scanned with CamScanner » (older: « Scanned by CamScanner »), with its small « CS »
# logo, at the bottom right of every page (some versions also across the page). It is never part of the document:
# taken out of EVERY answer of the model, so no information, article, total or table can hold it (owner 2026-11-19).
# A key or a value left empty is dropped by the readers (fields_from_json, parse_header, parse_lines).
WATERMARK = re.compile(
    r"(?:\bCS\b[\s|:,.\-]*)?"                                    # the logo, when the model writes its two letters
    r"(?:(?:scann?ed|scann[ée]e?s?|num[ée]ris[ée]e?s?)\s+(?:with|by|avec|par)\s+)?"  # Scanned with / by, Scanné avec
    r"cam\s*scanner\s*[™®]?(?:\s*(?:pro|hd|\+))?(?:\s*app)?"       # CamScanner(™) (also « Cam Scanner »)
    r"|扫描全能王(?:\s*创建)?"                                    # the Chinese name of the app (« … created »)
    r"|\bscann?ed\s+(?:with|by)\b(?=\s*[\"|,\n]|\s*$)",            # « Scanned with » left alone (logo read as an image)
    re.I)


def no_watermark(text: str) -> str:
    if not text or not WATERMARK.search(text):
        return text
    out = WATERMARK.sub("", text)
    return "\n".join(ln.rstrip() for ln in out.split("\n"))


class LlamaReader(Reader):
    """Same reader, but the model runs in llama.cpp (GGUF, Q8): ~5x faster on CPU, ~3.3 GB RAM.

    Measured on a Ryzen 5 5500, 4 threads: 3 s per field, same accuracy as the PyTorch model.
    """

    # the variant -> (model file, image file) map is NOT written here: it is read from models/catalog.json, so the
    # shipped program carries no model name anywhere (owner 2026-11-21). In the dev tree catalog.json lists every
    # variant by its real path; the build writes a neutral catalog.json (one entry, generic file names).
    MODELS = catalog()  # kept for hardware.py / tools that look variants up by name

    def __init__(self, variant: str = "qwen35", threads: int = 0, port: int = 0, gpu: str | None = None):
        """gpu: a device id from hardware.gpus() ("Vulkan0") to run the whole model on that graphics card
        (llama_gpu/, the Vulkan build), None = the processor (llama/, the CPU build)."""
        threads = threads or default_threads()
        self.threads, self.gpu = threads, gpu
        bin_dir = ENGINE_DIR / ("llama_gpu" if gpu else "llama")
        # LightOnOCR only transcribes: it takes the image alone, no instruction.
        self.image_only = variant == "lighton"
        import atexit
        import subprocess
        import urllib.request

        files = model_files(variant)
        if not files:
            raise RuntimeError("modèle introuvable (models/catalog.json)")
        model, mmproj = files
        if not port:  # a free local port: two windows or another program on 8091 must not clash
            import socket

            with socket.socket() as sk:
                sk.bind(("127.0.0.1", 0))
                port = sk.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        t = time.perf_counter()
        for f in (bin_dir / "llama-server.exe", ENGINE_DIR / "models" / model, ENGINE_DIR / "models" / mmproj):
            if not f.exists():
                raise RuntimeError(f"fichier manquant : {f.name}")
        log_dir = Path(os.environ.get("LOCALAPPDATA", HERE)) / "FormScan"
        log_dir.mkdir(parents=True, exist_ok=True)
        self.log = open(log_dir / "moteur.log", "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(
            [str(bin_dir / "llama-server.exe"), "-m", str(ENGINE_DIR / "models" / model),
             "--mmproj", str(ENGINE_DIR / "models" / mmproj), "-t", str(threads), "-c", "4096",
             "--host", "127.0.0.1", "--port", str(port), "--no-warmup", "--jinja", "--log-disable"]
            # --log-disable: llama.cpp prints the model's name and architecture on start; off, so the engine log
            # (moteur.log, on the customer's PC) never names the model. Readiness is checked over HTTP, not the log.
            # lean server (bench 2026-11-18, 4B on the processor): one slot, no prompt cache, one checkpoint ->
            # private memory 4.8 -> 3.1 GB, same answers. FormScan reads one page at a time and never repeats a prompt.
            + ["-np", "1", "--cache-ram", "0", "--ctx-checkpoints", "1"]
            + (["--device", gpu, "-ngl", "99"] if gpu else ["--device", "none", "-ngl", "0"] if (bin_dir / "ggml-vulkan.dll").exists() else []),
            stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            # below normal priority: when the user works on the PC (Excel, browser), Windows serves him first
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
            cwd=str(bin_dir),
        )
        atexit.register(self.close)
        while True:
            try:
                _LOCAL.open(self.url + "/health", timeout=2)
                break
            except Exception:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"le moteur s'est arrêté (code {self.proc.returncode}), voir {log_dir / 'moteur.log'}")
                if time.perf_counter() - t > 300:
                    self.close()
                    raise RuntimeError("le moteur ne répond pas après 5 minutes")
                time.sleep(0.3)
        self.load_seconds = time.perf_counter() - t

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()

    def _ask(self, image: Image.Image, prompt: str, max_new_tokens: int, max_side: int, keep_lines: bool = False,
             **opts) -> str:
        """opts: extra sampling settings of llama-server for this request (repeat_penalty, dry_multiplier…)."""
        import base64
        import io
        import urllib.request

        image = image.convert("RGB")
        image.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=92)
        b64 = base64.b64encode(buf.getvalue()).decode()
        content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        if not self.image_only:
            content.append({"type": "text", "text": prompt})
        body = {"messages": [{"role": "user", "content": content}], "temperature": 0,
                "max_tokens": max_new_tokens, "chat_template_kwargs": {"enable_thinking": False}} | opts
        req = urllib.request.Request(self.url + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with _LOCAL.open(req, timeout=600) as r:
                    text = json.load(r)["choices"][0]["message"]["content"] or ""
                break
            except urllib.error.HTTPError:
                raise  # the engine answered with an error: trying again gives the same
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                # the local engine did not take the connection for a moment (seen once in 300 pages, WinError 10060):
                # wait and ask again rather than mark the invoice « lecture impossible »
                if attempt == 2 or self.proc.poll() is not None:
                    raise
                time.sleep(2)
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        text = no_watermark(text)
        if keep_lines:  # tables: one row per line
            return text.strip()
        return " ".join(re.sub(r"[*#`]+", " ", text).split()).lstrip(": ").strip()


class CascadeReader:
    """Fast model first, strong model only when needed.

    LightOnOCR-3 reads every field (~1 s); a read that passes the field's rule (date, phone, amount,
    city, name...) is kept, anything else is read again by Qwen3.5-2B (~3 s).
    Hard test forms (6 forms, 48 fields, CPU 4 threads): 80% characters right in 18 s per form,
    against 79% in 26 s for Qwen3.5 alone. Both models stay loaded: ~7 GB at peak, so this mode
    is for PCs with 12-16 GB; 8 GB PCs use Qwen3.5 alone.
    """

    def __init__(self, strong_variant: str = "qwen35"):
        t = time.perf_counter()
        self.fast = LlamaReader("lighton")
        self.strong = LlamaReader(strong_variant)
        self.load_seconds = time.perf_counter() - t
        self.last_sent = []

    def close(self):
        self.fast.close()
        self.strong.close()

    def read_fields(self, image: Image.Image, template: dict) -> dict:
        from rules import valid

        self.last_sent = []
        keys = {id(f): k for k, f in template["fields"].items()}  # noqa: F841

        def read_text(crop, label):
            key = next((k for k, f in template["fields"].items() if f["label"] == label), "")
            v = self.fast.read_crop(crop, label)
            if not valid(key, v):
                v = self.strong.read_crop(crop, label)
                self.last_sent.append(key)
            return v

        return read_form(image, template, read_text, self.strong)

    def read_page(self, image: Image.Image, template: dict) -> dict:
        return self.strong.read_page(image, template)


def make_reader():
    """SCAN_MODE=cascade (12-16 GB PCs) | single (default, 8 GB PCs). PyTorch if llama.cpp is missing."""
    if os.environ.get("SCAN_ENGINE", "llama") == "llama" and (ENGINE_DIR / "llama" / "llama-server.exe").exists():
        if os.environ.get("SCAN_MODE", "single") == "cascade":
            return CascadeReader(os.environ.get("SCAN_VARIANT", "qwen35"))
        return LlamaReader(os.environ.get("SCAN_VARIANT", "qwen35"))
    return Reader()


def score(found: dict, truth: dict) -> dict:
    return {k: found.get(k, "").strip() == v.strip() for k, v in truth.items()}


def cer(a: str, b: str) -> float:
    """Character error rate of a against truth b, spaces ignored."""
    a, b = a.replace(" ", ""), b.replace(" ", "")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(1, len(b))


if __name__ == "__main__":
    import sys

    template = json.loads((HERE / "template.json").read_text(encoding="utf-8"))
    truth = json.loads((HERE / "truth.json").read_text(encoding="utf-8"))
    photo = Image.open(HERE / (sys.argv[1] if len(sys.argv) > 1 else "form_photo.jpg"))
    modes = sys.argv[2:] or ["page", "fields"]
    r = make_reader()
    print(f"{type(r).__name__} loaded in {r.load_seconds:.1f} s")
    for mode in modes:
        t = time.perf_counter()
        found = r.read_page(photo, template) if mode == "page" else r.read_fields(photo, template)
        secs = time.perf_counter() - t
        ok = score(found, truth)
        errs = {k: cer(found.get(k, ""), v) for k, v in truth.items()}
        avg = sum(errs.values()) / len(errs)
        print(f"\n== {mode}: {sum(ok.values())}/{len(ok)} exact, {100 * (1 - avg):.0f}% characters right, {secs:.1f} s")
        for k in truth:
            print(f"  {'OK ' if ok[k] else 'BAD'} {k:15} err={100 * errs[k]:3.0f}%  read={found.get(k)!r}  truth={truth[k]!r}")
