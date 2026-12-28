"""First open on a PC (owner 2026-11-22): measure where the reading engine is faster, on the graphics card or on the
processor, and keep the answer in %LOCALAPPDATA%/FormScan/optimisation.json. hardware.choose() follows it.

The user only sees « Optimisation » with a bar to 100 % and the time left (factures_app.OptimiseDialog); the words
graphics card / processor are never shown.

What is measured, in this order:
  1. graphics card (only a dedicated card with the video memory the model needs; none -> no test, processor, saved
     at once without any window): engine start, one small warm-up question (the card prepares its programs), then the
     same reading twice (the faster one counts). The answer must be right (it reads the number and the total of a
     small drawn invoice) and some video memory must stay free after it (else the card would spill into the PC's
     memory and slow down on real pages). Any failure -> processor.
  2. processor: same warm-up and reading. It is stopped as soon as it takes longer than the card: then the card won.
  3. the faster one wins (the card needs to be at least 10 % faster: same answers, the processor is the safe road).
A test stopped (window closed, not enough free memory) saves nothing: it runs again at the next open.
It runs again only if the PC changes: another processor, a new graphics card, another model.
"""
import datetime
import difflib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import hardware

log = logging.getLogger("formscan")
FILE = hardware.OPTIM_FILE
FORMAT = 1
# expected seconds of each step on an ordinary PC (the bar and the time left start from these, then learn)
EST = {"gpu_load": 6, "gpu_warm": 3, "gpu_read": 4, "gpu_vram": 1, "cpu_load": 5, "cpu_warm": 4, "cpu_read": 10}
PROMPT = "Recopie exactement tout le texte de cette image, ligne par ligne."
WARM_PROMPT = "Quel mot est écrit ?"
LINES = ["FACTURE N° 2026-0413", "Date : 12/03/2026", "Client : SOCIETE ATLAS", "Total TTC : 1 254,600 DT"]
GPU_WINS = 0.9         # the card is kept only when it reads in less than 90 % of the processor's time
VRAM_LEFT_GB = 0.15    # free video memory that must remain once the engine read a page
SPILL_GB = 0.3         # engine memory Windows moved from the card into the PC's memory: more = the card is too small
CPU_STOP = 1.15        # the processor is stopped once it took 15 % longer than the card: the card won
LIMIT_LOAD_S = 150     # an engine that does not start in this time failed
LIMIT_ASK_S = 120     # one question that takes longer: the engine failed (on the card)
LIMIT_TOTAL_S = 420    # the whole test never takes more (7 min): what is not measured then -> processor


def cpu_name() -> str:
    if os.environ.get("SCAN_FAKE_CPU"):
        return os.environ["SCAN_FAKE_CPU"]
    import platform

    return (hardware._reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
            or platform.processor() or "?").strip()


def candidates(variant, hw):
    """Dedicated graphics cards with the free video memory this model needs, the most free first."""
    need = hardware.NEEDS.get(variant, {}).get("vram", 99)
    return sorted((g for g in hw["gpus"] if not g["integrated"] and g["free_gb"] >= need), key=lambda g: -g["free_gb"])


def saved():
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if d.get("format") == FORMAT else None
    except Exception:  # noqa: BLE001
        return None


def what_to_do(hw=None):
    """None: nothing to measure (done before for this PC, or the support forced a choice in moteur.json).
    Else {"variant", "cards"}: cards = [] -> only the processor can run, saved without a test (no window)."""
    force = hardware.settings()
    if "gpu" in force:  # the support chose: never overridden
        return None
    hw = hw or hardware.detect()
    variant = hardware.choose(hw, force={k: v for k, v in force.items() if k == "variant"})["variant"]
    cards = candidates(variant, hw)
    old = saved()
    if old and old.get("variant") == variant and old.get("cpu") == cpu_name():
        known = set(old.get("cards_seen", []))
        if all(g["name"] in known for g in cards):  # no new graphics card since: keep the old answer
            return None
    return {"variant": variant, "cards": cards, "hw": hw}


def save(result):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("optimisation : %s", json.dumps(result, ensure_ascii=False))


def save_cpu_only(todo, why="aucune carte graphique compatible"):
    save({"format": FORMAT, "variant": todo["variant"], "cpu": cpu_name(), "choice": "cpu", "gpu_id": None,
          "gpu_name": None, "cards_seen": [g["name"] for g in todo["hw"]["gpus"] if not g["integrated"]],
          "why": why, "date": datetime.datetime.now().isoformat(timespec="seconds")})


def test_image(width=1000):
    """A small drawn invoice (no file to ship): 4 lines of text the model must read back."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (width, 330), "white")
    d = ImageDraw.Draw(img)
    font = None
    for f in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(f, 42)
            break
        except Exception:  # noqa: BLE001
            continue
    font = font or ImageFont.load_default(size=42)
    for i, t in enumerate(LINES):
        d.text((40, 30 + i * 72), t, fill="black", font=font)
    return img


def good(answer: str) -> bool:
    """The engine read the drawn invoice: its number and its total are in the answer."""
    digits = re.sub(r"\D", "", answer or "")
    return "0413" in digits and "254600" in digits


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, " ".join((a or "").split()), " ".join((b or "").split())).ratio()


class Stopped(Exception):
    pass


class Optimiser:
    """Runs in a thread (start()); the window reads progress() every few tenths of a second."""

    def __init__(self, todo, reader_cls=None, gpus_fn=None, counters_fn=None):
        if reader_cls is None:
            from engine import LlamaReader as reader_cls
        self.todo, self.reader_cls, self.gpus_fn = todo, reader_cls, gpus_fn or hardware.gpus
        self.counters_fn = counters_fn or hardware.gpu_memory_counters
        self.card = todo["cards"][0] if todo["cards"] else None
        self.steps = [k for k in EST if self.card or k.startswith("cpu")]
        self.est = dict(EST)
        self.lock = threading.Lock()
        self.finished = {}            # step -> real seconds
        self.current, self.current_t = None, 0.0
        self.t0 = time.perf_counter()
        self.stop = False
        self.done = False
        self.result = None            # saved dict, or None if stopped / skipped
        self.error = ""
        self.pct_shown = 0.0
        self.reader = None
        self.thread = None

    # ---------------- progress for the window
    def _scale(self):
        est = sum(self.est[k] for k in self.finished)
        return min(4.0, max(0.5, sum(self.finished.values()) / est)) if est else 1.0

    def progress(self):
        """(percent 0-100, seconds left)."""
        with self.lock:
            if self.done:
                return 100.0, 0.0
            now = time.perf_counter()
            spent = sum(self.finished.values())
            scale = self._scale()
            left = [k for k in self.steps if k not in self.finished and k != self.current]
            cur_spent = now - self.current_t if self.current else 0.0
            cur_total = max(self.est[self.current] * scale, cur_spent * 1.15) if self.current else 0.0
            total = spent + cur_total + sum(self.est[k] * scale for k in left)
            pct = 100.0 * (spent + cur_spent) / total if total else 0.0
            self.pct_shown = max(self.pct_shown, min(pct, 99.0))
            return self.pct_shown, max(0.0, total - spent - cur_spent)

    def _begin(self, step):
        with self.lock:
            self.current, self.current_t = step, time.perf_counter()

    def _end(self, step):
        with self.lock:
            self.finished[step] = time.perf_counter() - self.current_t
            self.current = None

    def _drop(self, *steps):
        """Steps not needed any more (the card failed: no processor test needed either, it is the only road)."""
        with self.lock:
            self.steps = [k for k in self.steps if k not in steps or k in self.finished]

    # ---------------- running something with a time limit and the stop button
    def _timed(self, step, fn, limit):
        """(value, seconds). value is None when it failed or passed the limit (the engine is then stopped)."""
        box = {}

        def go():
            try:
                box["v"] = fn()
            except Exception as e:  # noqa: BLE001
                box["e"] = e

        self._begin(step)
        t = time.perf_counter()
        th = threading.Thread(target=go, daemon=True)
        th.start()
        secs = None
        while th.is_alive():
            th.join(0.1)
            if self.stop or time.perf_counter() - t > limit or time.perf_counter() - self.t0 > LIMIT_TOTAL_S:
                secs = time.perf_counter() - t  # the time when it was stopped, not the engine's slow goodbye
                self._kill()
                th.join(2)
                break
        secs = time.perf_counter() - t if secs is None else secs
        self._end(step)
        if self.stop:
            raise Stopped()
        if "e" in box:
            log.info("optimisation : %s : %s", step, box["e"])
        return box.get("v"), secs

    def _kill(self):
        r = self.reader
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass

    def _close(self):
        self._kill()
        try:
            if self.reader is not None:
                self.reader.proc.wait(10)
        except Exception:  # noqa: BLE001
            pass
        self.reader = None

    def _start_engine(self, step, gpu):
        def make():
            self.reader = self.reader_cls(self.todo["variant"], gpu=gpu)
            return self.reader
        r, secs = self._timed(step, make, LIMIT_LOAD_S)
        if r is None and self.reader is not None:  # started too late: not kept
            self._close()
        return r

    def _ask(self, step, image, prompt, tokens, limit):
        return self._timed(step, lambda: self.reader._ask(image, prompt, tokens, 1024), limit)

    # ---------------- the test
    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        try:
            self.result = self._measure()
            save(self.result)
        except Stopped:
            log.info("optimisation arrêtée : sera refaite à la prochaine ouverture")
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            log.warning("optimisation : erreur %s", e)
        finally:
            self._close()
            with self.lock:
                self.done = True

    def _measure(self):
        img, small = test_image(), test_image(400)
        res = {"format": FORMAT, "variant": self.todo["variant"], "cpu": cpu_name(),
               "cards_seen": [g["name"] for g in self.todo["hw"]["gpus"] if not g["integrated"]],
               "gpu_id": None, "gpu_name": None, "gpu_s": None, "cpu_s": None, "gpu_ok": False,
               "battery": self.todo.get("battery", "")}
        gpu_s, gpu_ans = None, ""
        if self.card:
            g = self.card
            res["gpu_name"], res["vram_free_before_gb"] = g["name"], round(g["free_gb"], 2)
            why = ""
            before = self.counters_fn()
            if self._start_engine("gpu_load", g["id"]) is None:
                why = "le moteur ne démarre pas sur la carte"
            else:
                warm, _ = self._ask("gpu_warm", small, WARM_PROMPT, 8, LIMIT_ASK_S)
                if warm is None:
                    why = "pas de réponse"
                else:
                    times = []
                    for _ in range(2):
                        a, s = self._ask("gpu_read", img, PROMPT, 80, LIMIT_ASK_S)
                        if a is None:
                            break
                        gpu_ans = a
                        times.append(s)
                    with self.lock:  # the step is the two readings together
                        self.finished["gpu_read"] = sum(times) or self.finished.get("gpu_read", 0)
                    if len(times) < 2:
                        why = "pas de réponse"
                    elif not good(gpu_ans):
                        why = "réponse fausse sur la carte"
                    else:
                        gpu_s = min(times)
                self._begin("gpu_vram")
                tight = self._vram_tight(g, before, res) if not why else ""
                self._end("gpu_vram")
                if self.stop:
                    raise Stopped()
                if tight:
                    why, gpu_s = tight, None
            self._close()
            res["gpu_s"], res["gpu_answer"] = (round(gpu_s, 2) if gpu_s else None), gpu_ans[:200]
            if gpu_s is None:
                res.update(choice="cpu", why=why or "carte non utilisable")
                self._drop("cpu_load", "cpu_warm", "cpu_read")
                return self._stamp(res)
        # the processor (only reached with a card to compare)
        if self._start_engine("cpu_load", None) is None:
            res.update(choice="gpu", gpu_id=self.card["id"], gpu_ok=True, why="le moteur ne démarre pas sur le processeur")
            return self._stamp(res)
        limit = gpu_s / GPU_WINS * CPU_STOP
        if os.environ.get("SCAN_OPTIM_FULL"):  # support: measure the processor to the end (it is not stopped)
            limit = LIMIT_ASK_S * 2
        with self.lock:  # the time left now knows the processor will be stopped at this limit
            self.est["cpu_read"] = min(self.est["cpu_read"], limit + 1)
        self._ask("cpu_warm", small, WARM_PROMPT, 8, LIMIT_ASK_S * 2)
        a, s = self._ask("cpu_read", img, PROMPT, 80, limit)
        self._close()
        res["gpu_ok"] = True
        if a is None:  # stopped: slower than the card
            res.update(cpu_s=f">{s:.1f}", choice="gpu", gpu_id=self.card["id"], why="carte plus rapide (processeur arrêté)")
        else:
            res.update(cpu_s=round(s, 2), cpu_answer=a[:200], same_answer=round(similar(a, gpu_ans), 2))
            if gpu_s < s * GPU_WINS:
                res.update(choice="gpu", gpu_id=self.card["id"], why="carte plus rapide")
            else:
                res.update(choice="cpu", why="processeur aussi rapide ou plus")
        return self._stamp(res)

    def _vram_tight(self, g, before, res):
        """Empty text when the card keeps enough video memory with the engine on it, else why not. Windows'
        counters give the engine's own memory on the card and what spilled into the PC's memory (a card too small
        does that, then real pages are slow). Without the counters: the free memory llama reports."""
        now = self.counters_fn()
        pid = getattr(getattr(self.reader, "proc", None), "pid", None)
        if now and pid in now.get("pids", {}):
            ded, shared = now["pids"][pid]
            grew = {k: v - before.get("adapters", {}).get(k, 0) for k, v in now.get("adapters", {}).items()}
            luid = max(grew, key=grew.get) if grew else None
            used = now["adapters"].get(luid, ded) if luid else ded
            free = g["total_gb"] - used
            res.update(vram_engine_gb=round(ded, 2), vram_spill_gb=round(shared, 2), vram_free_after_gb=round(free, 2))
            if shared > SPILL_GB:
                return "mémoire de la carte trop juste (débordement)"
            return "mémoire de la carte trop juste" if free < VRAM_LEFT_GB else ""
        after = next((c for c in self.gpus_fn() if c["id"] == g["id"]), None)
        if after is not None:
            res["vram_free_after_gb"] = round(after["free_gb"], 2)
            if after["free_gb"] < VRAM_LEFT_GB:
                return "mémoire de la carte trop juste"
        return ""

    def _stamp(self, res):
        res["seconds"] = round(time.perf_counter() - self.t0, 1)
        res["date"] = datetime.datetime.now().isoformat(timespec="seconds")
        return res


def on_battery():
    """True: a laptop running on its battery (Windows slows the PC down then). False: charger plugged or desktop PC.
    SCAN_FAKE_BATTERY=1/0 pretends (tests)."""
    if os.environ.get("SCAN_FAKE_BATTERY") is not None:
        return os.environ["SCAN_FAKE_BATTERY"] == "1"
    try:
        import psutil

        b = psutil.sensors_battery()
        return bool(b) and b.power_plugged is False
    except Exception:  # noqa: BLE001
        return False


def nice_left(secs: float) -> str:
    """« environ 45 secondes » / « environ 2 min 10 s » for the window."""
    secs = max(1, int(round(secs)))
    if secs < 60:
        return f"environ {max(5, int(round(secs / 5.0)) * 5)} secondes"
    m, s = divmod(int(round(secs / 10.0)) * 10, 60)
    return f"environ {m} min" + (f" {s:02d} s" if s else "")


if __name__ == "__main__":  # python optimise.py : run the test here, no window (support)
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO)
    todo = what_to_do()
    if "--force" in sys.argv and todo is None:
        hw = hardware.detect()
        v = hardware.choose(hw, force={})["variant"]
        todo = {"variant": v, "cards": candidates(v, hw), "hw": hw}
    if todo is None:
        print("déjà fait :", json.dumps(saved(), ensure_ascii=False, indent=1))
    elif not todo["cards"]:
        save_cpu_only(todo)
        print(json.dumps(saved(), ensure_ascii=False, indent=1))
    else:
        o = Optimiser(todo)
        o.start()
        while not o.done:
            p, left = o.progress()
            print(f"{p:5.1f} %  reste {nice_left(left)}", flush=True)
            time.sleep(2)
        print(json.dumps(o.result, ensure_ascii=False, indent=1))
