"""Offline licensing: a free trial, then a signed key (one PC, one customer, a number of days).

Owner 2026-11-19: a paid licence has NO limit on the number of invoices (reading is not 100 % right, so counting
documents was unfair). PAID_UNLIMITED below: every paid key, even an old one signed with 1 200 / 2 400 / 6 000
invoices, reads without limit until its end date. Only the free trial still counts (TRIAL_DOCS).
Owner 2026-11-22: the trial is 30 PAGES, every page read counts 1 (a PDF of 10 invoices = 10, a 3-page invoice = 3):
counting invoices could be cheated (« 10 pages per invoice », Lecture rapide = one document). Pages put aside (empty,
another document) and failed reads count 0. A PC whose 20-document trial was over before stays over.

How it works
  - Every copy of the app is built for ONE customer (customer.json).
  - Free trial: TRIAL_DOCS pages. After that the app stops and shows the device code of the PC.
  - We sign a key for (customer id + device code + expiry + invoices + plan) with our private key (vendor/, never
    shipped). The app only holds the public key (public_key.pem) and checks the signature. No Internet needed.
  - Plans (PLANS): 6 mois, 1 an (the word "Standard" removed 2026-11-19), Pro, or any custom days/invoices. A RECHARGE key adds invoices to
    the licence in use (same end date); each recharge can be added once.
  - The counter is per INVOICE (one document), not per page: a 3-page invoice will count 1 once the app reads
    multi-page invoices. Today one page = one invoice.
  - A key given to someone else fails: wrong device code. New keys hold no customer ("*"); old keys made for one
    customer id still only work in that customer's build.
  - Usage is counted in two places (a file in %APPDATA% and the registry), signed with a key derived from
    the device code. Editing a counter breaks its signature; deleting or rolling back only one copy is healed
    from the other (the copy with the highest sequence number wins).
Honest limits: a determined person who deletes or rolls back BOTH stores gets their counter back, and one who
patches the app can skip the check. The exe build and later an online check make it harder.
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import struct
import sys
from pathlib import Path

TRIAL_DOCS = 30        # free pages (owner 2026-11-22; was 20 documents)
OLD_TRIAL_DOCS = 20    # before 2026-11-22: a memory without « trial_size » that reached 20 had its trial over
PAID_UNLIMITED = True  # owner 2026-11-19: a paid licence = only an end date, no invoice count (old keys included)
TRIAL_PAGES = TRIAL_DOCS  # old name
EPOCH = dt.date(2020, 1, 1)
APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
RES_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))  # packaged: customer.json + public key are inside the program (_internal)
STATE_NAME = "sfapp"  # fixed internal name: renaming the product must not give a new trial

KIND_LICENSE, KIND_RECHARGE = 0, 1
# Date rules (owner 2026-11-19). Keys made from RULE_FROM on must be entered within ENTER_DAYS days of the day they were
# made (the day of the PC that made them); older keys keep working as before.
RULE_FROM = dt.date(2026, 11, 20)
ENTER_DAYS = 3
SUPPORT = "+216 24 652 131"
DAY_SECONDS = 86400


def day_limit(days: int) -> int:
    """Days of use a licence may count: its length + 10 % (1 an -> 401, 6 mois -> 200). An honest user never gets
    there: one date = one day, and the app cannot run more than 24 h on the same date."""
    return int(days) + max(7, round(int(days) * 0.1))


WITNESS_DAYS = 3  # different days with Windows events later than the PC date: a clock set back, not an accident
WITNESS_SPAN = 60  # ... looked for in the 60 days after the key's entry deadline (see entry_check)
NO_WITNESS_TAG = 0xA5  # top byte of the key serial: a key made by the owner « sans contrôle Windows »


def _event_xml(log: str, query: str, newest: bool, count: int = 200) -> str:
    """Up to 'count' events of a Windows log as XML, read in the program through the Windows event API (wevtapi.dll).
    No child process (an antivirus finds a hidden « wevtutil » started by an unknown program suspicious). Read only,
    standard rights."""
    import ctypes
    from ctypes import wintypes as wt

    api = ctypes.WinDLL("wevtapi.dll", use_last_error=True)
    api.EvtQuery.restype = ctypes.c_void_p
    api.EvtQuery.argtypes = [ctypes.c_void_p, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD]
    api.EvtNext.restype = wt.BOOL
    api.EvtNext.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.POINTER(ctypes.c_void_p), wt.DWORD, wt.DWORD,
                            ctypes.POINTER(wt.DWORD)]
    api.EvtRender.restype = wt.BOOL
    api.EvtRender.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                              ctypes.POINTER(wt.DWORD), ctypes.POINTER(wt.DWORD)]
    api.EvtClose.argtypes = [ctypes.c_void_p]
    # EvtQueryChannelPath 0x1, EvtQueryReverseDirection 0x200 (newest first) / EvtQueryForwardDirection 0x100
    q = api.EvtQuery(None, log, query, 0x1 | (0x200 if newest else 0x100))
    if not q:
        return ""
    parts = []
    try:
        handles = (ctypes.c_void_p * 50)()
        while len(parts) < count:
            got = wt.DWORD(0)
            if not api.EvtNext(q, min(50, count - len(parts)), handles, 5000, 0, ctypes.byref(got)) or not got.value:
                break
            for i in range(got.value):
                h = handles[i]
                try:
                    used, props = wt.DWORD(0), wt.DWORD(0)
                    api.EvtRender(None, h, 1, 0, None, ctypes.byref(used), ctypes.byref(props))  # 1 = event XML
                    buf = ctypes.create_unicode_buffer(used.value // 2 + 1)
                    if api.EvtRender(None, h, 1, ctypes.sizeof(buf), buf, ctypes.byref(used), ctypes.byref(props)):
                        parts.append(buf.value)
                finally:
                    api.EvtClose(h)
    finally:
        api.EvtClose(q)
    return "".join(parts)


def clock_witness(after: dt.date, until: dt.date | None = None):
    """Windows as a witness: events of the System and Application logs written AFTER 'after' (the PC clock was later
    than now at some point). Returns (latest date, number of different days) or None. A clock set back to reuse an old
    key leaves events on MANY days (every real day the PC was used); a clock that jumped forward once by mistake leaves
    1 or 2. No Internet; about 0.3 s."""
    if sys.platform != "win32":
        return None
    import re

    when = (after + dt.timedelta(days=1)).strftime("%Y-%m-%dT00:00:00")
    end = f" and @SystemTime<'{(until + dt.timedelta(days=1)):%Y-%m-%d}T00:00:00'" if until else ""
    days = set()
    for log in ("System", "Application"):
        for newest in (True, False):  # the newest AND the oldest of those events: the whole spread of days
            try:
                text = _event_xml(log, f"*[System[TimeCreated[@SystemTime>'{when}'{end}]]]", newest)
            except Exception:
                continue
            for m in re.finditer(r"SystemTime=['\"](\d{4}-\d\d-\d\d)", text or ""):
                try:
                    days.add(dt.date.fromisoformat(m.group(1)))
                except ValueError:
                    pass
    # (latest, different days seen, days between the first and the last trace)
    return (max(days), len(days), (max(days) - min(days)).days) if days else None


ANY_CUSTOMER = "*"  # keys made today hold no customer: only the PC code binds them (client details stay in our log)
# The verification key is EMBEDDED in the program (compiled), not trusted from the shipped public_key.pem file:
# replacing that file with another key no longer lets anyone forge licences. The 32 Ed25519 public bytes:
_PUBLIC_RAW = bytes.fromhex("5a1b5676a3c9bc6910c177b6a4460e4aeaf8c57b0a59c9474f57cca741960619")


def _public_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    return Ed25519PublicKey.from_public_bytes(_PUBLIC_RAW)
# plan code -> name, days, invoices, price (DT). Code 0 = custom (days and invoices chosen when the key is made).
PLANS = {
    0: {"id": "custom", "name": "Sur mesure", "days": None, "docs": None, "price": None},
    1: {"id": "6mois", "name": "6 mois", "days": 182, "docs": 0, "price": 60},  # docs 0 = no limit (2026-11-19)
    2: {"id": "1an", "name": "1 an", "days": 365, "docs": 0, "price": 100},
    # retired 2026-11-19 (owner: two offers only, 6 mois and 1 an, no invoice limit): kept so old keys still show
    # their name and keep working; no new key is made with them
    3: {"id": "pro", "name": "Pro 1 an", "days": 365, "docs": 0, "price": 200, "retired": True},
    9: {"id": "recharge", "name": "Recharge", "days": None, "docs": 500, "price": 25, "retired": True},
}
PLAN_BY_ID = {p["id"]: c for c, p in PLANS.items()}


def trial_used(d: dict) -> int:
    """Free pages used. A memory written before 2026-11-22 (no « trial_size ») whose 20-document trial was over stays
    over: an update must not give 10 more free pages."""
    u = int(d.get("trial_used", 0))
    return TRIAL_DOCS if "trial_size" not in d and u >= OLD_TRIAL_DOCS else u


def plural(n: int, word: str = "facture") -> str:
    return f"{n} {word}{'s' if n > 1 else ''}"


# ---------------------------------------------------------------- customer and device
def load_customer() -> dict:
    f = RES_DIR / "customer.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"id": "dev", "name": "Développement", "product": "ScanForm"}


FAKE_UUIDS = {  # SMBIOS system UUIDs shared by thousands of boards (placeholders of the makers)
    "03000200-0400-0500-0006-000700080009", "00020003-0004-0005-0006-000700080009",
    "4C4C4544-0000-0000-0000-000000000000", "01234567-89AB-CDEF-0123-456789ABCDEF",
    "12345678-1234-5678-90AB-CDDEEFAABBCC", "00000000-0000-0000-0000-000000000000",
    "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF"}
FAKE_SERIALS = {  # the WHOLE board serial, spaces/punctuation removed, lower case: maker fillers
    "", "none", "na", "null", "nil", "default", "defaultstring", "tobefilledbyoem", "tobefilled", "notspecified",
    "notapplicable", "unknown", "oem", "invalid", "empty", "serial", "serialnumber", "systemserialnumber",
    "baseboardserialnumber", "chassisserialnumber", "boardserialnumber", "0123456789", "123456789", "1234567890",
    "12345678", "abcdefghij", "abcdef", "xxxxxxxxxx"}
FAKE_PHRASES = ("to be filled", "default string", "not specified", "o.e.m.", "serial number")  # unmistakable fillers


def fake_uuid(u: str) -> bool:
    """True only when the UUID is CERTAINLY not unique: absent, one or two repeated bytes, a known maker placeholder."""
    h = u.replace("-", "").upper()
    if len(h) != 32 or any(c not in "0123456789ABCDEF" for c in h):
        return True
    b = bytes.fromhex(h)
    return len(set(b)) <= 2 or u.upper() in FAKE_UUIDS or b == bytes(range(16))


def fake_serial(sn: str) -> bool:
    """True only when the board serial is CERTAINLY a placeholder: the whole value is a maker filler ('Default string',
    'To be filled by O.E.M.', 'None', '0123456789'…), shorter than 4, or one repeated character. A real serial that
    merely CONTAINS '123456789' or '0000' is kept (owner: Windows' code only when 100 % sure it is fake)."""
    t = (sn or "").strip()
    low = t.lower()
    flat = "".join(c for c in low if c.isalnum())
    return (len(flat) < 4 or len(set(flat)) <= 1 or flat in FAKE_SERIALS
            or any(ph in low for ph in FAKE_PHRASES))


def board_ids() -> tuple[str, str]:
    """(system UUID, motherboard serial) read from the PC's firmware (SMBIOS tables 1 and 2). ('', '') if unreadable."""
    if sys.platform != "win32":
        return "", ""
    try:
        import ctypes

        get = ctypes.windll.kernel32.GetSystemFirmwareTable
        n = get(0x52534D42, 0, None, 0)  # 'RSMB' = raw SMBIOS
        if not n:
            return "", ""
        buf = ctypes.create_string_buffer(n)
        if get(0x52534D42, 0, buf, n) != n:
            return "", ""
        return parse_smbios(buf.raw)
    except Exception:
        return "", ""


def parse_smbios(raw: bytes) -> tuple[str, str]:
    """(system UUID, board serial) from a raw SMBIOS dump (the 8-byte header of GetSystemFirmwareTable, then the tables)."""
    try:
        length = int.from_bytes(raw[4:8], "little")
        data, i, uuid, serial = raw[8:8 + length], 0, "", ""
        while i + 4 <= len(data):
            typ, ln = data[i], data[i + 1]
            if ln < 4:
                break
            j = i + ln  # the strings of this structure follow its formatted area, then a double zero
            end = data.find(b"\x00\x00", j)
            if end < 0:
                break
            strings = data[j:end].split(b"\x00") if end > j else []

            def text(idx):
                return strings[idx - 1].decode("latin-1", "replace").strip() if 0 < idx <= len(strings) else ""
            if typ == 1 and ln >= 0x19 and not uuid:  # System Information: the UUID (first 3 fields little-endian)
                u = data[i + 8:i + 24]
                uuid = (f"{int.from_bytes(u[0:4], 'little'):08X}-{int.from_bytes(u[4:6], 'little'):04X}-"
                        f"{int.from_bytes(u[6:8], 'little'):04X}-{u[8:10].hex().upper()}-{u[10:16].hex().upper()}")
            elif typ == 2 and ln >= 8 and not serial:  # Baseboard: its serial number
                serial = text(data[i + 7])
            elif typ == 127:
                break
            i = end + 2
        return uuid, serial
    except Exception:
        return "", ""


def _code(text: str) -> str:
    h = hashlib.sha256(text.encode()).hexdigest()[:16].upper()
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


def windows_code() -> str:
    """The old PC code, from Windows' MachineGuid (changes when Windows is reinstalled)."""
    guid = ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid = winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:
        import uuid

        guid = str(uuid.getnode())
    return _code("sf-device|" + guid)


def device_code() -> str:
    """XXXX-XXXX-XXXX-XXXX from the MOTHERBOARD (owner 2026-11-20): the system UUID and the board serial, the real ones
    of the two; a reinstalled Windows keeps the same code. Windows' MachineGuid only if both are certainly fake."""
    env = os.environ.get("SCAN_DEVICE")
    if env:
        return env
    uuid, serial = board_ids()
    parts = ([f"uuid:{uuid.upper()}"] if not fake_uuid(uuid) else []) + ([f"sn:{serial}"] if not fake_serial(serial) else [])
    if parts:
        return _code("sf-board|" + "|".join(parts))
    return windows_code()


# ---------------------------------------------------------------- key format
# v1: ver, len, customer, device(8), issued(H), expires(H), pages(I)               (old keys keep working)
# v2: ver, len, customer, device(8), issued(H), expires(H), docs(I), plan(B), kind(B), serial(I)
def pack_body(customer: str, device: str, issued: dt.date, expires: dt.date, docs: int,
              plan: int = 0, kind: int = KIND_LICENSE, serial: int | None = None, version: int = 2) -> bytes:
    c = customer.encode("utf-8")
    if not 0 < len(c) < 256:
        raise ValueError("customer id")
    head = struct.pack("<BB", version, len(c)) + c + bytes.fromhex(device.replace("-", ""))
    days = struct.pack("<HHI", (issued - EPOCH).days, (expires - EPOCH).days, docs)
    if version == 1:
        return head + days
    if serial is None:
        serial = int.from_bytes(os.urandom(4), "little")  # two equal keys made the same day still differ
        if serial >> 24 == NO_WITNESS_TAG:  # that top byte is kept for the keys « sans contrôle Windows »
            serial ^= 0x01000000
    return head + days + struct.pack("<BBI", plan, kind, serial)


def unpack_body(body: bytes) -> dict:
    ver, n = struct.unpack_from("<BB", body, 0)
    if ver not in (1, 2):
        raise ValueError("version")
    size = 2 + n + 8 + 8 + (6 if ver == 2 else 0)
    if len(body) != size:
        raise ValueError("length")
    customer = body[2:2 + n].decode("utf-8")
    dev = body[2 + n:10 + n].hex().upper()
    issued, expires, docs = struct.unpack_from("<HHI", body, 10 + n)
    plan, kind, serial = struct.unpack_from("<BBI", body, 18 + n) if ver == 2 else (0, KIND_LICENSE, 0)
    if kind not in (KIND_LICENSE, KIND_RECHARGE):
        raise ValueError("kind")
    return {"version": ver, "customer": customer, "device": "-".join(dev[i:i + 4] for i in range(0, 16, 4)),
            "issued": EPOCH + dt.timedelta(days=issued), "expires": EPOCH + dt.timedelta(days=expires),
            "docs": docs, "pages": docs, "plan": plan, "kind": kind, "serial": serial}


def encode_key(body: bytes, signature: bytes) -> str:
    txt = base64.b32encode(body + signature).decode().rstrip("=")
    return "SF-" + "-".join(txt[i:i + 6] for i in range(0, len(txt), 6))


def decode_key(key: str) -> tuple[bytes, bytes]:
    t = "".join(ch for ch in key.upper() if ch.isalnum())
    if t.startswith("SF"):
        t = t[2:]
    t += "=" * (-len(t) % 8)
    raw = base64.b32decode(t)
    if len(raw) < 64 + 20:
        raise ValueError("short")
    return raw[:-64], raw[-64:]


def check_key(key: str, customer_id: str, device: str, today: dt.date, public_pem: bytes | None = None) -> dict:
    """Returns {ok, reason, ...key fields}. reason: bad_format | bad_signature | other_customer | other_pc | expired."""
    from cryptography.exceptions import InvalidSignature

    if not isinstance(key, str) or len(key) > 1000:
        return {"ok": False, "reason": "bad_format"}
    try:
        body, sig = decode_key(key)
        info = unpack_body(body)
    except Exception:
        return {"ok": False, "reason": "bad_format"}
    try:
        if public_pem is not None:  # tests may pass their own key; normal runs use the embedded one
            from cryptography.hazmat.primitives.serialization import load_pem_public_key

            load_pem_public_key(public_pem).verify(sig, body)
        else:
            _public_key().verify(sig, body)
    except (InvalidSignature, ValueError, TypeError):
        return {"ok": False, "reason": "bad_signature"}
    info["lid"] = hashlib.sha256(sig).hexdigest()[:16]
    if info["customer"] not in (ANY_CUSTOMER, customer_id):  # "*" = a key bound to the PC only
        return {**info, "ok": False, "reason": "other_customer"}
    if info["device"] != device:
        return {**info, "ok": False, "reason": "other_pc"}
    if today > info["expires"]:
        return {**info, "ok": False, "reason": "expired"}
    return {**info, "ok": True, "reason": ""}


# ---------------------------------------------------------------- usage store (file + registry)
class Store:
    def __init__(self, customer_id: str, device: str):
        self.cid = customer_id
        self.hkey = hashlib.sha256(f"sf-state|{device}|{customer_id}".encode()).digest()
        # memory signed under the OLD PC code (Windows' MachineGuid, before 2026-11-20): still accepted, re-signed
        legacy = windows_code() if not os.environ.get("SCAN_DEVICE") else None
        self.old_hkeys = ([hashlib.sha256(f"sf-state|{legacy}|{customer_id}".encode()).digest()]
                          if legacy and legacy != device else [])
        override = os.environ.get("SCAN_STATE_DIR")  # tests: no registry, own folder
        self.use_registry = override is None
        base = Path(override) if override else Path(os.environ.get("APPDATA", str(Path.home()))) / STATE_NAME
        self.file = base / f"{customer_id}.dat"
        # a second file in another place (owner 2026-11-19: deleting the memory must be harder)
        # Clear names (2026-11-20): an antivirus finds hidden dot folders and a made-up file type in
        # HKCU\Software\Classes suspicious (malware hides like that). The memory is signed, so clear names are safe.
        tag = hashlib.sha256(f"sf2|{customer_id}".encode()).hexdigest()[:12]
        local = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        base2 = (Path(override) / "b") if override else local / "FormScan" / "licence"
        self.file2 = base2 / f"{customer_id}.bin"
        self.reg_keys = [rf"Software\{STATE_NAME}", r"Software\FormScan\Licence"]
        # the places used before 2026-11-20: still READ (nothing is lost), never written again
        self.old_files = [] if override else [local / f".{tag}" / f"{tag}.bin"]
        self.old_reg_keys = [rf"Software\Classes\.{tag}"]
        # « this key was activated on this PC », readable by EVERY Windows user of the PC (a company PC shared by 2
        # employees): the 2nd one may type the same key later. Signed: a hand-made note does not count.
        self.shared = ((Path(override) / "shared") if override else
                       Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / STATE_NAME) / customer_id

    def mark_shared(self, lid: str, day: str):
        try:
            self.shared.mkdir(parents=True, exist_ok=True)
            sig = hmac.new(self.hkey, f"act|{lid}|{day}".encode(), hashlib.sha256).hexdigest()
            (self.shared / f"{lid}.act").write_text(json.dumps({"lid": lid, "day": day, "sig": sig}), encoding="utf-8")
        except Exception:
            pass  # a locked ProgramData: the per-user memory still works

    def shared_activated(self) -> set:
        out = set()
        try:
            for f in self.shared.glob("*.act"):
                try:
                    a = json.loads(f.read_text(encoding="utf-8"))
                    good = hmac.new(self.hkey, f"act|{a['lid']}|{a['day']}".encode(), hashlib.sha256).hexdigest()
                    if hmac.compare_digest(a.get("sig", ""), good) and f.stem == a["lid"]:
                        out.add(a["lid"])
                except Exception:
                    continue
        except Exception:
            pass
        return out

    def _sig(self, d: dict) -> str:
        data = json.dumps({k: v for k, v in d.items() if k != "sig"}, sort_keys=True).encode()
        return hmac.new(self.hkey, data, hashlib.sha256).hexdigest()

    def _parse(self, text: str | None):
        """None = absent, False = present but broken/edited, dict = good."""
        if not text:
            return None
        try:
            d = json.loads(text)
            if not isinstance(d, dict) or not isinstance(d.get("sig"), str):
                return False
            if hmac.compare_digest(d["sig"], self._sig(d)):
                return d
            for k in self.old_hkeys:  # signed under the old PC code: good, it will be saved under the new one
                data = json.dumps({x: v for x, v in d.items() if x != "sig"}, sort_keys=True).encode()
                if hmac.compare_digest(d["sig"], hmac.new(k, data, hashlib.sha256).hexdigest()):
                    return d
            return False
        except Exception:
            return False

    def _read_file(self, f=None):
        try:
            return self._parse((f or self.file).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except Exception:
            return False

    def _reg_get(self, key=None) -> str | None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key or self.reg_keys[0]) as k:
            return winreg.QueryValueEx(k, self.cid)[0]

    def _reg_set(self, text: str, key=None):
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key or self.reg_keys[0]) as k:
            winreg.SetValueEx(k, self.cid, 0, winreg.REG_SZ, text)

    def _read_reg(self, key=None):
        if not self.use_registry:
            return None
        try:
            return self._parse(self._reg_get(key))
        except FileNotFoundError:
            return None
        except Exception:
            return None

    def load(self) -> dict:
        found = ([self._read_file(), self._read_file(self.file2)] + [self._read_reg(k) for k in self.reg_keys] +
                 [self._read_file(f) for f in self.old_files] + [self._read_reg(k) for k in self.old_reg_keys])
        good = [d for d in found if isinstance(d, dict)]
        if good:
            d = max(good, key=lambda d: d.get("seq", 0))
            d.setdefault("used", {})
            d.setdefault("extra", {})
            d.setdefault("recharges", [])
            return d
        if any(d is False for d in found):  # edited by hand and nothing valid left: no free invoices
            return {"seq": 0, "trial_used": TRIAL_DOCS, "used": {}, "extra": {}, "recharges": [],
                    "last_seen": "2020-01-01", "key": "", "tampered": True}
        return {"seq": 0, "trial_used": 0, "used": {}, "extra": {}, "recharges": [], "last_seen": "2020-01-01", "key": ""}

    def save(self, d: dict):
        d = {**d, "seq": d.get("seq", 0) + 1}
        d.pop("sig", None)
        d["sig"] = self._sig(d)
        text = json.dumps(d, sort_keys=True)
        for f in (self.file, self.file2):
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                tmp = f.with_suffix(".tmp")
                tmp.write_text(text, encoding="utf-8")
                os.replace(tmp, f)  # never a half-written file
            except Exception:
                pass
        if self.use_registry:
            for k in self.reg_keys:
                try:
                    self._reg_set(text, k)
                except Exception:
                    pass


# ---------------------------------------------------------------- the license the app talks to
class License:
    def __init__(self, today: dt.date | None = None):
        self.customer = load_customer()
        self.cid = self.customer["id"]
        self.device = device_code()
        self.store = Store(self.cid, self.device)
        self._today = today

    def _now(self, d: dict) -> tuple[dt.date, bool]:
        """Today, unless the PC clock was set back: then the last date seen counts (and we say so)."""
        real = self._today or dt.date.today()
        try:
            seen = dt.date.fromisoformat(d.get("last_seen", "2020-01-01"))
        except Exception:
            seen = EPOCH
        if real < seen - dt.timedelta(days=1):
            return seen, True
        return max(real, seen), False

    def _active(self, d: dict, today: dt.date):
        """The licence key in use if it is valid today (never a recharge key)."""
        if not d.get("key"):
            return None
        info = check_key(d["key"], self.cid, self.device, today)
        return info if info.get("kind", KIND_LICENSE) == KIND_LICENSE else None

    def status(self) -> dict:
        """mode: trial | licensed | blocked.  can_read, pages_left (= invoices left, None = unlimited), total, used,
        plan, expires, reason, message (French)."""
        d = self.store.load()
        today, clock_back = self._now(d)
        out = {"device": self.device, "customer": self.customer.get("name", self.cid), "expires": None,
               "pages_left": None, "total": None, "used": 0, "plan": "", "mode": "trial", "can_read": False,
               "reason": "", "clock_back": clock_back}
        info = self._active(d, today)
        if info and info["ok"] and not clock_back:
            c = d.get("days", {}).get(info["lid"])
            limit = day_limit((info["expires"] - info["issued"]).days)
            if c and int(c.get("n", 0)) > limit:  # more days of use than the licence holds: the date was played with
                out.update(mode="blocked", reason="days", expires=info["expires"], pages_left=0,
                           message=(f"Cette licence a déjà servi {c['n']} jours, plus que sa durée : la date du PC a été "
                                    f"changée. Demandez un nouveau code sur WhatsApp au {SUPPORT}."))
                return out
            used = int(d["used"].get(info["lid"], 0))
            total = 0 if (info["docs"] == 0 or PAID_UNLIMITED) else info["docs"] + int(d["extra"].get(info["lid"], 0))
            left = None if total == 0 else max(0, total - used)
            out.update(mode="licensed", expires=info["expires"], pages_left=left, total=total or None, used=used,
                       plan=PLANS.get(info["plan"], PLANS[0])["name"])
            if left == 0:
                out.update(mode="blocked", reason="quota",
                           message="Toutes les factures de la licence sont utilisées. Ajoutez une recharge ou demandez un nouveau code.")
            else:
                out["can_read"] = True
                out["message"] = (f"{out['plan']} — valable jusqu'au {info['expires']:%d/%m/%Y}"
                                  + ("" if left is None else f" — {plural(left)} restante{'s' if left > 1 else ''}"))
            return out
        left = max(0, TRIAL_DOCS - trial_used(d))
        clock_msg = (f"L'horloge du PC a été reculée (FormScan a déjà vu le {today:%d/%m/%Y}) : corrigez la date. "
                     f"Si la date est juste, demandez un nouveau code sur WhatsApp au {SUPPORT}.")
        if clock_back and (d.get("key") or info):  # a date problem first (even when it makes the key look expired)
            out.update(mode="blocked", reason="clock", pages_left=0, message=clock_msg)
        elif info and not info["ok"] and info["reason"] == "expired":
            out.update(mode="blocked", reason="expired", expires=info["expires"], pages_left=0,
                       message=f"La licence a expiré le {info['expires']:%d/%m/%Y}. Demandez un nouveau code.")
        elif left > 0 and not clock_back:
            out.update(can_read=True, pages_left=left, total=TRIAL_DOCS, used=TRIAL_DOCS - left,
                       message=f"Essai gratuit : {plural(left, 'page')} restante{'s' if left > 1 else ''} sur {TRIAL_DOCS}")
        else:
            out.update(mode="blocked", reason="clock" if clock_back else "trial_over", pages_left=0,
                       message=(clock_msg if clock_back
                                else "L'essai gratuit est terminé. Entrez le code de licence pour continuer."))
        if d.get("tampered"):
            out["message"] = "Les données d'usage ont été modifiées : l'essai est terminé. Entrez un code de licence."
        return out

    def touch(self, elapsed: float = 0.0):
        """At every start and every hour: save the date seen (never backwards) and count the days of use of the
        licence in use: +1 for every new date (forward, or back within the 1-day margin), +1 for every 24 h the app
        has run on the same date (a frozen clock). elapsed = seconds the app ran since the last call (capped)."""
        d = self.store.load()
        today, clock_back = self._now(d)
        if clock_back:  # blocked anyway; a PC whose battery resets the clock does not lose days
            return
        real = (self._today or dt.date.today()).isoformat()
        before = json.dumps(d, sort_keys=True, default=str)
        if d.get("last_seen", "2020-01-01") < today.isoformat():
            d["last_seen"] = today.isoformat()
        info = self._active(d, today)
        if info and info["ok"]:
            c = d.setdefault("days", {}).setdefault(info["lid"], {"n": 1, "date": real, "secs": 0.0})
            if c["date"] != real:
                c.update(n=int(c["n"]) + 1, date=real, secs=0.0)
            else:
                c["secs"] = float(c.get("secs", 0)) + max(0.0, min(float(elapsed), 3700.0))
                while c["secs"] >= DAY_SECONDS:
                    c["n"], c["secs"] = int(c["n"]) + 1, c["secs"] - DAY_SECONDS
        if json.dumps(d, sort_keys=True, default=str) != before:
            self.store.save(d)

    def check_batch(self, n: int) -> dict:
        """Before a reading: may these n PAGES be read? {ok, left, n, message}. left None = unlimited."""
        s = self.status()
        n = max(0, int(n))
        if not s["can_read"]:
            return {"ok": False, "left": 0, "n": n, "message": s["message"]}
        left = s["pages_left"]
        if left is None or n <= left:
            return {"ok": True, "left": left, "n": n, "message": ""}
        extra = n - left
        return {"ok": False, "left": left, "n": n,
                "message": (f"Il vous reste {plural(left, 'page')}, mais vous avez choisi {plural(n, 'page')}.\n\n"
                            f"Retirez {plural(extra, 'page')} pour garder {left} au maximum, "
                            "ou entrez un code de licence pour lire tout le dossier.")}

    def consume(self, docs: int = 1):
        """Count after a successful read: the app passes the number of PAGES read (owner 2026-11-22: the trial counts
        pages). A paid licence is unlimited: its count is only kept for information."""
        docs = max(0, int(docs))
        if not docs:
            return
        d = self.store.load()
        today, _ = self._now(d)
        info = self._active(d, today)
        if info and info["ok"]:
            d["used"][info["lid"]] = int(d["used"].get(info["lid"], 0)) + docs
        else:
            d["trial_used"] = trial_used(d) + docs
            d["trial_size"] = TRIAL_DOCS
        d["last_seen"] = today.isoformat()
        self.store.save(d)

    def entry_check(self, info: dict, d: dict, real: dt.date, witness: bool = True):
        """Before accepting a key this PC has not activated yet: None if fine, else the French message.
        Keys made from RULE_FROM on: the PC date must be between the day the key was made and 3 days after.
        Every key (old ones too): Windows must not hold events on several days later than the PC date (a clock set
        back, after deleting FormScan's memory, to reuse an old key). real = the date of the PC now."""
        if info.get("kind") == KIND_RECHARGE or info["lid"] in d.get("activated", {}):
            return None
        made = info["issued"]
        other_user = info["lid"] in self.store.shared_activated()  # activated on this PC by another Windows user
        if made >= RULE_FROM and not other_user:
            if real < made:
                return (f"La date de ce PC ({real:%d/%m/%Y}) est fausse : ce code a été fait le {made:%d/%m/%Y}. "
                        "Corrigez la date de Windows (Paramètres > Heure et langue), puis entrez le code.")
            if real > made + dt.timedelta(days=ENTER_DAYS):
                return (f"Ce code a été fait le {made:%d/%m/%Y} : il devait être entré dans les {ENTER_DAYS} jours. "
                        f"Demandez un nouveau code sur WhatsApp au {SUPPORT}.")
        # Windows as a witness, in the 60 days after the key's entry deadline (and after today): a cheater who sets the
        # clock back to reuse an old key had his PC running on those days (the weeks after he got the key); an honest
        # customer with a fresh key cannot have events there (still the future), even if his clock once jumped years
        # ahead by mistake. A key made « sans contrôle Windows » by the owner skips it.
        start = max(real, made + dt.timedelta(days=ENTER_DAYS)) + dt.timedelta(days=1)
        skip = (info.get("serial", 0) >> 24) == NO_WITNESS_TAG and made >= RULE_FROM
        seen = clock_witness(start, start + dt.timedelta(days=WITNESS_SPAN)) if witness and not skip else None
        if seen and (seen[1] >= WITNESS_DAYS or seen[2] >= WITNESS_DAYS - 1):
            return (f"La date de ce PC ({real:%d/%m/%Y}) semble reculée : Windows a des traces jusqu'au "
                    f"{seen[0]:%d/%m/%Y}. Corrigez la date de Windows, puis entrez le code. "
                    f"Besoin d'aide : WhatsApp {SUPPORT}.")
        return None

    def activate(self, key: str) -> tuple[bool, str]:
        key = key if isinstance(key, str) else ""
        d = self.store.load()
        today, clock_back = self._now(d)
        real = self._today or dt.date.today()
        if clock_back:  # a FRESH key proves the real date (made by us within 3 days): it unblocks the PC
            fresh = check_key((key or "").strip(), self.cid, self.device, real)
            try:
                seen = dt.date.fromisoformat(d.get("last_seen", "2020-01-01"))
            except ValueError:
                seen = EPOCH
            made = fresh.get("issued") or EPOCH
            # FormScan itself already saw a date AFTER this key's 3 days (in the next weeks): the key is not fresh, the
            # clock was set back to its window (a cheater). A clock that jumped far ahead by mistake (2030) is not there.
            old = made + dt.timedelta(days=ENTER_DAYS) < seen <= made + dt.timedelta(days=ENTER_DAYS + WITNESS_SPAN)
            if not (fresh["ok"] and fresh.get("kind") == KIND_LICENSE and made >= RULE_FROM and not old
                    and made <= real <= made + dt.timedelta(days=ENTER_DAYS)
                    and self.entry_check(fresh, d, real) is None):  # Windows' window check too (it skips 2030)
                return False, "L'horloge du PC a été reculée : corrigez la date, puis entrez le code."
            d["last_seen"] = real.isoformat()  # the clock had jumped forward once: the fresh key sets it right
            today = real
        info = check_key((key or "").strip(), self.cid, self.device, today)
        if not info["ok"]:
            why = {"bad_format": "Ce code n'a pas le bon format.",
                   "bad_signature": "Ce code n'est pas valide.",
                   "other_customer": "Ce code a été fait pour un autre client.",
                   "other_pc": "Ce code a été fait pour un autre PC. Envoyez-nous le code de ce PC.",
                   "expired": "Ce code a expiré."}[info["reason"]]
            return False, why
        if info["kind"] == KIND_RECHARGE:
            return self._recharge(d, info, today)
        if d.get("key") and check_key(d["key"], self.cid, self.device, today).get("lid") == info["lid"]:
            return True, "Cette licence est déjà active."
        why = self.entry_check(info, d, real)
        if why:
            return False, why
        d["key"] = key.strip()
        d.setdefault("activated", {})[info["lid"]] = real.isoformat()  # typed again later on this PC: accepted
        self.store.mark_shared(info["lid"], real.isoformat())  # ... also by the other Windows users of this PC
        d["last_seen"] = max(d.get("last_seen", "2020-01-01"), today.isoformat())
        self.store.save(d)
        name = PLANS.get(info["plan"], PLANS[0])["name"]
        lot = "sans limite de factures" if (info["docs"] == 0 or PAID_UNLIMITED) else plural(info["docs"])
        return True, f"Licence activée : {name}, {lot}, jusqu'au {info['expires']:%d/%m/%Y}."

    def _recharge(self, d: dict, info: dict, today: dt.date) -> tuple[bool, str]:
        base = self._active(d, today)
        if not base or not base["ok"]:
            return False, "Une recharge s'ajoute à une licence active. Entrez d'abord le code de votre licence."
        if base["docs"] == 0 or PAID_UNLIMITED:
            return False, "Votre licence n'a pas de limite de factures : pas besoin de recharge."
        if info["lid"] in d["recharges"]:
            return False, "Cette recharge a déjà été ajoutée."
        if info["docs"] <= 0:
            return False, "Ce code n'est pas valide."
        d["recharges"].append(info["lid"])
        d["extra"][base["lid"]] = int(d["extra"].get(base["lid"], 0)) + info["docs"]
        d["last_seen"] = today.isoformat()
        self.store.save(d)
        left = self.status()["pages_left"]
        return True, f"Recharge ajoutée : +{plural(info['docs'])}. Il vous reste {plural(left or 0)}."
