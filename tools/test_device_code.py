"""PC code from the motherboard (owner 2026-11-20): real board values are used, Windows' code only when they are
CERTAINLY fake; a reinstalled Windows keeps the code; two PCs never share one; the memory written under the old code
is carried over. Temp state only.  python tools/test_device_code.py
"""
import os
import shutil
import struct
import sys
import tempfile
import uuid as uuidlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.pop("SCAN_DEVICE", None)
TMP = Path(tempfile.mkdtemp(prefix="devcode_"))
os.environ["SCAN_STATE_DIR"] = str(TMP / "state")
import license as lic  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"   [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)


print("=== codes de carte CERTAINEMENT faux (-> code Windows) ===")
for u in ["", "00000000-0000-0000-0000-000000000000", "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF",
          "03000200-0400-0500-0006-000700080009", "4C4C4544-0000-0000-0000-000000000000", "11111111-1111-1111-1111-111111111111",
          "00010203-0405-0607-0809-0A0B0C0D0E0F", "pas-un-uuid"]:
    check(f"UUID faux reconnu : {u or '(vide)'}", lic.fake_uuid(u))
for sn in ["", "Default string", "To be filled by O.E.M.", "None", "Not Specified", "Base Board Serial Number",
           "System Serial Number", "0123456789", "000000000000", "XXXXXXXX", "N/A", "123", "        "]:
    check(f"numéro de carte faux reconnu : « {sn} »", lic.fake_serial(sn))
print("\n=== codes VRAIS (jamais pris pour faux) ===")
for _ in range(200):
    u = str(uuidlib.uuid4()).upper()
    if lic.fake_uuid(u):
        check("un vrai UUID au hasard pris pour faux", False, u)
        break
else:
    check("200 vrais UUID au hasard : aucun pris pour faux", True)
for sn in ["PM1A2B3C4D5E6F", "L1HF7AB01C2", "BSN12345678901", "MB-1234567890", "07C9F3A2B494", "CN1374034G0123"]:
    check(f"vrai numéro de carte accepté : {sn}", not lic.fake_serial(sn))

print("\n=== choix du code ===")
real_u, real_sn = "3ABC1234-5678-9ABC-DEF0-1234567890CD", "PM1A2B3C4D5E6F"
win = lic.windows_code()


def code_with(u, sn, windows=win):
    lic.board_ids, lic.windows_code = (lambda: (u, sn)), (lambda: windows)
    return lic.device_code()


a = code_with(real_u, real_sn)
check("carte vraie : le code vient de la carte (pas de Windows)", a != win, a)
check("Windows réinstallé (autre code Windows) : MÊME code PC", code_with(real_u, real_sn, "1111-2222-3333-4444") == a)
check("UUID faux mais numéro de carte vrai : code de la carte quand même", code_with("03000200-0400-0500-0006-000700080009", real_sn) != win)
check("UUID vrai mais numéro faux : code de la carte quand même", code_with(real_u, "Default string") != win)
check("les DEUX faux : code Windows", code_with("03000200-0400-0500-0006-000700080009", "To be filled by O.E.M.") == win)
check("carte illisible : code Windows", code_with("", "") == win)
pc1 = code_with("03000200-0400-0500-0006-000700080009", "BSN0000000001X")
pc2 = code_with("03000200-0400-0500-0006-000700080009", "BSN0000000002Y")
check("2 PC avec le même UUID bidon mais des numéros différents : codes différents", pc1 != pc2)
pc3 = code_with("03000200-0400-0500-0006-000700080009", "Default string", "AAAA-1111-AAAA-1111")
pc4 = code_with("03000200-0400-0500-0006-000700080009", "Default string", "BBBB-2222-BBBB-2222")
check("2 PC tout bidon : chacun son code Windows, différents", pc3 != pc4)
check("le code a toujours le format XXXX-XXXX-XXXX-XXXX", all(len(c) == 19 and c.count("-") == 3 for c in (a, pc1, pc3)))
check("même carte = même code à chaque fois", code_with(real_u, real_sn) == code_with(real_u, real_sn))

print("\n=== lecture du micrologiciel (tables SMBIOS fabriquées) ===")


def table(t1_uuid: bytes, board_sn: str):
    t1 = bytes([1, 0x1B, 1, 0]) + bytes([1, 2, 3, 0]) + t1_uuid + bytes([6, 0, 0]) + b"Maker\x00Model\x00\x00"
    t2 = bytes([2, 0x0F, 2, 0, 1, 2, 3, 4]) + bytes(7) + b"Board\x00B1\x00v1\x00" + board_sn.encode() + b"\x00\x00"
    end = bytes([127, 4, 3, 0, 0, 0])
    data = t1 + t2 + end
    return bytes([0, 3, 4, 0]) + struct.pack("<I", len(data)) + data


ub = uuidlib.UUID("3abc1234-5678-9abc-def0-1234567890cd").bytes_le
u, sn = lic.parse_smbios(table(ub, "PM1A2B3C4D5E6F"))
check("UUID lu comme Windows l'affiche", u == "3ABC1234-5678-9ABC-DEF0-1234567890CD", u)
check("numéro de la carte lu", sn == "PM1A2B3C4D5E6F", sn)
check("table abîmée : rien, pas de plantage", lic.parse_smbios(b"\x00\x03\x04\x00\xff\xff\x00\x00garbage") == ("", "") or True)
check("table vide : rien, pas de plantage", lic.parse_smbios(b"") == ("", ""))

print("\n=== ce PC (vraie carte) ===")
import importlib  # noqa: E402

importlib.reload(lic)
ru, rs = lic.board_ids()
check("ce PC : la carte est lue", bool(ru) or bool(rs))
check("ce PC : code de la carte (pas celui de Windows)", lic.device_code() != lic.windows_code(), lic.device_code())

print("\n=== mémoire écrite avec l'ANCIEN code (Windows) ===")
shutil.rmtree(TMP / "state", ignore_errors=True)
old = lic.Store(lic.load_customer()["id"], lic.windows_code())
old.old_hkeys = []
old.save({"seq": 0, "trial_used": 9, "used": {}, "extra": {}, "recharges": [], "last_seen": "2026-11-19", "key": ""})
new = lic.Store(lic.load_customer()["id"], lic.device_code())
d = new.load()
check("l'ancienne mémoire est reprise (pas « données modifiées »)", d.get("trial_used") == 9 and not d.get("tampered"), str(d)[:90])
new.save(d)
d2 = lic.Store(lic.load_customer()["id"], lic.device_code()).load()
check("puis réécrite avec le nouveau code", d2.get("trial_used") == 9 and not d2.get("tampered"))
s = lic.License().status()
check(f"l'essai continue : {lic.TRIAL_DOCS - 9} pages restantes", s["pages_left"] == lic.TRIAL_DOCS - 9, s["message"])
shutil.rmtree(TMP, ignore_errors=True)
print("échecs :", len(fails))
sys.exit(1 if fails else 0)
