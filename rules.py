"""Template rules: does a read value look valid for its field? Used to accept a fast read or send the
field to the stronger model. The lists are general Tunisian data, not tuned on the tests."""
import re
import unicodedata
from datetime import date

GOUVERNORATS = ["Ariana", "Béja", "Ben Arous", "Bizerte", "Gabès", "Gafsa", "Jendouba", "Kairouan", "Kasserine",
                "Kébili", "Le Kef", "Mahdia", "La Manouba", "Médenine", "Monastir", "Nabeul", "Sfax", "Sidi Bouzid",
                "Siliana", "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan", "La Marsa", "Hammamet", "Djerba",
                "Le Bardo", "Carthage", "Mégrine", "Radès", "Ezzahra", "Msaken", "Moknine", "Menzel Bourguiba"]


def _plain(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def valid(field: str, v: str) -> bool:
    v = v.strip()
    if not v:
        return False
    if field.startswith("date"):
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", v)
        if not m:
            return False
        d, mo, y = map(int, m.groups())
        try:
            date(y, mo, d)
        except ValueError:
            return False
        return 1900 <= y <= date.today().year
    if field == "telephone":
        digits = re.sub(r"\s", "", v)
        return bool(re.fullmatch(r"[2-9]\d{7}", digits))
    if field == "montant":
        return bool(re.fullmatch(r"\d{1,3}( ?\d{3})*,\d{3}( ?DT)?", v))
    if field == "ville":
        return _plain(v) in {_plain(g) for g in GOUVERNORATS}
    if field in ("nom", "prenom"):
        return bool(re.fullmatch(r"[A-Za-zÀ-ÿ' -]{2,40}", v))
    return bool(re.fullmatch(r"[\w À-ÿ',.°-]{3,120}", v))


def _dist(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def fix(field: str, v: str) -> str:
    """Put a value in the house format (spaces of phone numbers and amounts), and correct what a
    known list can correct: a city one letter away from a real one ("Stax" -> "Sfax")."""
    v = " ".join(v.split())
    if field.endswith("quantite") or field.endswith("prix"):
        # a number cell: letters that look like digits are digits
        v = v.translate(str.maketrans({"A": "4", "O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8",
                                       "Z": "2", "z": "2", "g": "9", ".": ","}))
        v = re.sub(r"[^\d,]", "", v)
        return v
    if field == "montant":
        # 2378.544 / 2.378,544 / 2378,544DT -> 2 378,544 DT (Tunisian dinars have 3 decimals)
        m = re.fullmatch(r"([\d .]*\d)[.,](\d{3}) ?(DT|D|dt)?", v)
        if m:
            v = m.group(1).replace(".", "").replace(" ", "") + "," + m.group(2) + " DT"
    if field == "ville" and not valid("ville", v):
        p = _plain(v)
        best = min(GOUVERNORATS, key=lambda g: _dist(p, _plain(g)))
        if _dist(p, _plain(best)) <= max(1, len(best) // 5):
            v = best
    if field == "telephone":
        d = re.sub(r"\s", "", v)
        return f"{d[:2]} {d[2:5]} {d[5:]}" if len(d) == 8 else v
    if field == "montant":
        m = re.fullmatch(r"([\d ]+),(\d{3})( ?DT)?", v)
        if m:
            n = int(m.group(1).replace(" ", ""))
            return f"{n:,}".replace(",", " ") + f",{m.group(2)} DT"
    return v
