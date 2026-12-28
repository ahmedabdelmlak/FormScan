"""All the FormScan reading tests in one command, several at once on the GPU (owner 2026-11-21: « 40 minutes is too long »).
Each test starts its own AI server on a free port, in its own temporary folders (never the real licence or models),
windows hidden. At the end: one table, what is expected, what was found, OK / FAUX.

python tools/run_all_tests.py            RAPIDE: the hardest layout of each set + multi-page window (about 10 min)
python tools/run_all_tests.py complet    everything (all layouts, stamps, 100 invoices, variety, multi-page, drawing,
                                         big comparison): before building the exe (about 40 min)
python tools/run_all_tests.py -j 2       jobs at the same time (default 1: measured 2026-11-21, 4 at once on one GPU
                                         took the same 40 min, each job 4x slower; the comparison then never ended)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
SETS = {"": "libelles", "form": "libelles_form", "bizarre": "bizarre", "faibles": "faibles",
        "inclinees": "inclinees", "tampons": "tampons", "tampons2": "tampons2"}
# the quick check: per set, the layouts that broke before (a change that breaks something usually breaks these)
QUICK = {"1_Abreviations", "6_Sans_deux_points", "F6_Pointilles", "F7_Phrases", "W2_Facture_melange",
         "K4_Bilingue", "K8_Scan_abime", "T3_Facture_1re_penchee", "S5_Fiche_rond", "G2_Facture_gris_plusieurs"}
DRAW = Path.home() / "OneDrive/Desktop/New folder/paipertopc/Test_video/Factures/1_Meme_modele_8_copies"
# compare_lfm totals before today's work (owner's reference): a lower number is a step back
COMPARE_REF = {"infos": 256, "totaux": 100, "cases": 42, "positions": 20}


def jobs(quick):
    out = []
    for arg, folder in SETS.items():  # one job per layout: short jobs share the GPU better than one long one per set
        if not (ROOT / "demo" / folder).exists():
            continue
        for d in sorted(p for p in (ROOT / "demo" / folder).iterdir() if p.is_dir()):
            if quick and d.name not in QUICK:
                continue
            out.append(("labels", f"{arg or 'factures'}/{d.name}",
                        [PY, "tools/test_labels.py", "F", "gpu"] + ([arg] if arg else []) + [d.name]))
    out.append(("window_multi", "fenêtre multi-pages", [PY, "tools/test_multipage.py"]))
    if quick:
        return out
    out += [("t100", "100 factures", [PY, "tools/test_100.py", "F", "gpu"]),
            ("variety", "variété A/B/C", [PY, "tools/real_variety_test.py"]),
            ("real_multi", "multi-pages réel", [PY, "tools/real_multipage_test.py"])]
    if DRAW.exists():
        out.append(("draw", "colonne dessinée", [PY, "tools/test_draw.py", str(DRAW), "F", "gpu"]))
    out.append(("compare", "grande comparaison", [PY, "tools/compare_lfm.py", "lfm3vl@gpu"]))
    return out


def run(kind, name, cmd):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8",
               SCAN_STATE_DIR=tempfile.mkdtemp(prefix="rt_state_"), SCAN_AUTO_DIR=tempfile.mkdtemp(prefix="rt_auto_"))
    t = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=2400)
        text = p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        text = (e.stdout or "") if isinstance(e.stdout, str) else ""
        text += "\nTIMEOUT"
    return kind, name, text, time.perf_counter() - t


def nums(pattern, text):
    m = re.search(pattern, text)
    return [int(x) for x in m.groups()] if m else None


def judge(kind, name, text):
    """(ok, short result) for one job."""
    if "TIMEOUT" in text:
        return False, "trop long (arrêté)"
    if kind == "labels":
        a = nums(r"libellé imprimé : (\d+)/(\d+) · valeurs lues justes : (\d+)/(\d+) · noms des totaux imprimés : "
                 r"(\d+)/(\d+) · montants justes : (\d+)/(\d+)", text)
        b = nums(r"marquées « à vérifier » : (\d+) · erreurs Python : (\d+) · erreurs NON colorées : (\d+)", text)
        if not a or not b:
            return False, "pas de résultat"
        stamps = name.startswith(("tampons/", "tampons2/"))
        # on stamps a wrong value is allowed if it is coloured; elsewhere everything right and nothing coloured
        ok = b[1] == 0 and b[2] == 0 and (stamps or (a[0] == a[1] and a[2] == a[3] and a[4] == a[5] and a[6] == a[7]
                                                    and b[0] == 0))
        return ok, (f"noms {a[0]}/{a[1]} · valeurs {a[2]}/{a[3]} · totaux {a[4]}/{a[5]} · montants {a[6]}/{a[7]}"
                    f" · marquées {b[0]} · non colorées {b[2]}"), a + b
    if kind == "t100":
        a = nums(r"N° (\d+)/(\d+) · Total TTC (\d+)/(\d+) · Total HT (\d+)/(\d+)", text)
        f = nums(r"marquées « à vérifier »\s*: (\d+)", text)
        e = nums(r"erreurs Python\s*: (\d+)", text)
        if not a or f is None or e is None:
            return False, "pas de résultat"
        return (a[0] == a[1] and a[2] == a[3] and a[4] == a[5] and f[0] == 0 and e[0] == 0,
                f"N° {a[0]}/{a[1]} · TTC {a[2]}/{a[3]} · HT {a[4]}/{a[5]} · marquées {f[0]} · erreurs {e[0]}")
    if kind == "variety":
        rows = [ln for ln in text.splitlines() if re.match(r"(facture|formulaire)_\w+\s{2,}", ln)]
        bad = [ln.split()[0] for ln in rows if ("facture" in ln.split()[0] and ln.count("PARFAIT") < 2)
               or any(int(x) != int(y) for x, y in re.findall(r"(\d+)/(\d+) infos", ln))]
        return bool(rows) and not bad, (f"{len(rows) - len(bad)}/{len(rows)} modèles parfaits"
                                        + (f" · faux : {', '.join(bad)}" if bad else ""))
    if kind in ("real_multi", "window_multi"):
        e = nums(r"échecs\s*:\s*(\d+)", text)
        return (e is not None and e[0] == 0), ("pas de résultat" if e is None else f"échecs {e[0]}")
    if kind == "draw":
        marks = [int(x) for x in re.findall(r"\|\s*(\d+) à vérifier", text)]
        return bool(marks) and not any(marks), f"{len(marks)} copies · marquées {sum(1 for m in marks if m)}"
    if kind == "compare":
        got = {}
        for key in COMPARE_REF:
            m = re.search(rf"TOTAL {key}\s+(\d+)/(\d+)", text)
            if m:
                got[key] = int(m.group(1))
        if len(got) < len(COMPARE_REF):
            return False, "pas de résultat"
        worse = [f"{k} {got[k]} (avant {v})" for k, v in COMPARE_REF.items() if got[k] < v]
        return not worse, " · ".join(f"{k} {got[k]}" for k in COMPARE_REF) + (" · MOINS : " + ", ".join(worse) if worse else "")
    return False, "?"


def main():
    args = sys.argv[1:]
    quick = "complet" not in args
    n = int(args[args.index("-j") + 1]) if "-j" in args else 1
    todo = jobs(quick)
    cmp_file = ROOT / "demo" / "out" / "compare_lfm.json"
    backup = None
    if any(k == "compare" for k, _, _ in todo) and cmp_file.exists():  # the comparison rewrites its reference file
        backup = Path(tempfile.mkdtemp()) / "compare_lfm.json"
        shutil.copy(cmp_file, backup)
    logs = Path(tempfile.mkdtemp(prefix="formscan_tests_"))
    t0 = time.perf_counter()
    print(f"{len(todo)} tests, {n} à la fois sur la carte graphique · journaux : {logs}", flush=True)
    results = []
    try:
        with ThreadPoolExecutor(n) as pool:
            # the longest first: the comparison and the 100 invoices must not start last
            order = sorted(todo, key=lambda j: {"compare": 0, "t100": 1, "variety": 2}.get(j[0], 3))
            futs = [pool.submit(run, *j) for j in order]
            for f in as_completed(futs):
                kind, name, text, sec = f.result()
                (logs / (re.sub(r"[^\w.-]+", "_", name) + ".txt")).write_text(text, encoding="utf-8")
                ok, what = judge(kind, name, text)[:2]
                results.append((kind, name, ok, what, sec))
                print(f"  [{time.perf_counter() - t0:5.0f} s] {'OK  ' if ok else 'FAUX'} {name:40} {what}", flush=True)
    finally:
        if backup:
            shutil.copy(backup, cmp_file)
    # one line per label set (its layouts added up), then the other tests
    print("\n" + "=" * 110)
    sums = {}
    for kind, name, ok, what, sec in results:
        if kind == "labels":
            s = sums.setdefault(name.split("/")[0], {"ok": True, "v": [0] * 11})
            s["ok"] &= ok
    for kind, name, ok, what, sec in results:
        if kind == "labels":
            text = (logs / (re.sub(r"[^\w.-]+", "_", name) + ".txt")).read_text(encoding="utf-8")
            r = judge(kind, name, text)
            if len(r) > 2:
                s = sums[name.split("/")[0]]
                s["v"] = [x + y for x, y in zip(s["v"], r[2])]
    for set_name, s in sums.items():
        v = s["v"]
        print(f"{'OK  ' if s['ok'] else 'FAUX'} {set_name:12} noms {v[0]}/{v[1]} · valeurs {v[2]}/{v[3]} · totaux {v[4]}/{v[5]}"
              f" · montants {v[6]}/{v[7]} · marquées {v[8]} · erreurs NON colorées {v[10]}")
    for kind, name, ok, what, sec in sorted(results, key=lambda r: r[1]):
        if kind != "labels":
            print(f"{'OK  ' if ok else 'FAUX'} {name:20} {what}")
    bad = [r for r in results if not r[2]]
    print("=" * 110)
    print(f"{'TOUT EST BON' if not bad else str(len(bad)) + ' test(s) FAUX : ' + ', '.join(r[1] for r in bad)}"
          f" · durée {(time.perf_counter() - t0) / 60:.1f} min · journaux : {logs}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
