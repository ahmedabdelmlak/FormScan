"""What this PC can run, and which reading engine FormScan starts on it.

detect(): processor threads, RAM, and the graphics cards the GPU engine (llama.cpp Vulkan: NVIDIA, AMD, Intel) can use,
          with their free video memory. About 0.3 s.
choose(): the model (Qwen3.5 0.8B / 2B / 4B) and where it runs (graphics card or processor).

Rules (measured 2026-11-17 on 4 test documents: 2B = 38/38, 4B = 37/38, 0.8B = 35/38; engine RAM 4.1 / 6.5 / 2.3 GB):
  0. 4B installed and MORE than 7.5 GB installed in the PC  -> 4B (owner rule 2026-11-17: 4B reads a whole page in one
     go best, 22/22 lines on the dense invoice): on the graphics card if it has the video memory, else the processor
  1. a dedicated graphics card with enough free video memory -> 2B on the graphics card (same answers, much faster)
  2. else enough RAM (8 GB PC)                                 -> 2B on the processor (80 % of its threads)
  3. else (small PC)                                            -> 0.8B on the processor (fast mode, a bit less exact)
  data/moteur.json or SCAN_VARIANT / SCAN_GPU can force any choice.
A model missing on disk is skipped. If the graphics engine does not start, FormScan starts on the processor.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from engine import ENGINE_DIR, LlamaReader, default_threads

GPU_DIR = ENGINE_DIR / "llama_gpu"
# what the first-open speed test found on this PC (optimise.py): {"variant", "choice": "gpu"|"cpu", "gpu_id", ...}
OPTIM_FILE = Path(os.environ.get("SCAN_OPTIM_FILE") or
                  Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FormScan" / "optimisation.json")
# what each model needs: video memory to run fully on the graphics card, RAM on the processor (GB, measured + margin)
# "name": shown to the user — no model name and no size (owner 2026-11-21 hidden model, 2026-11-22 « no 2B »)
NEEDS = {
    "qwen35_08b": {"vram": 1.8, "ram": 3.0, "name": "Modèle IA rapide"},
    "qwen35":     {"vram": 3.8, "ram": 6.5, "name": "Modèle IA précis"},
    "qwen35_4b":  {"vram": 5.2, "ram": 7.5, "name": "Modèle IA"},
    "lfm3vl":     {"vram": 2.0, "ram": 3.5, "name": "Modèle IA"},  # edition F (2026-11-19): engine 1.4-1.8 GB measured
}
INTEGRATED = re.compile(r"\b(UHD|HD Graphics|Iris|Radeon\(TM\) Graphics|Radeon Graphics|Vega \d+ Graphics|llvmpipe|"
                        r"Microsoft Basic|SwiftShader)\b", re.I)


# The 2B engine takes about 4 Go of memory (measured 4.1 Go at most): a PC needs more than 5.5 Go INSTALLED
# (the number on the PC's sticker: 6, 8, 16 Go...), so a 6 Go PC runs and a 4 Go PC does not.
MIN_RAM_GB = 5.5
# 4B: only on a PC with MORE than 7.5 Go installed (engine 6.5 Go measured on the processor)
MIN_4B_GB = 7.5
# LFM3-VL 2B (edition F): engine 1.4-1.8 Go measured, so a 4 Go PC runs it (owner: client PCs are 4 or 8 Go)
MIN_LFM_GB = 3.5


def installed_gb():
    """Memory installed in the PC (Go, like the sticker says: 16 Go PC -> 16.0). Windows itself keeps a bit of it, so
    "usable" is a little lower. SCAN_FAKE_RAM_GB pretends another number (tests)."""
    if os.environ.get("SCAN_FAKE_RAM_GB"):
        return float(os.environ["SCAN_FAKE_RAM_GB"])
    try:
        import ctypes

        kb = ctypes.c_ulonglong(0)
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)) and kb.value:
            return kb.value / 1024 ** 2
    except Exception:
        pass
    return ram_gb()[0] * 1e9 / 1024 ** 3


def ram_gb():
    """(total, free) GB. SCAN_FAKE_RAM_GB pretends another total (tests)."""
    if os.environ.get("SCAN_FAKE_RAM_GB"):
        t = float(os.environ["SCAN_FAKE_RAM_GB"])
        return t, t / 2
    try:
        import psutil

        vm = psutil.virtual_memory()
        return vm.total / 1e9, vm.available / 1e9
    except Exception:
        return 8.0, 4.0


# memory the engine takes once started (GB, measured 2026-11-17 on this dev PC): (on the processor, on a graphics card)
# 4B with the lean server (engine.py, -np 1 --cache-ram 0 --ctx-checkpoints 1): free memory dropped 5.5 GB, not 6.5
ENGINE_GB = {"qwen35_08b": (2.3, 2.1), "qwen35": (4.1, 3.6), "qwen35_4b": (4.7, 4.2),  # 4B: lean server + Q8 image part
             "lfm3vl": (2.0, 1.6)}  # LFM3-VL 2B: 1.4-1.8 GB measured on the 64-document test (2026-11-19) + margin
SMALLER = {"qwen35_4b": ["qwen35", "qwen35_08b"], "qwen35": ["qwen35_08b"], "qwen35_08b": [], "lfm3vl": []}
SYSTEM = {"system", "registry", "memory compression", "secure system", "idle", "svchost", "csrss", "wininit", "winlogon",
          "services", "lsass", "smss", "dwm", "fontdrvhost", "searchindexer", "msmpeng", "llama-server", "python",
          "pythonw", "formscan", "searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost",
          "runtimebroker", "sihost", "ctfmon", "spoolsv", "audiodg", "wmiprvse", "nissrv", "securityhealthservice",
          "memcompression", "explorer", "conhost", "dllhost", "taskhostw", "widgets", "phoneexperiencehost"}
NICE = {"chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox", "opera": "Opera", "brave": "Brave",
        "excel": "Excel", "winword": "Word", "powerpnt": "PowerPoint", "outlook": "Outlook", "olk": "Outlook",
        "ms-teams": "Teams", "teams": "Teams", "whatsapp": "WhatsApp", "skype": "Skype", "zoom": "Zoom",
        "acrord32": "Adobe Reader", "acrobat": "Adobe Acrobat", "code": "VS Code",
        "spotify": "Spotify", "discord": "Discord", "photoshop": "Photoshop", "anydesk": "AnyDesk",
        "teamviewer": "TeamViewer", "onedrive": "OneDrive"}


def engine_gb(plan) -> float:
    """Memory the engine of this plan will take."""
    cpu, gpu = ENGINE_GB.get(plan["variant"], (4.1, 3.6))
    return gpu if plan.get("gpu") else cpu


def free_gb() -> float:
    """Memory free right now (GB): what Windows can give without pushing other programs to the disk."""
    return ram_gb()[1]


def big_programs(n=5, min_gb=0.15):
    """The open programs that take the most memory, [(name, GB)] biggest first (Windows' own processes left out).
    SCAN_FAKE_PROGRAMS='Google Chrome:1.8,Excel:0.6' pretends (tests)."""
    if os.environ.get("SCAN_FAKE_PROGRAMS") is not None:
        out = []
        for part in filter(None, os.environ["SCAN_FAKE_PROGRAMS"].split(",")):
            name, gb = part.rsplit(":", 1)
            out.append((name, float(gb)))
        return out[:n]
    try:
        import psutil
    except Exception:
        return []
    me = os.getpid()
    sizes = {}
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower().removesuffix(".exe")
            if p.info["pid"] in (0, 4, me) or name in SYSTEM or not p.info["memory_info"]:
                continue
            sizes[name] = sizes.get(name, 0) + p.info["memory_info"].rss / 1e9
        except Exception:
            continue
    big = sorted(((NICE.get(k, k[:1].upper() + k[1:]), v) for k, v in sizes.items() if v >= min_gb), key=lambda x: -x[1])
    return big[:n]


def lighter(plan, free):
    """A smaller model on disk for this plan: the biggest that fits in the free memory, else the smallest. None: none."""
    have = [v for v in SMALLER.get(plan["variant"], []) if on_disk(v)]
    if not have:
        return None
    fit = [v for v in have if ENGINE_GB[v][0] <= free]
    v = fit[0] if fit else have[-1]
    return pack(v, None, f"mémoire libre insuffisante pour {NEEDS[plan['variant']]['name']} : modèle plus léger")


def gpu_memory_counters():
    """Video memory in use, from Windows' own counters (every brand of card, any Windows language, no extra
    program): {"adapters": {luid: dedicated GB used}, "pids": {pid: (dedicated GB, shared GB)}}. {} if unavailable.
    llama-server --list-devices does not see what other programs use, so its « free » stays the same (2026-11-22)."""
    try:
        import ctypes
        from ctypes import wintypes

        pdh = ctypes.WinDLL("pdh.dll")

        class FMT(ctypes.Structure):
            _fields_ = [("CStatus", wintypes.DWORD), ("pad", wintypes.DWORD), ("doubleValue", ctypes.c_double)]

        class ITEM(ctypes.Structure):
            _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", FMT)]

        def read(path):
            q, c = ctypes.c_void_p(), ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, None, ctypes.byref(q)):
                return {}
            try:
                if pdh.PdhAddEnglishCounterW(q, path, None, ctypes.byref(c)) or pdh.PdhCollectQueryData(q):
                    return {}
                size, n = wintypes.DWORD(0), wintypes.DWORD(0)
                pdh.PdhGetFormattedCounterArrayW(c, 0x200, ctypes.byref(size), ctypes.byref(n), None)
                buf = (ctypes.c_byte * size.value)()
                if pdh.PdhGetFormattedCounterArrayW(c, 0x200, ctypes.byref(size), ctypes.byref(n), buf):
                    return {}
                items = ctypes.cast(buf, ctypes.POINTER(ITEM))
                return {items[i].szName: items[i].FmtValue.doubleValue / 1e9 for i in range(n.value)}  # GB like llama
            finally:
                pdh.PdhCloseQuery(q)

        out = {"adapters": {}, "pids": {}}
        for name, gb in read(r"\GPU Adapter Memory(*)\Dedicated Usage").items():
            luid = "_".join(name.split("_")[1:4])
            out["adapters"][luid] = out["adapters"].get(luid, 0) + gb
        shared = {}
        for name, gb in read(r"\GPU Process Memory(*)\Shared Usage").items():
            pid = int(name.split("_")[1]) if name.startswith("pid_") else 0
            shared[pid] = shared.get(pid, 0) + gb
        for name, gb in read(r"\GPU Process Memory(*)\Dedicated Usage").items():
            pid = int(name.split("_")[1]) if name.startswith("pid_") else 0
            d, _ = out["pids"].get(pid, (0, 0))
            out["pids"][pid] = (d + gb, shared.get(pid, 0))
        return out if out["adapters"] or out["pids"] else {}
    except Exception:
        return {}


def gpus(timeout=15):
    """[{"id": "Vulkan0", "name", "total_gb", "free_gb", "integrated"}] the GPU engine can use. [] without it."""
    exe = GPU_DIR / "llama-server.exe"
    if not exe.exists():
        return []
    try:
        out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=timeout,
                             cwd=str(GPU_DIR), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                             encoding="utf-8", errors="replace")
        text = out.stdout + out.stderr
    except Exception:
        return []
    found = []
    for m in re.finditer(r"^\s*(\w+\d+):\s*(.+?)\s*\((\d+)\s*MiB,\s*(\d+)\s*MiB free\)", text, re.M):
        name = m.group(2)
        found.append({"id": m.group(1), "name": name, "total_gb": int(m.group(3)) * 1.048576 / 1000,
                      "free_gb": int(m.group(4)) * 1.048576 / 1000, "integrated": bool(INTEGRATED.search(name))})
    # llama's « free » does not count what other programs hold on the card (a game, a browser, another AI tool:
    # simulated 2026-11-22 with 5.25 GB held, llama still said 7.31 free). Windows' counters do: the card's free
    # memory is its size minus the most used adapter (with 2 dedicated cards this is on the safe side).
    if any(not g["integrated"] for g in found):
        used = max(gpu_memory_counters().get("adapters", {}).values(), default=None)
        if used is not None:
            for g in found:
                if not g["integrated"]:
                    g["free_gb"] = max(0.0, min(g["free_gb"], g["total_gb"] - used))
    return found


def _reg(path, name, root=None):
    try:
        import winreg

        with winreg.OpenKey(root or winreg.HKEY_LOCAL_MACHINE, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


def graphics_cards():
    """Names and video memory of the graphics cards, from the Windows registry (instant, every card, even integrated)."""
    out = []
    try:
        import winreg

        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                sub = winreg.EnumKey(k, i)
                if not sub.isdigit():
                    continue
                name = _reg(f"{base}\\{sub}", "DriverDesc")
                mem = _reg(f"{base}\\{sub}", "HardwareInformation.qwMemorySize") or _reg(f"{base}\\{sub}", "HardwareInformation.MemorySize")
                if isinstance(mem, bytes):
                    mem = int.from_bytes(mem[:8], "little")
                if name and "Basic" not in name and name not in [n for n, _ in out]:
                    out.append((name, (mem or 0) / 1024 ** 3))
    except Exception:
        pass
    return out


def pc_specs():
    """[(label, value)] in French, for the user."""
    import platform

    total = installed_gb()
    cpu = (_reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") or platform.processor() or "?").strip()
    try:
        import psutil

        cores = f"{psutil.cpu_count(False)} cœurs, {psutil.cpu_count()} fils"
    except Exception:
        cores = f"{os.cpu_count()} fils"
    win = _reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName") or platform.platform()
    build = _reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuild")
    if build and str(build).isdigit() and int(build) >= 22000:
        win = str(win).replace("Windows 10", "Windows 11")  # Windows 11 still says "Windows 10" in this key
    try:
        disk = shutil.disk_usage(str(ENGINE_DIR)).free / 1e9
        disk_txt = f"{disk:.0f} Go libres"
    except Exception:
        disk_txt = "?"
    cards = graphics_cards()
    specs = [("Mémoire (RAM)", f"{total:.1f} Go installés (il faut {advised_ram_txt()} ou plus)"), ("Processeur", f"{cpu} ({cores})"),
             ("Carte graphique", " ; ".join(f"{n}" + (f" ({m:.0f} Go)" if m >= 0.5 else "") for n, m in cards) or "aucune trouvée"),
             ("Windows", f"{win} ({platform.architecture()[0]})"), ("Disque", disk_txt)]
    return specs


def edition() -> str:
    """Which package this is, from the model shipped with it (owner 2026-11-19: two packages):
    "F" = LFM3-VL 2B only (French invoices and forms: faster, half the memory),
    "A" = Qwen3.5 4B only (Arabic and everything else: best on Arabic and handwriting),
    "" = development folder (several models on disk)."""
    tag = ENGINE_DIR / "models" / "edition.txt"  # written by the build; the shipped catalog carries no model name
    if tag.exists():
        try:
            return tag.read_text(encoding="utf-8").strip()
        except Exception:  # noqa: BLE001
            pass
    lfm, q4 = on_disk("lfm3vl"), on_disk("qwen35_4b")
    return "F" if lfm and not q4 else "A" if q4 and not lfm else ""


def min_ram_gb() -> float:
    """Memory the PC must have INSTALLED: 4B is the only model on disk (the shipped package since 2026-11-18) -> more
    than 7.5 Go (owner rule: 8 Go PCs and up); with 2B or 0.8B on disk -> 5.5 Go."""
    if edition() == "F":
        return MIN_LFM_GB
    return MIN_4B_GB if not (on_disk("qwen35") or on_disk("qwen35_08b")) else MIN_RAM_GB


def advised_ram_txt() -> str:
    m = min_ram_gb()
    return "8 Go" if m >= MIN_4B_GB else "4 Go" if m <= MIN_LFM_GB else "6 Go"


def enough_ram():
    m = min_ram_gb()
    return installed_gb() > m if m >= MIN_4B_GB else installed_gb() >= m


def detect():
    total, free = ram_gb()
    return {"threads": os.cpu_count() or 4, "engine_threads": default_threads(), "ram_gb": round(total, 1),
            "installed_gb": round(installed_gb(), 1),
            "ram_free_gb": round(free, 1), "gpus": gpus()}


def on_disk(variant):
    import engine
    files = engine.catalog().get(variant)  # strict: the exact variant, not the sole-model fallback
    return bool(files) and all((ENGINE_DIR / "models" / f).exists() for f in files)


def settings():
    """data/moteur.json (support / power users): {"variant": "qwen35_4b", "gpu": false} — any key may be left out."""
    out = {}
    for p in (ENGINE_DIR / "data" / "moteur.json", Path(os.environ.get("LOCALAPPDATA", ".")) / "FormScan" / "moteur.json"):
        try:
            out.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    if os.environ.get("SCAN_VARIANT"):
        out["variant"] = os.environ["SCAN_VARIANT"]
    if os.environ.get("SCAN_GPU"):
        out["gpu"] = os.environ["SCAN_GPU"].lower() in ("1", "true", "yes", "oui")
    return out


def measured_choice():
    """The answer of the first-open speed test (optimise.py), or None."""
    try:
        return json.loads(OPTIM_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def choose(hw=None, force=None):
    """{"variant", "gpu": device id or None, "why": sentence for the user, "label": short text for the window}."""
    hw = hw or detect()
    force = settings() if force is None else force
    have = [v for v in ("qwen35", "qwen35_08b", "qwen35_4b") if on_disk(v)] or ["qwen35"]
    cards = sorted((g for g in hw["gpus"] if not g["integrated"]), key=lambda g: -g["free_gb"])
    if force.get("gpu") is True:  # forced: integrated graphics too
        cards = sorted(hw["gpus"], key=lambda g: -g["free_gb"])
    if force.get("gpu") is False:
        cards = []

    measured = measured_choice() if "gpu" not in force else None

    def gpu_for(v):
        if measured and measured.get("variant") == v:  # the first-open speed test decided for this model
            if measured.get("choice") != "gpu":
                return None
            same = [g for g in cards if g["name"] == measured.get("gpu_name")]
            return next((g for g in same + cards if g["free_gb"] >= NEEDS[v]["vram"]), None)
        return next((g for g in cards if g["free_gb"] >= NEEDS[v]["vram"]), None)

    if force.get("variant") in LlamaReader.MODELS and on_disk(force["variant"]):
        v = force["variant"]
        g = gpu_for(v) if v in NEEDS else None
        return pack(v, g, "choisi dans les réglages")
    installed = hw.get("installed_gb", hw["ram_gb"])
    if edition() == "F":  # the F package ships only LFM3-VL 2B
        g = gpu_for("lfm3vl")
        return pack("lfm3vl", g, (f"carte graphique {g['name']} ({g['free_gb']:.1f} Go libres)" if g else
                                  f"processeur, {hw['engine_threads']} fils sur {hw['threads']}")
                    + f", {installed:.0f} Go de RAM installés")
    if "qwen35_4b" in have and installed > MIN_4B_GB:
        g = gpu_for("qwen35_4b")
        return pack("qwen35_4b", g, (f"carte graphique {g['name']} ({g['free_gb']:.1f} Go libres)" if g else
                                     f"processeur, {hw['engine_threads']} fils sur {hw['threads']}")
                    + f", {installed:.0f} Go de RAM installés")
    if "qwen35" in have:
        g = gpu_for("qwen35")
        if g:
            return pack("qwen35", g, f"carte graphique {g['name']} ({g['free_gb']:.1f} Go libres)")
        if hw["ram_gb"] >= NEEDS["qwen35"]["ram"] or "qwen35_08b" not in have:
            return pack("qwen35", None, f"processeur, {hw['engine_threads']} fils sur {hw['threads']}, {hw['ram_gb']:.0f} Go de RAM")
    if "qwen35_08b" in have:
        g = gpu_for("qwen35_08b")
        return pack("qwen35_08b", g, f"petit PC ({hw['ram_gb']:.0f} Go de RAM) : mode rapide"
                    + (f" sur {g['name']}" if g else ""))
    return pack(have[0], gpu_for(have[0]) if have[0] in NEEDS else None, "seul modèle installé")


def pack(variant, gpu, why):
    where = f"carte graphique ({gpu['name']})" if gpu else "processeur"
    return {"variant": variant, "gpu": gpu["id"] if gpu else None, "gpu_name": gpu["name"] if gpu else None,
            "why": why, "label": f"{NEEDS.get(variant, {}).get('name', 'Modèle IA')} · {where}"}


def start_reader(plan=None, log=None):
    """Start the engine of the plan; a graphics engine that fails falls back to the processor. (reader, plan)"""
    plan = plan or choose()
    if plan["gpu"]:
        try:
            return LlamaReader(plan["variant"], gpu=plan["gpu"]), plan
        except Exception as e:  # driver too old, card busy...: the processor always works
            if log:
                log(f"GPU engine failed ({e}), back to the processor")
            plan = dict(plan, gpu=None, gpu_name=None, why=f"carte graphique indisponible ({e}) : processeur",
                        label=f"{NEEDS.get(plan['variant'], {}).get('name', 'Modèle IA')} · processeur")
    return LlamaReader(plan["variant"]), plan


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    hw = detect()
    print(json.dumps(hw, ensure_ascii=False, indent=1))
    print(json.dumps(choose(hw), ensure_ascii=False, indent=1))
