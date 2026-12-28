"""Names and places database: correct a read value against Tunisian lists.

correct() returns (value, status, candidates):
  exact  - the read value is in the list
  auto   - one list entry is very close (1 letter per 5) and clearly the best: replaced
  ask    - a few entries are plausible: the model is asked to choose, looking at the image again
  keep   - nothing close: the value is kept as read (a name may simply not be in the list)
"""
import json
import re
import unicodedata
from pathlib import Path

LISTS = json.loads((Path(__file__).parent / "data" / "tn_lists.json").read_text(encoding="utf-8"))
FIELD_LIST = {"nom": "noms", "prenom": "prenoms", "ville": "lieux"}


def plain(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s)


def dist(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def drop_struck(v: str) -> str:
    """A crossed-out start is often read too: 'Bin Binsalah', '2642 26421822', '17/0 17/09/1996'.
    When the first words look like the beginning of what follows, keep only what follows."""
    toks = v.split()
    for i in range(1, len(toks)):
        left, right = plain(" ".join(toks[:i])), plain(" ".join(toks[i:]))
        if 2 <= len(left) < len(right) and dist(left, right[: len(left)]) <= max(0, len(left) // 3):
            return " ".join(toks[i:])
    return v


def correct(field: str, v: str):
    name = FIELD_LIST.get(field)
    if not name or not v.strip():
        return v, "keep", []
    entries = LISTS[name]
    p = plain(v)
    scored = sorted(((dist(p, plain(e)), e) for e in entries), key=lambda t: t[0])
    best_d, best = scored[0]
    if best_d == 0:
        return best, "exact", []
    second_d = scored[1][0] if len(scored) > 1 else 99
    if best_d <= max(1, len(plain(best)) // 5) and second_d > best_d:
        return best, "auto", []
    cands = [e for d, e in scored[:5] if d <= max(2, len(plain(e)) // 2)]
    return (v, "ask", cands) if cands else (v, "keep", [])


def fix_address(v: str) -> str:
    """Replace a street or neighbourhood name that is close to a known one (1 letter in 4)."""
    toks = v.split()
    for entry in sorted(LISTS["rues"] + LISTS["quartiers"], key=len, reverse=True):
        n = len(entry.split())
        pe = plain(entry)
        for i in range(0, len(toks) - n + 1):
            win = " ".join(toks[i:i + n])
            pw = plain(win)
            if pw != pe and dist(pw, pe) <= max(1, len(pe) // 4):
                toks[i:i + n] = entry.split()
                return fix_address(" ".join(toks))
    return " ".join(toks)
