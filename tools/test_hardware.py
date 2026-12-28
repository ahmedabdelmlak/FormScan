"""Which engine FormScan picks on different PCs (simulated hardware), and the real start on this PC.
Run: python tools/test_hardware.py          (add --real to also start the engine of this PC, ~10 s)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import hardware as hw  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail)


def pc(ram, threads=8, cards=(), installed=None):
    return {"installed_gb": ram if installed is None else installed, "threads": threads, "engine_threads": max(1, int(threads * 0.8)), "ram_gb": ram, "ram_free_gb": ram / 2,
            "gpus": [{"id": f"Vulkan{i}", "name": n, "total_gb": t, "free_gb": f, "integrated": bool(hw.INTEGRATED.search(n))}
                     for i, (n, t, f) in enumerate(cards)]}


rtx = ("NVIDIA GeForce RTX 5060", 8.3, 7.5)
have4 = hw.on_disk("qwen35_4b")
# ---- 4B rule: more than 7.5 Go installed
c = hw.choose(pc(16, 12, [rtx]), {})
check("16 Go + RTX : 4B sur la carte" if have4 else "16 Go + RTX, 4B absent : 2B sur la carte",
      c["variant"] == ("qwen35_4b" if have4 else "qwen35") and c["gpu"] == "Vulkan0", c)
c = hw.choose(pc(8, 4, installed=8.0), {})
check("PC 8 Go sans carte : 4B sur le processeur" if have4 else "PC 8 Go, 4B absent : 2B",
      c["variant"] == ("qwen35_4b" if have4 else "qwen35") and c["gpu"] is None, c)
c = hw.choose(pc(7.5, 4, installed=7.5), {})
check("PC 7.5 Go pile : pas de 4B (il faut PLUS de 7.5)", c["variant"] == "qwen35", c)
c = hw.choose(pc(6, 4, installed=6.0), {})
check("PC 6 Go : pas de 4B", c["variant"] != "qwen35_4b", c)
c = hw.choose(pc(16, 12, [("NVIDIA GeForce GTX 1650", 4.0, 3.9)]), {})
check("16 Go + carte 4 Go (trop petite pour le 4B) : 4B sur le processeur" if have4 else "carte 4 Go : 2B sur la carte",
      (c["variant"], c["gpu"]) == (("qwen35_4b", None) if have4 else ("qwen35", "Vulkan0")), c)
# ---- the 2B rules (PCs of 7.5 Go or less, or 4B not installed)
NO4 = {"installed": 7.0}
c = hw.choose(pc(16, 12, [rtx], **NO4), {})
check("RTX 8 Go : 2B sur la carte graphique", c["variant"] == "qwen35" and c["gpu"] == "Vulkan0", c)
c = hw.choose(pc(16, 12, [("AMD Radeon RX 6600", 8.0, 7.0)], **NO4), {})
check("AMD Radeon 8 Go : carte graphique aussi (Vulkan)", c["gpu"] == "Vulkan0", c)
c = hw.choose(pc(16, 12, [("NVIDIA GeForce GTX 1050", 2.0, 1.6)], **NO4), {})
check("carte de 2 Go : trop petite pour le 2B -> 2B sur le processeur", c["variant"] == "qwen35" and c["gpu"] is None, c)
c = hw.choose(pc(16, 8, [("Intel(R) UHD Graphics 620", 8.0, 7.0)], **NO4), {})
check("graphique intégré Intel : pas utilisé (processeur)", c["gpu"] is None and c["variant"] == "qwen35", c)
c = hw.choose(pc(16, 8, [("AMD Radeon(TM) Graphics", 4.0, 3.9)]), {})
check("graphique intégré AMD : pas utilisé", c["gpu"] is None, c)
c = hw.choose(pc(16, 8, [("Intel(R) UHD Graphics 620", 8.0, 7.0), rtx], **NO4), {})
check("intégré + vraie carte : la vraie carte", c["gpu"] == "Vulkan1", c)
c = hw.choose(pc(8, 4, **NO4), {})
check("PC 7 Go sans carte : 2B sur le processeur", c["variant"] == "qwen35" and c["gpu"] is None, c)
c = hw.choose(pc(4, 4), {})
have08 = hw.on_disk("qwen35_08b")
check("PC 4 Go : mode rapide 0.8B" if have08 else "PC 4 Go, 0.8B absent : 2B quand même",
      c["variant"] == ("qwen35_08b" if have08 else "qwen35"), c)
c = hw.choose(pc(16, 12, [rtx]), {"gpu": False})
check("réglage gpu=false : processeur même avec une carte", c["gpu"] is None, c)
c = hw.choose(pc(16, 12, [rtx]), {"variant": "qwen35_4b"})
check("réglage 4B : 4B sur la carte (s'il est installé)", (c["variant"] == "qwen35_4b" and c["gpu"] == "Vulkan0")
      or not hw.on_disk("qwen35_4b"), c)
c = hw.choose(pc(16, 12, [rtx], **NO4), {"variant": "pas_un_modele"})
check("réglage inconnu : ignoré", c["variant"] == "qwen35", c)
check("le texte dit pourquoi", "carte graphique" in hw.choose(pc(16, 12, [rtx], **NO4), {})["why"])

# a graphics engine that does not start: the processor takes over
real = hw.LlamaReader


class Fake:
    MODELS = real.MODELS

    def __init__(self, variant, gpu=None, **k):
        if gpu:
            raise RuntimeError("pilote trop ancien")
        self.variant, self.gpu = variant, gpu


hw.LlamaReader = Fake
r, plan = hw.start_reader(hw.choose(pc(16, 12, [rtx]), {}))
hw.LlamaReader = real
check("la carte graphique échoue : lecture sur le processeur", r.gpu is None and plan["gpu"] is None
      and "processeur" in plan["label"], plan)

if "--real" in sys.argv:
    import time

    t = time.perf_counter()
    h = hw.detect()
    print(f"    détection : {time.perf_counter() - t:.2f} s · {h['gpus']}")
    plan = hw.choose(h)
    print("    choix :", plan["label"], "—", plan["why"])
    r, plan = hw.start_reader(plan)
    from PIL import Image

    import auto_layout as al

    t = time.perf_counter()
    p = al.propose(r, Image.open(ROOT / "demo/variety/facture_client_droite_A.png").convert("RGB"), False, None)
    secs = time.perf_counter() - t
    r.close()
    check(f"vrai démarrage sur ce PC ({plan['label']}) et une facture lue en {secs:.0f} s", len(p["fields"]) >= 3, p["fields"])

print(f"\néchecs: {fails}")
sys.exit(1 if fails else 0)
