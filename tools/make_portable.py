"""ONE portable exe per edition: dist_exe/FormScan_<E>.exe = the small launcher (tools/portable/launcher.cs, compiled
with the C# compiler of Windows) + the program folder dist_exe/FormScan_<E> as a zip + a 64-byte trailer.
python tools/make_portable.py F      (build the folder first: tools/build_exe.py --edition F --customer 001)
"""
import hashlib
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist_exe"
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
STORE = {".gguf", ".zip", ".png", ".jpg", ".pdf"}  # already packed: storing is faster to unpack


def build(ed: str):
    app = OUT / f"FormScan_{ed}"
    assert (app / "FormScan.exe").exists(), f"{app} missing: run build_exe.py first"
    assert not list(app.rglob("private_key*")), "private key must never ship"
    stub = OUT / "work" / "launcher.exe"
    subprocess.run([str(CSC), "/nologo", "/optimize+", "/target:winexe", f"/out:{stub}",
                    f"/win32icon:{ROOT / 'formscan.ico'}", "/r:System.IO.Compression.dll",
                    "/r:System.IO.Compression.FileSystem.dll", "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
                    str(ROOT / "tools" / "portable" / "launcher.cs")], check=True)
    payload = OUT / "work" / f"payload_{ed}.zip"
    with zipfile.ZipFile(payload, "w", allowZip64=True) as z:
        for p in sorted(app.rglob("*")):
            if p.is_file():
                ct = zipfile.ZIP_STORED if p.suffix.lower() in STORE else zipfile.ZIP_DEFLATED
                z.write(p, p.relative_to(app).as_posix(), compress_type=ct, compresslevel=6)
    h = hashlib.sha256()
    with open(payload, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    pid = f"{ed}-1.00-{h.hexdigest()[:24]}".encode("ascii")  # a new build = a new folder on the user's PC
    target = OUT / f"FormScan_{ed}.exe"
    start = stub.stat().st_size
    size = payload.stat().st_size
    with open(target, "wb") as out:
        out.write(stub.read_bytes())
        with open(payload, "rb") as f:
            while b := f.read(1 << 22):
                out.write(b)
        out.write(b"FORMSCAN-PAYLOAD" + struct.pack("<qq", start, size) + pid.ljust(32, b" "))
    payload.unlink()
    print("portable", target, f"{target.stat().st_size / 1e9:.3f} GB", "id", pid.decode())


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "F")
