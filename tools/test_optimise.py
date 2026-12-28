"""Owner 2026-11-22: first-open « Optimisation » (graphics card or processor, the faster one). No AI: a fake engine.
Run: QT_QPA_PLATFORM=offscreen:configfile=tools/offscreen_1080.json .venv/Scripts/python.exe tools/test_optimise.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="optim_"))
os.environ.update(SCAN_OPTIM_FILE=str(tmp / "optimisation.json"), SCAN_FAKE_CPU="Fake CPU 8 cores",
                  SCAN_VARIANT="lfm3vl", SCAN_FAKE_BATTERY="0", SCAN_FAKE_RAM_GB="16")
os.environ.pop("SCAN_GPU", None)
os.environ.pop("SCAN_NO_OPTIM", None)  # a test runner may set it: this test checks the feature itself
os.environ.pop("SCAN_SHOT", None)
import hardware  # noqa: E402
import optimise  # noqa: E402

fails = 0
RIGHT = "FACTURE N° 2026-0413 Date : 12/03/2026 Client : SOCIETE ATLAS Total TTC : 1 254,600 DT"


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


class Proc:
    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def wait(self, t=None):
        return 0


CONF = {}
STARTED = []


class FakeReader:
    """CONF["gpu"|"cpu"] = {"load": s or "fail", "warm": s, "read": s, "answer": text}"""

    def __init__(self, variant, gpu=None):
        self.where = "gpu" if gpu else "cpu"
        self.c = CONF[self.where]
        self.proc = Proc()
        self.closed = False
        STARTED.append(self.where)
        if self.c.get("load") == "fail":
            raise RuntimeError("le moteur s'est arrêté (code 1)")
        self._sleep(self.c.get("load", 0.05))
        self.load_seconds = self.c.get("load", 0.05)

    def _sleep(self, s):
        end = time.perf_counter() + s
        while time.perf_counter() < end:
            if self.closed:
                raise ConnectionError("closed")
            time.sleep(0.01)

    def _ask(self, image, prompt, tokens, side):
        self._sleep(self.c.get("warm", 0.05) if tokens < 20 else self.c.get("read", 0.1))
        return "FACTURE" if tokens < 20 else self.c.get("answer", RIGHT)

    def close(self):
        self.closed = True
        self.proc.code = 0


def card(name="NVIDIA GeForce RTX 3050", free=3.5, integrated=False, gid="Vulkan0"):
    return {"id": gid, "name": name, "total_gb": 4.0, "free_gb": free, "integrated": integrated}


def hw(*cards):
    return {"threads": 8, "engine_threads": 6, "ram_gb": 16.0, "installed_gb": 16.0, "ram_free_gb": 8.0, "gpus": list(cards)}


def run(gpu, cpu, cards=None, vram_after=2.0, stop_after=None, counters=None):
    CONF.clear()
    CONF.update(gpu=gpu, cpu=cpu)
    STARTED.clear()
    h = hw(*(cards or [card()]))
    todo = {"variant": "lfm3vl", "cards": optimise.candidates("lfm3vl", h), "hw": h}
    o = optimise.Optimiser(todo, reader_cls=FakeReader,
                           gpus_fn=lambda: [dict(c, free_gb=vram_after) for c in h["gpus"]],
                           counters_fn=counters or (lambda: {}))
    seen = []
    o.start()
    t = time.perf_counter()
    while not o.done:
        seen.append(o.progress())
        if stop_after and time.perf_counter() - t > stop_after:
            o.stop = True
        time.sleep(0.02)
    o.thread.join(5)
    seen.append(o.progress())
    return o, seen, time.perf_counter() - t


def clear():
    hardware.OPTIM_FILE.unlink(missing_ok=True)


# ---------------- the decision
clear()
o, seen, secs = run({"read": 0.1}, {"read": 2.0})
r = o.result
check("card fast, processor slow -> card", r and r["choice"] == "gpu" and r["gpu_id"] == "Vulkan0", r)
check("processor stopped as soon as it is slower (no waiting 2 s)", str(r["cpu_s"]).startswith(">")
      and float(r["cpu_s"][1:]) < 0.3 and secs < 1.5,
      (r["cpu_s"], secs))
check("result saved", optimise.saved() and optimise.saved()["choice"] == "gpu")
check("both engines closed", o.reader is None)
check("the bar only goes up and ends at 100 %", all(b[0] >= a[0] for a, b in zip(seen, seen[1:])) and seen[-1] == (100.0, 0.0))
check("time left goes down", seen[1][1] >= seen[-2][1], (seen[1], seen[-2]))

o, *_ = run({"read": 0.3}, {"read": 0.1})
check("card slower than processor -> processor", o.result["choice"] == "cpu" and o.result["gpu_id"] is None, o.result)
o, *_ = run({"read": 0.19}, {"read": 0.2})
check("card only 5 % faster -> processor (needs 10 %)", o.result["choice"] == "cpu", o.result)
o, *_ = run({"read": 0.1}, {"read": 0.2})
check("card twice faster, processor measured fully -> card", o.result["choice"] == "gpu", o.result)
o, *_ = run({"load": "fail"}, {"read": 0.1})
check("card engine does not start -> processor", o.result["choice"] == "cpu" and "démarre" in o.result["why"], o.result)
check("... and no processor test needed", STARTED == ["gpu"], STARTED)
o, *_ = run({"read": 0.05, "answer": "#### ### ##"}, {"read": 0.5})
check("card gives a wrong answer -> processor", o.result["choice"] == "cpu" and "fausse" in o.result["why"], o.result)
o, *_ = run({"read": 0.05}, {"read": 0.5}, vram_after=0.05)
check("card memory too tight after reading -> processor", o.result["choice"] == "cpu" and "mémoire" in o.result["why"],
      o.result)
PIDS = iter(range(1000, 2000))
Proc.__init__ = lambda self: (setattr(self, "code", None), setattr(self, "pid", next(PIDS)))[0]


def counters(engine_ded, engine_shared, base=0.4):
    """Windows' counters: before the engine (only Windows' 0.4 Go), then with the last engine started."""
    calls = []

    def fn():
        calls.append(1)
        if len(calls) == 1:
            return {"adapters": {"L1": base, "L0": 0.0}, "pids": {}}
        return {"adapters": {"L1": base + engine_ded, "L0": 0.0}, "pids": {LAST_PID[0]: (engine_ded, engine_shared)}}
    return fn


LAST_PID = [0]
_init = FakeReader.__init__


def _track(self, variant, gpu=None):
    _init(self, variant, gpu)
    LAST_PID[0] = self.proc.pid


FakeReader.__init__ = _track
o, *_ = run({"read": 0.05}, {"read": 0.5}, counters=counters(1.5, 0.04))
check("Windows counters: engine 1.5 Go on a 4 Go card -> card kept", o.result["choice"] == "gpu"
      and o.result["vram_engine_gb"] == 1.5 and o.result["vram_free_after_gb"] == 2.1, o.result)
o, *_ = run({"read": 0.05}, {"read": 0.5}, counters=counters(1.0, 0.8))
check("Windows counters: engine spilled into PC memory -> processor", o.result["choice"] == "cpu"
      and "débordement" in o.result["why"], o.result)
o, *_ = run({"read": 0.05}, {"read": 0.5}, counters=counters(3.5, 0.0, base=0.45))
check("Windows counters: card full with the engine -> processor", o.result["choice"] == "cpu", o.result)
old = optimise.LIMIT_ASK_S
optimise.LIMIT_ASK_S = 0.3
o, *_ = run({"read": 5}, {"read": 0.1})
optimise.LIMIT_ASK_S = old
check("card hangs -> stopped, processor", o.result["choice"] == "cpu" and o.result["gpu_s"] is None, o.result)
o, *_ = run({"read": 0.05}, {"load": "fail"})
check("processor engine does not start but card works -> card", o.result["choice"] == "gpu", o.result)

clear()
o, seen, secs = run({"load": 1.0}, {"read": 0.1}, stop_after=0.2)
check("window closed during the test -> nothing saved, engine closed",
      o.result is None and optimise.saved() is None and o.reader is None and secs < 3, (o.result, secs))

# ---------------- when to measure
clear()
os.environ.pop("SCAN_VARIANT")
os.environ["SCAN_VARIANT"] = "lfm3vl"
t = optimise.what_to_do(hw())
check("no graphics card -> nothing to measure on a card", t and t["cards"] == [], t)
t = optimise.what_to_do(hw(card("Intel(R) UHD Graphics 620", 3.0, True)))
check("integrated graphics only -> not tested", t["cards"] == [])
t = optimise.what_to_do(hw(card("NVIDIA GeForce GT 710", 1.5)))
check("card with too little memory (1.5 Go for 2 Go) -> not tested", t["cards"] == [])
t = optimise.what_to_do(hw(card("Intel UHD", 3, True), card("AMD Radeon RX 6500 XT", 3.6, gid="Vulkan1")))
check("dedicated AMD card beside integrated -> tested", [c["id"] for c in t["cards"]] == ["Vulkan1"], t["cards"])
optimise.save_cpu_only(optimise.what_to_do(hw()))
check("no card: saved as processor at once", optimise.saved()["choice"] == "cpu")
check("... then never again", optimise.what_to_do(hw()) is None)
check("a new graphics card -> measured again", optimise.what_to_do(hw(card())) is not None)
o, *_ = run({"read": 0.1}, {"read": 2.0})
check("after the test with this card -> never again", optimise.what_to_do(hw(card())) is None)
check("card busy at an open (not enough free memory now) -> no new test", optimise.what_to_do(hw(card(free=0.5))) is None)
os.environ["SCAN_FAKE_CPU"] = "Other CPU"
check("another processor (disk moved to a new PC) -> measured again", optimise.what_to_do(hw(card())) is not None)
os.environ["SCAN_FAKE_CPU"] = "Fake CPU 8 cores"
os.environ["SCAN_GPU"] = "0"
check("support forced a choice (moteur.json / SCAN_GPU) -> no test", optimise.what_to_do(hw(card())) is None)
os.environ.pop("SCAN_GPU")

# ---------------- hardware.choose follows the measure
o, *_ = run({"read": 0.3}, {"read": 0.1})  # processor won
p = hardware.choose(hw(card(free=7)))
check("measure says processor -> big card not used", p["variant"] == "lfm3vl" and p["gpu"] is None, p)
o, *_ = run({"read": 0.1}, {"read": 2.0})  # card won
p = hardware.choose(hw(card(free=7)))
check("measure says card -> card used", p["gpu"] == "Vulkan0", p)
p = hardware.choose(hw(card(free=1.0)))
check("measure says card but its memory is full now -> processor", p["gpu"] is None, p)
os.environ["SCAN_GPU"] = "0"
p = hardware.choose(hw(card(free=7)))
check("support forcing still wins over the measure", p["gpu"] is None, p)
os.environ.pop("SCAN_GPU")

# ---------------- small parts
check("answer check: right", optimise.good(RIGHT))
check("answer check: wrong number", not optimise.good(RIGHT.replace("0413", "0418")))
check("answer check: empty", not optimise.good(""))
img = optimise.test_image()
check("drawn test invoice", img.size == (1000, 330) and img.convert("L").getextrema()[0] < 50)
check("time text", optimise.nice_left(12) == "environ 10 secondes" and optimise.nice_left(131) == "environ 2 min 10 s"
      and optimise.nice_left(60) == "environ 1 min", [optimise.nice_left(x) for x in (12, 131, 60)])

# ---------------- the window
from PySide6.QtWidgets import QApplication  # noqa: E402

import factures_app as fa  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
app.setStyleSheet(fa.QSS)
CONF.clear()
CONF.update(gpu={"load": 0.3, "read": 0.3}, cpu={"load": 0.2, "read": 2.0})
h = hw(card())
os.environ["SCAN_FAKE_BATTERY"] = "1"
todo = {"variant": "lfm3vl", "cards": optimise.candidates("lfm3vl", h), "hw": h}
opt = optimise.Optimiser(todo, reader_cls=FakeReader, gpus_fn=lambda: h["gpus"])
clear()
d = fa.OptimiseDialog(todo, optimiser=opt)
d.show()
app.processEvents()
check("laptop on battery: asked to plug the charger first", d.stack.currentIndex() == 0 and "chargeur" in d.plug.text()
      and opt.thread is None)
os.environ["SCAN_FAKE_BATTERY"] = "0"
t = time.perf_counter()
texts, values, onces = set(), [], set()
while d.isVisible() and time.perf_counter() - t < 10:
    app.processEvents()
    if d.stack.currentIndex() == 1:
        texts.add(d.left.text())
        onces.add(d.once.text())
        values.append(d.bar.value())
    time.sleep(0.03)
check("charger plugged: starts by itself", opt.todo.get("battery") == "secteur" and optimise.saved() is not None)
check("bar went up to 100 %", values and values[-1] == 100 and all(b >= a for a, b in zip(values, values[1:])), values[-5:])
check("time left and end hour shown", any("Fin estimée : environ" in x and "vers" in x for x in texts), texts)
check("window closed by itself at the end", not d.isVisible())
words = " ".join(texts | onces | {d.title.text(), d.text.text(), d.plug.text()}).lower()
check("never says graphics card / processor / GPU / CPU",
      not any(w in words for w in ("carte", "processeur", "gpu", "cpu", "graphique")), words)
check("says it happens only at the first open", any("une seule fois, à la première ouverture" in x for x in onces), onces)
d.close()

# closing the window in the middle: nothing saved
clear()
CONF.update(gpu={"load": 2.0})
opt = optimise.Optimiser(todo, reader_cls=FakeReader, gpus_fn=lambda: h["gpus"])
d = fa.OptimiseDialog(todo, optimiser=opt)
d.show()
for _ in range(10):
    app.processEvents()
    time.sleep(0.03)
d.close()
check("window closed in the middle: nothing saved, test again next open", optimise.saved() is None and opt.done)

# optimise_first_open: no window when there is nothing to measure
clear()
real_detect = hardware.detect
hardware.detect = lambda: hw()
check("first open, no card: processor saved, no window", fa.optimise_first_open() == "cpu" and optimise.saved()["choice"] == "cpu")
check("second open: nothing", fa.optimise_first_open() is None)
clear()
hardware.detect = lambda: hw(card())
os.environ["SCAN_FAKE_RAM_GB"] = "2"  # 1 Go free < 2 Go the engine needs
check("not enough free memory now: later, nothing saved", fa.optimise_first_open() == "later" and optimise.saved() is None)
os.environ["SCAN_FAKE_RAM_GB"] = "16"
os.environ["SCAN_SHOT"] = "1"
check("screenshots / tests: never", fa.optimise_first_open() is None)
os.environ.pop("SCAN_SHOT")
hardware.detect = real_detect

print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"))
sys.stdout.flush()
os._exit(1 if fails else 0)  # no Qt teardown crash at exit (finished threads of the fake engine)
