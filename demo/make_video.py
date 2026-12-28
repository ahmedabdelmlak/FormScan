"""Documents for filming a test of the app (all fictional): invoices of several models, one model with many copies,
and forms. python demo/make_video.py <out_dir>"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import make_boxes as mb  # noqa: E402
import make_multi as mm  # noqa: E402
import make_variety as mv  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "video")
# (folder, function, number of copies, how many of the last copies are scanned)
PLAN = [
    ("Factures/1_Meme_modele_8_copies", mv.i_remise, 8, 3),
    ("Factures/2_Client_a_droite", mv.i_client_droite, 2, 0),
    ("Factures/3_Sans_grille", mv.i_sans_grille, 2, 1),
    ("Factures/4_Autres_libelles", mv.i_libelles, 2, 0),
    ("Factures/5_Grande_facture_4_tableaux", mm.i_grande, 2, 0),
    ("Factures/6_Photo_telephone", mv.i_photo, 1, 0),
    ("Formulaires/1_Fiche_patient", mv.f_patient, 3, 1),
    ("Formulaires/2_Demande_conge", mv.f_conge, 3, 0),
    ("Formulaires/3_Cases_a_cocher", lambda r: mb.f_cases(r), 3, 1),
    ("Formulaires/4_Rempli_a_la_main", mv.f_manuscrit, 2, 0),
]


def main():
    n = 0
    for k, (folder, fn, copies, scanned) in enumerate(PLAN):
        d = OUT / folder
        d.mkdir(parents=True, exist_ok=True)
        for c in range(copies):
            rng = random.Random(77000 + 100 * k + c)
            im, _ = fn(rng)
            if c >= copies - scanned:
                im = mv.scanned(im, rng)
            im.convert("RGB").save(d / f"copie_{c + 1:02d}.pdf", resolution=200)
            n += 1
    print("ok", n, "documents ->", OUT)


if __name__ == "__main__":
    main()
