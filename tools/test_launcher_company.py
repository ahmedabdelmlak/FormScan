"""The single exe on company PCs (owner 2026-11-20): 1) a company rule (AppLocker…) blocks FormScan in AppData ->
a clear message, nothing unpacked again; 2) the IT person runs « FormScan_F.exe --unpack-here » from an allowed folder
-> FormScan is prepared next to the exe and then starts from there. Uses a HARD LINK of the exe (no 1.5 GB copy) in
a temp folder, which is deleted after.  python tools/test_launcher_company.py
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")
EXE = ROOT / "dist_exe" / "FormScan_F.exe"
TAG = EXE.read_bytes()[-32:].decode("ascii").strip()
user32 = ctypes.windll.user32
fails = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"   [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)


def texts_of(pid):
    """Every window/label text of a process (the message box and its text)."""
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def child(h, _):
        n = user32.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(h, b, n + 1)
        if b.value:
            out.append(b.value)
        return True

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def top(h, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(h):
            child(h, 0)
            user32.EnumChildWindows(h, child, 0)
        return True
    user32.EnumWindows(top, 0)
    return out


def run_until_box(args, env, want, timeout=300):
    p = subprocess.Popen([str(args[0])] + args[1:], env=env, cwd=str(Path(args[0]).parent))
    t = time.time()
    while time.time() - t < timeout:
        time.sleep(1)
        txt = texts_of(p.pid)
        if any(w in " ".join(txt) for w in want):  # the message box (not the « Préparation » progress window)
            time.sleep(0.5)
            txt = texts_of(p.pid)
            subprocess.run(["taskkill", "/PID", str(p.pid), "/F"], capture_output=True)
            return txt, time.time() - t
        if p.poll() is not None:
            return [], time.time() - t
    subprocess.run(["taskkill", "/PID", str(p.pid), "/F"], capture_output=True)
    return [], timeout


# 1) blocked by a company rule
env = dict(os.environ, FS_TEST_BLOCK="1")
txt, secs = run_until_box([EXE], env, ["règle de sécurité", "n'a pas pu"])
msg = " ".join(txt)
check("règle de l'entreprise : message clair (règle de sécurité + --unpack-here)",
      "règle de sécurité" in msg and "--unpack-here" in msg, msg[:160])
appdata = Path(os.environ["LOCALAPPDATA"]) / "FormScan" / "programme" / TAG
check("les fichiers ne sont pas effacés pour rien (pas de nouveau déballage)", (appdata / ".pret").exists())

# 2) --unpack-here from an « allowed » folder (here a temp folder, with a hard link of the exe)
base = Path(tempfile.mkdtemp(prefix="pf_formscan_"))
_b = ctypes.create_unicode_buffer(1024)
ctypes.windll.kernel32.GetLongPathNameW(str(base), _b, 1024)  # « AHMED_~1 » -> the long name FormScan reports
base = Path(_b.value or str(base))
link = base / "FormScan_F.exe"
os.link(EXE, link)
txt, secs = run_until_box([link, "--unpack-here"], dict(os.environ), ["est prêt", "n'a pas pu"], timeout=600)
here = base / "FormScan_programme" / TAG
check("--unpack-here : FormScan préparé à côté de l'exe", (here / ".pret").exists() and (here / "FormScan.exe").exists(),
      f"{secs:.0f} s")
check("--unpack-here : message « FormScan est prêt » pour l'informaticien", any("prêt" in x for x in txt), " ".join(txt)[:120])
p = subprocess.Popen([str(link)], cwd=str(base))
p.wait(120)
time.sleep(12)
out = subprocess.run(["powershell", "-NoProfile", "-Command",
                      "Get-Process FormScan -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path"],
                     capture_output=True, text=True).stdout
from_here = [x for x in out.splitlines() if str(base).lower() in x.lower()]
check("ensuite, FormScan démarre depuis ce dossier (pas depuis AppData)", bool(from_here), from_here[:1])
subprocess.run(["powershell", "-NoProfile", "-Command",
                f"Get-Process FormScan,llama-server -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{base}*' }} | Stop-Process -Force"],
               capture_output=True)
time.sleep(3)
shutil.rmtree(base, ignore_errors=True)
check("dossier de test effacé", not base.exists())
print("échecs :", len(fails))
sys.exit(1 if fails else 0)
