"""Vendor tool: build the finished Windows package for ONE customer (no Python, no AI install needed on their PC).

  python tools/build_exe.py --customer 001 --edition F|A [--form <folder with modeles/>] [--rar]

Two editions (owner 2026-11-19), the same program, only the reading model differs (hardware.edition() reads it):
  F = LFM3-VL 2B (~1.3 GB): French invoices and forms; faster, half the memory, runs on a 4 GB PC
  A = Qwen3.5 4B (~3.1 GB): Arabic and everything else (best on Arabic and handwriting), needs more than 7.5 GB
Result folder: dist_exe/FormScan_F or dist_exe/FormScan_A.

The program is the automatic window (auto_app.py: start page, Nouveau modèle, Lecture rapide). Owner 2026-11-18.

Result: dist_exe/FormScan/ (FormScan.exe + everything it needs) and, with --rar, dist_exe/FormScan.rar.
  FormScan.exe, _internal/    the program (PyInstaller), with customer.json + public_key.pem inside (not visible)
  llama/                      llama.cpp server + Microsoft C++ runtime DLLs (a fresh Windows 10 lacks them)
  models/Qwen3.5-4B-GGUF/     the reading model: Qwen3.5 4B Q4_K_M + Q8 image part (~3.1 GB), the only one shipped
  form/modeles/               optional fixed layouts (--form)
  Lisez-moi.txt, Guide d'utilisation/ (annotated screenshots, French)
The private key (vendor/) is never copied.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist_exe"
LLAMA_FILES = ["llama-server.exe", "llama-server-impl.dll", "llama.dll", "llama-common.dll", "mtmd.dll", "ggml.dll",
               "ggml-base.dll", "libomp.dll", "LICENSE-LLVM-OpenMP"]  # + every ggml-cpu-*.dll (best one chosen at run time)
VC_RUNTIME = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140_1.dll", "msvcp140_2.dll"]
README = """FormScan 1.00 — lecture de factures et de formulaires
==============================

Installation
  1. Copiez le dossier « FormScan » où vous voulez (par exemple dans Documents ou sur D:\\).
  2. Ouvrez le dossier et double-cliquez sur FormScan.exe.
     Au premier lancement, FormScan propose de créer un raccourci sur le Bureau.
  Rien d'autre à installer : tout est dans ce dossier.

Utilisation (le guide complet en PDF est dans le dossier « Guide d'utilisation »)
  1. Choisissez un modèle prêt, « + Nouveau modèle » (factures ou formulaires d'un nouveau genre),
     ou « Lecture rapide » (quelques copies à lire une seule fois).
  2. Ajoutez les documents : photos, scans ou PDF (ou un dossier entier).
  3. Nouveau modèle : FormScan lit le premier document, vous vérifiez, puis il lit les autres.
  4. Vérifiez les cases en jaune, puis enregistrez en Excel, Word ou PDF.

Tout se passe sur ce PC : aucune facture n'est envoyée sur Internet.

{computer}
Pendant la lecture, fermez les gros programmes inutiles (navigateur, jeux) : FormScan vous le dira si besoin.
Avec une carte graphique (NVIDIA ou AMD, 6 Go de mémoire vidéo ou plus), la lecture est environ 10 fois plus
rapide : FormScan l'utilise tout seul, il n'y a rien à régler. Sans carte graphique, tout marche aussi.
Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur « Informations complémentaires »
puis « Exécuter quand même ».

Licence, aide, question : +216 24 652 131 (appel et WhatsApp),
ou le bouton vert « Contactez-nous » en haut à droite de FormScan.
"""


EDITIONS = {
    "F": {"dir": "LFM3-VL-2B-GGUF", "files": ("LFM3-VL-2B-Q4_K_M.gguf", "mmproj-LFM3-VL-2B-Q8_0.gguf"),
          "computer": "Version F (documents en français). Ordinateur nécessaire : Windows 10 ou 11 (64 bits),\n"
                      "4 Go de mémoire ou plus, 3 Go d'espace libre."},
    "A": {"dir": "Qwen3.5-4B-GGUF", "files": ("Qwen3.5-4B-Q4_K_M.gguf", "mmproj-Q8_0.gguf"),
          "computer": "Version A (documents en arabe et toutes les autres langues). Ordinateur nécessaire : Windows 10\n"
                      "ou 11 (64 bits), 8 Go de mémoire ou plus, 5 Go d'espace libre."},
}


def build(customer: str, form: Path | None, rar: bool, edition: str = "A"):
    ed = EDITIONS[edition]
    if form and not (form / "modeles").exists():
        sys.exit(f"{form}/modeles not found")
    work = OUT / "work"
    shutil.rmtree(OUT / "FormScan", ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    cust = work / "customer.json"
    cust.write_text(json.dumps({"id": customer, "name": "", "product": "FormScan"}), encoding="utf-8")
    sep = ";"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "FormScan",
           "--icon", str(ROOT / "formscan.ico"), "--distpath", str(OUT), "--workpath", str(work / "pyi"),
           "--specpath", str(work),
           "--add-data", f"{cust}{sep}.", "--add-data", f"{ROOT / 'public_key.pem'}{sep}.",
           "--add-data", f"{ROOT / 'logo.png'}{sep}.", "--add-data", f"{ROOT / 'formscan.ico'}{sep}.",
           "--add-data", f"{ROOT / 'assets'}{sep}assets",  # example pictures (invoice / form) of the type choice
           "--collect-data", "docx",
           "--version-file", str(work / "version.txt")]
    for mod in ["torch", "torchvision", "transformers", "tkinter", "matplotlib", "scipy", "pandas", "IPython",
                "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick", "PySide6.QtQml",
                "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization"]:
        cmd += ["--exclude-module", mod]
    (work / "version.txt").write_text(VERSION_INFO, encoding="utf-8")
    cmd.append(str(ROOT / "auto_app.py"))
    subprocess.run(cmd, check=True, cwd=ROOT)
    app = OUT / "FormScan"
    (app / "llama").mkdir()
    for f in LLAMA_FILES + [p.name for p in (ROOT / "llama").glob("ggml-cpu-*.dll")]:
        shutil.copy2(ROOT / "llama" / f, app / "llama" / f)
    for f in VC_RUNTIME:  # app-local C++ runtime: llama.cpp needs it and a clean Windows 10 does not have it
        src = Path(r"C:\Windows\System32") / f
        if src.exists():
            shutil.copy2(src, app / "llama" / f)
    if (ROOT / "llama_gpu").exists():  # the graphics card engine (Vulkan: NVIDIA, AMD, Intel), used when the PC has one
        (app / "llama_gpu").mkdir()
        for f in LLAMA_FILES + ["ggml-vulkan.dll"] + [p.name for p in (ROOT / "llama_gpu").glob("ggml-cpu-*.dll")]:
            if (ROOT / "llama_gpu" / f).exists():
                shutil.copy2(ROOT / "llama_gpu" / f, app / "llama_gpu" / f)
        for f in VC_RUNTIME:
            src = Path(r"C:\Windows\System32") / f
            if src.exists():
                shutil.copy2(src, app / "llama_gpu" / f)
    # ONE model per edition, shipped ANONYMOUS (owner 2026-11-21: nobody opening the files should learn which model):
    #   - generic file names (models/engine/w.dat, v.dat), no « LFM », « Qwen » or « .gguf » anywhere;
    #   - models/catalog.json keyed by the edition letter, not the model name; models/edition.txt says F or A;
    #   - the model's own metadata (name, maker, licence, links) blanked in place (hide_model); only the
    #     architecture tag llama.cpp needs to run it stays, visible only with a GGUF tool.
    sys.path.insert(0, str(ROOT / "tools"))
    import hide_model
    mdir = app / "models" / "engine"
    mdir.mkdir(parents=True)
    weights, vision = ed["files"]
    shutil.copy2(ROOT / "models" / ed["dir"] / weights, mdir / "w.dat")
    shutil.copy2(ROOT / "models" / ed["dir"] / vision, mdir / "v.dat")
    hide_model.strip(mdir / "w.dat")
    hide_model.strip(mdir / "v.dat")
    (app / "models" / "catalog.json").write_text(json.dumps({edition: ["engine/w.dat", "engine/v.dat"]}), encoding="utf-8")
    (app / "models" / "edition.txt").write_text(edition, encoding="utf-8")
    leaks = [p for p in app.rglob("*") if p.is_file()
             and re.search(r"lfm|qwen|liquid|gguf|mmproj|instruct", p.name, re.I)]
    assert not leaks, f"model name leaks in a file name: {leaks}"
    if form:
        shutil.copytree(form / "modeles", app / "form" / "modeles")
    (app / "Lisez-moi.txt").write_text(README.format(computer=ed["computer"]), encoding="utf-8-sig")
    if (ROOT / "guide_final").exists():  # annotated screenshots: tools/guide_shots.py + tools/guide_draw.py
        shutil.copytree(ROOT / "guide_final", app / "Guide d'utilisation")
    assert not list(app.rglob("private_key*")), "private key must never ship"
    # the program verifies licences with the key EMBEDDED in license.py; make sure it matches the real signing key,
    # otherwise every issued key would stop working on this build
    sys.path.insert(0, str(ROOT))
    import license as _lic
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
    _file_raw = load_pem_public_key((ROOT / "public_key.pem").read_bytes()).public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert _lic._PUBLIC_RAW == _file_raw, "embedded public key in license.py does not match public_key.pem"
    Ed25519PublicKey.from_public_bytes(_lic._PUBLIC_RAW)  # must be a valid key
    final = OUT / f"FormScan_{edition}"  # FormScan_F / FormScan_A (the exe inside stays FormScan.exe)
    shutil.rmtree(final, ignore_errors=True)
    app.rename(final)
    app = final
    print("built", app, "edition", edition, "(embedded licence key verified)")
    if rar:
        target = OUT / f"FormScan_{edition}.rar"
        target.unlink(missing_ok=True)
        subprocess.run([r"C:\Program Files\WinRAR\Rar.exe", "a", "-m1", "-ep1", "-r", "-idq", str(target), str(app)],
                       check=True)
        print("rar", target, round(target.stat().st_size / 2**30, 2), "GB")


VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=(1, 0, 0, 0), prodvers=(1, 0, 0, 0), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040C04B0', [
      StringStruct('CompanyName', 'FormScan'), StringStruct('FileDescription', 'FormScan - lecture de factures'),
      StringStruct('FileVersion', '1.0.0'), StringStruct('ProductName', 'FormScan'),
      StringStruct('ProductVersion', '1.0.0'), StringStruct('OriginalFilename', 'FormScan.exe')])]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])])
"""

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--customer", required=True)
    ap.add_argument("--form", type=Path)
    ap.add_argument("--rar", action="store_true")
    ap.add_argument("--edition", choices=["F", "A"], required=True, help="F = LFM3-VL 2B (French), A = Qwen3.5 4B (Arabic, others)")
    a = ap.parse_args()
    build(a.customer, a.form, a.rar, a.edition)
