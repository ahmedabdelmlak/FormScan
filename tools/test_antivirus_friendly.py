r"""Antivirus-friendly (owner 2026-11-20): no PowerShell / wevtutil child process, clear memory names, the memory
kept in the OLD places (hidden folder, HKCU\Software\Classes) is still read, desktop shortcut made by Qt.
Uses a test customer and a temp Desktop; everything it writes is removed.  python tools/test_antivirus_friendly.py"""
import json, os, re, sys, tempfile, shutil, winreg
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
sys.stdout.reconfigure(encoding="utf-8")
fails = []
def check(n, ok, d=""):
    print(("OK   " if ok else "FAIL ") + n + (f"   [{d}]" if d else ""))
    if not ok: fails.append(n)

src = {f: (ROOT / f).read_text(encoding="utf-8") for f in ("license.py", "factures_app.py", "engine.py", "auto_app.py", "invoice.py", "export.py")}
check("aucun appel à PowerShell dans le programme", not any(re.search(r'["\']powershell', s, re.I) for s in src.values()))
check("aucun appel à wevtutil dans le programme", not any('"wevtutil"' in s for s in src.values()))
check(r"aucun « Software\Classes » écrit (faux type de fichier)", "Classes" not in "".join(re.findall(r"self\.reg_keys = \[.*\]", src["license.py"])))

os.environ.pop("SCAN_STATE_DIR", None)
os.environ["SCAN_DEVICE"] = "A1B2-C3D4-E5F6-0718"
import license as lic
CID = "zztest_av"
st = lic.Store(CID, "A1B2-C3D4-E5F6-0718")
check(r"noms clairs : fichier dans …\FormScan\licence, registre Software\FormScan\Licence",
      st.file2.parent.name == "licence" and st.file2.parent.parent.name == "FormScan" and not st.file2.parent.name.startswith(".")
      and st.reg_keys[1] == r"Software\FormScan\Licence", f"{st.file2} · {st.reg_keys}")
old_file, old_key = st.old_files[0], st.old_reg_keys[0]
try:
    # a PC that used FormScan before: the memory only in the OLD hidden places
    d = {"seq": 3, "trial_used": 9, "used": {}, "extra": {}, "recharges": [], "last_seen": "2026-11-19", "key": ""}
    d["sig"] = st._sig(d)
    old_file.parent.mkdir(parents=True, exist_ok=True)
    old_file.write_text(json.dumps(d, sort_keys=True), encoding="utf-8")
    check("ancienne mémoire (dossier caché) toujours lue : rien n'est perdu", lic.Store(CID, "A1B2-C3D4-E5F6-0718").load().get("trial_used") == 9)
    old_file.unlink()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, old_key) as k:
        winreg.SetValueEx(k, CID, 0, winreg.REG_SZ, json.dumps(d, sort_keys=True))
    s2 = lic.Store(CID, "A1B2-C3D4-E5F6-0718")
    m = s2.load()
    check("ancienne mémoire (registre Classes) toujours lue", m.get("trial_used") == 9)
    s2.save(m)
    check("ensuite, enregistrée aux nouveaux endroits clairs", s2.file2.exists() and bool(s2._reg_get(s2.reg_keys[1])))
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, old_key) as k:
        v = winreg.QueryValueEx(k, CID)[0]
    check("l'ancien endroit n'est plus jamais écrit", json.loads(v)["seq"] == 3)
finally:
    for f in (old_file, st.file, st.file2):
        f.unlink(missing_ok=True)
    for p in (old_file.parent, st.file2.parent):
        try: p.rmdir()
        except OSError: pass
    for k in (old_key, st.reg_keys[0], st.reg_keys[1]):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k, 0, winreg.KEY_SET_VALUE) as h:
                winreg.DeleteValue(h, CID)
        except OSError: pass
    for k in (old_key, r"Software\FormScan\Licence", r"Software\FormScan"):  # only if empty
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k) as h:
                a, b, _ = winreg.QueryInfoKey(h)
            if a == 0 and b == 0: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)
        except OSError: pass

# desktop shortcut, made by Qt into a temp « Desktop »
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
import factures_app as fa
desk = Path(tempfile.mkdtemp(prefix="desk_"))
QStandardPaths.writableLocation = staticmethod(lambda loc: str(desk))
target = ROOT / "dist_exe" / "FormScan_F.exe"
os.environ["FORMSCAN_LAUNCHER"] = str(target)
import subprocess
real_popen = subprocess.Popen
spawned = []
subprocess.Popen = lambda *a, **k: spawned.append(a) or real_popen(*a, **k)
lnk = fa.make_shortcut()
lnk2 = fa.make_shortcut()  # a second time: replaced, no error
subprocess.Popen = real_popen
check("raccourci FormScan.lnk créé sur le Bureau", lnk is not None and lnk.exists() and lnk2 is not None)
check("… sans lancer aucun programme (pas de PowerShell)", not spawned, str(spawned)[:80])
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}').TargetPath"], capture_output=True, text=True)
check("le raccourci pointe vers FormScan_F.exe", r.stdout.strip().lower() == str(target).lower(), r.stdout.strip())
shutil.rmtree(desk, ignore_errors=True)
print("échecs :", len(fails))
sys.stdout.flush()
os._exit(1 if fails else 0)
