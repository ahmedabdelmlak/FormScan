"""Vendor tool: zip dist_exe/FormScan_<E> -> dist_exe/FormScan_<E>.zip (zip64; models stored, the rest deflated).
python tools/make_zip.py F   (or A)"""
import sys, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
ed = sys.argv[1] if len(sys.argv) > 1 else "A"
src, out = ROOT / "dist_exe" / f"FormScan_{ed}", ROOT / "dist_exe" / f"FormScan_{ed}.zip"
bad = [p for p in src.rglob("*") if "private_key" in p.name.lower() or p.name.lower().startswith("issued")]
assert not bad, f"secret files in the package: {bad}"
out.unlink(missing_ok=True)
with zipfile.ZipFile(out, "w", allowZip64=True) as z:
    for p in sorted(src.rglob("*")):
        if p.is_file():
            big = p.suffix.lower() in (".gguf", ".zip", ".png", ".jpg")
            z.write(p, Path(f"FormScan_{ed}") / p.relative_to(src), compress_type=zipfile.ZIP_STORED if big else zipfile.ZIP_DEFLATED, compresslevel=6)
print("ok", out, round(out.stat().st_size / 1e9, 2), "GB")
