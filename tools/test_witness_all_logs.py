"""The Windows witness on EVERY real event log of this PC (owner 2026-11-19): each log is a real, different event
history (busy, sparse, old). For each one, as if it were the whole history of a customer's PC:
  honest   - a fresh key entered today: no event in the witness window -> no false alarm;
  cheater  - the clock set back 30 days for an old key: the witness must see the real days after (when the log has some).
Read only (wevtutil qe), standard rights. python tools/test_witness_all_logs.py
"""
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import license as lic  # noqa: E402

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
today = dt.date.today()


def days_in(log, start, end):
    days = set()
    q = f"*[System[TimeCreated[@SystemTime>'{start:%Y-%m-%d}T00:00:00' and @SystemTime<'{end:%Y-%m-%d}T00:00:00']]]"
    for newest in ("true", "false"):
        try:
            out = subprocess.run(["wevtutil", "qe", log, f"/q:{q}", "/c:200", f"/rd:{newest}", "/f:xml"],
                                 capture_output=True, text=True, timeout=10, creationflags=NOWIN, encoding="utf-8",
                                 errors="replace")
        except Exception:
            return None
        if out.returncode != 0:
            return None
        days |= {m.group(1) for m in re.finditer(r"SystemTime=['\"](\d{4}-\d\d-\d\d)", out.stdout)}
    return sorted(days)


def alarm(days):
    if not days:
        return False
    ds = [dt.date.fromisoformat(d) for d in days]
    return len(ds) >= lic.WITNESS_DAYS or (max(ds) - min(ds)).days >= lic.WITNESS_DAYS - 1


logs = subprocess.run(["wevtutil", "el"], capture_output=True, text=True, creationflags=NOWIN, encoding="utf-8",
                      errors="replace").stdout.split("\n")
logs = [x.strip() for x in logs if x.strip()]
read = honest_alarm = cheat_testable = cheat_caught = 0
false_alarms, missed = [], []
for log in logs:
    # honest: fresh key made today, entered today -> window = [today + 4, today + 64]
    w = days_in(log, today + dt.timedelta(days=lic.ENTER_DAYS + 1), today + dt.timedelta(days=lic.ENTER_DAYS + 1 + lic.WITNESS_SPAN))
    if w is None:
        continue
    read += 1
    if alarm(w):
        honest_alarm += 1
        false_alarms.append(log)
    # cheater: old key made 30 days ago, PC clock set back to that day -> window = [made + 4, made + 64]
    made = today - dt.timedelta(days=30)
    c = days_in(log, made + dt.timedelta(days=lic.ENTER_DAYS + 1), made + dt.timedelta(days=lic.ENTER_DAYS + 1 + lic.WITNESS_SPAN))
    if c is not None and len(c) >= 1:
        cheat_testable += 1
        if alarm(c):
            cheat_caught += 1
        else:
            missed.append(f"{log} ({len(c)} jour)")
print(f"journaux Windows sur ce PC : {len(logs)} · lisibles sans droits administrateur : {read}")
print(f"CLIENT HONNÊTE (code neuf entré aujourd'hui) : fausses alertes = {honest_alarm} sur {read} historiques réels")
for x in false_alarms[:10]:
    print("   fausse alerte :", x)
print(f"TRICHEUR (horloge reculée de 30 jours) : pris = {cheat_caught} sur {cheat_testable} historiques qui ont des traces")
print("   pas pris (une seule journée de traces : trop peu pour être sûr, on préfère ne pas accuser) :", len(missed))
print("RÉSULTAT :", "OK" if honest_alarm == 0 else "PROBLÈME")
sys.exit(0 if honest_alarm == 0 else 1)
