"""Tilted documents (owner 2026-11-21: « documents tilted right and left, more than 5° up to 30°, tests on the GPU »).
A sheet put crooked in a scanner: the page is turned, the corners are white (no sheet edge to find). Nothing real.
python demo/make_tilt.py -> demo/inclinees/<layout>/copie_0N.pdf + truth.json   (test: tools/test_labels.py F gpu inclinees)

PIL turns counter-clockwise for a positive angle: + = tilted to the LEFT, - = tilted to the RIGHT.
T1_Facture_droite    1st straight, then -7°, -12°, -20°, -30°
T2_Facture_gauche    1st straight, then +7°, +12°, +20°, +30°
T3_Facture_1re_penchee  the 1st itself tilted +15°, then -10°, +25°, -30°
T4_Fiche_droite / T5_Fiche_gauche / T6_Fiche_1re_penchee   the same with a form
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from make_form_labels import rares as fiche  # noqa: E402
from make_labels import rares as facture  # noqa: E402
from make_variety import scanned  # noqa: E402

OUT = Path(__file__).parent / "inclinees"
PLANS = {"T1_Facture_droite": (facture, [0, -7, -12, -20, -30]),
         "T2_Facture_gauche": (facture, [0, 7, 12, 20, 30]),
         "T3_Facture_1re_penchee": (facture, [15, -10, 25, -30]),
         "T4_Fiche_droite": (fiche, [0, -7, -12, -20, -30]),
         "T5_Fiche_gauche": (fiche, [0, 7, 12, 20, 30]),
         "T6_Fiche_1re_penchee": (fiche, [15, -10, 25, -30])}


def tilt(im, angle, rng):
    im = scanned(im.convert("RGB"), rng)  # a scan: a little blur and dust
    if angle:
        im = im.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(252, 252, 250))
    return im


def main():
    truth = {}
    for k, (folder, (fn, angles)) in enumerate(PLANS.items()):
        dd = OUT / folder
        dd.mkdir(parents=True, exist_ok=True)
        for c, a in enumerate(angles):
            rng = random.Random(98000 + 100 * k + c)
            im, tr = fn(rng)
            name = f"copie_{c + 1:02d}"
            tilt(im, a, rng).save(dd / f"{name}.pdf", resolution=200)
            tr["angle"] = a
            truth[f"{folder}/{name}"] = tr
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok ->", OUT)


if __name__ == "__main__":
    main()
