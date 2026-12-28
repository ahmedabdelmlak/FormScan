"""Vendor tool: a picture of every message / dialog the user can see (for the video and the guide).
Windows are placed far outside every screen (never visible), no engine is started, no file of the user is touched.
python tools/message_shots.py <out dir>"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(SCAN_SHOT="1", SCAN_DEVICE="A1B2-C3D4-E5F6-0718", SCAN_FAKE_RAM_GB="4",
                  SCAN_STATE_DIR=str(ROOT / "dist_exe" / "_shots_state"), QT_SCALE_FACTOR="1.4")
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

import auto_app as aa  # noqa: E402
import factures_app as fa  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
from PySide6.QtGui import QFontDatabase  # noqa: E402
for _f in ("segoeui", "segoeuib", "segoeuii", "seguisym", "seguiemj", "consola", "consolab", "arial", "arialbd"):  # offscreen has no fonts of its own
    QFontDatabase.addApplicationFont(rf"C:\Windows\Fonts\{_f}.ttf")
app.setFont(QFont("Segoe UI", 12))
made = []
NAME = [""]


def snap(w, name=None):
    name = name or NAME[0]
    w.adjustSize()
    w.move(-30000, -30000)  # shown far outside every screen: nothing appears for the user
    w.show()
    app.processEvents()
    lay = w.layout()
    if lay is not None and not isinstance(w, QMessageBox):  # wrapped texts: the height depends on the width
        for _ in range(2):
            lay.activate()
            wd = max(w.width(), w.sizeHint().width())
            h = max(lay.totalHeightForWidth(wd) if lay.hasHeightForWidth() else 0, lay.minimumSize().height(), w.sizeHint().height())
            w.resize(wd, h)
            app.processEvents()
    w.grab().save(str(OUT / f"{name}.png"))
    w.hide()
    made.append(name)


def box(parent, title, text, icon, buttons, name):
    b = QMessageBox(parent)
    b.setWindowTitle(title)
    b.setText(text)
    b.setIcon(icon)
    for t, role in buttons:
        b.addButton(t, role)
    snap(b, name)


# every blocking call is replaced by "take the picture and answer Yes / the first button"
def fake_exec(self):
    snap(self)
    return 1


_show = QMessageBox.show
QMessageBox.show = lambda self: (self.move(-30000, -30000), _show(self))[1]  # a box that shows itself stays off screen too
QDialog.exec = fake_exec
QMessageBox.exec = fake_exec


def make_static(kind, icon):
    def f(parent, title, text, *a, **k):
        btns = [("Oui", QMessageBox.YesRole), ("Non", QMessageBox.NoRole)] if kind == "question" else [("OK", QMessageBox.AcceptRole)]
        box(parent, title, text, icon, btns, NAME[0])
        return QMessageBox.Yes
    return staticmethod(f)


for kind, icon in (("information", QMessageBox.Information), ("warning", QMessageBox.Warning),
                   ("critical", QMessageBox.Critical), ("question", QMessageBox.Question)):
    setattr(QMessageBox, kind, make_static(kind, icon))

# ---- 1. PC too small (RAM): the shipped app holds only the 4B engine -> more than 7.5 Go needed
import hardware  # noqa: E402
hardware.min_ram_gb = lambda: hardware.MIN_4B_GB
for gb, nm in ((4, "01_ram_insuffisante_4Go"), (6, "02_ram_insuffisante_6Go")):
    os.environ["SCAN_FAKE_RAM_GB"] = str(gb)
    NAME[0] = nm
    try:
        fa.check_pc_or_quit()
    except SystemExit:
        pass
os.environ["SCAN_FAKE_RAM_GB"] = "8"

w = aa.Window()
w.resize(1380, 900)
w.ready_model = {"kind": "invoice"}  # the window talks about "factures" (not "factures ou formulaires")
w.stack.setCurrentIndex(1)
state = {"device": "A1B2-C3D4-E5F6-0718", "customer": "", "expires": None, "pages_left": 20, "mode": "trial", "can_read": True,
         "reason": "", "clock_back": False, "total": 20, "used": 0, "plan": "",
         "message": "Essai gratuit : 30 pages restantes sur 30"}


class FakeLic:
    def __init__(self, st, answer=(False, "")):
        self.st, self.answer = st, answer

    def status(self):
        return dict(self.st)

    def activate(self, key):
        return self.answer


# ---- 2. not enough free memory (engine start)
NAME[0] = "03_memoire_libre_insuffisante"
fa.MemoryDialog(w, {}, 6.5, 3.2, [("Google Chrome", 2.4), ("Microsoft Excel", 0.9), ("Microsoft Teams", 0.7)],
                None).exec()  # the shipped app holds only the 4B model: no "lighter model" button
NAME[0] = "04_memoire_libre_aucun_programme"
fa.MemoryDialog(w, {}, 6.5, 2.1, [], None).exec()

# ---- 3. licence window in every state
OVER = {**state, "mode": "blocked", "can_read": False, "pages_left": 0, "reason": "trial_over",
        "message": "L'essai gratuit est terminé. Entrez le code de licence pour continuer."}
KEY = "SF-ABCDEF-GHIJKL-MNOPQR"
lic_states = [
    ("05_licence_essai_gratuit", state, "", (False, "")),
    ("06_licence_essai_termine_code_faux", OVER, KEY, (False, "Ce code n'est pas valide.")),
    ("07_licence_code_autre_pc", OVER, KEY, (False, "Ce code a été fait pour un autre PC. Envoyez-nous le code de ce PC.")),
    ("08_licence_activee", {**state, "mode": "licensed", "pages_left": None, "total": None, "plan": "1 an",
                            "message": "1 an — valable jusqu'au 18/11/2027"}, KEY,
     (True, "Licence activée : 1 an, sans limite de factures, jusqu'au 18/11/2027.")),
    ("09_licence_expiree", {**state, "mode": "blocked", "can_read": False, "pages_left": 0, "reason": "expired",
                            "message": "La licence a expiré le 18/11/2026. Demandez un nouveau code."}, "", (False, "")),
    ("10_licence_horloge_reculee", {**state, "mode": "blocked", "can_read": False, "pages_left": 0, "reason": "clock",
                                    "message": "L'horloge du PC a été reculée : corrigez la date."}, "", (False, "")),
]  # 11 (invoices used up) and 12 (recharge) removed 2026-11-19: a paid licence has no invoice limit
for nm, st, key, ans in lic_states:
    d = fa.LicenseDialog(FakeLic(st, ans), w)
    if key:
        d.key.setPlainText(key)
        d.activate()
    snap(d, nm)

# ---- 4. how many documents may be read
w.lic = FakeLic(state)
NAME[0] = "13_essai_gratuit_dossier_trop_grand"
_pg = OUT / "_page_vide.png"  # 30 one-page invoices in the list, 7 free pages left (as the real app asks it)
from PIL import Image as _Im  # noqa: E402
_Im.new("RGB", (60, 80), "white").save(_pg)
_jobs_before = getattr(w, "jobs", [])
w.jobs = [(str(_pg), 0)] * 30
w.ask_trial({"left": 7, "n": 30})
w.jobs = _jobs_before
_pg.unlink(missing_ok=True)
NAME[0] = "15_lecture_arretee_licence_epuisee"
QMessageBox.information(w, "Licence", "Les pages gratuites de l'essai sont épuisées.\n"
                        "8 factures lues. Entrez un code de licence pour lire la suite.\n\n"
                        f"Pour obtenir votre code : {fa.SUPPORT_PHONE} (WhatsApp ou appel).")

# ---- 5. pages
w.model = {"kind": "invoice", "id": "x", "title": "Sigma"}
w.doc_pages = 3
w.jobs = [(f"facture{i}.pdf", 0) for i in range(5)]
NAME[0] = "16_pages_manquantes"
w.ask_short_docs([1, 3])
w.order_answer = "timeout"
w.show_order_report(["facture 2 : la page 2 est avant la page 1", "facture 4 : il manque la page 3"])
app.processEvents()  # the box shows itself, as in the app: no resizing here
w.order_report_box.grab().save(str(OUT / "17_pages_mal_rangees.png"))
print("box size", w.order_report_box.size())
w.order_report_box.close()

# ---- 6. type of document + number of pages (new model)
snap(fa.PageCountDialog(w, n=6, kind="invoice", ask_kind=True), "18_type_facture_ou_formulaire")
snap(fa.PageCountDialog(w, n=6, kind="invoice", ask_kind=False), "19_combien_de_pages_par_facture")

# ---- 7. save
w.results = [{"header": {}, "lines": [], "totals": {}, "flags": {}, "file": f"facture{i}.pdf", "page": 1} for i in range(8)]
w.model = {"kind": "invoice", "id": "sigma", "title": "Sigma", "columns": [{"key": "a", "name": "Article"}], "header": [], "totals": []}
NAME[0] = "20_enregistrer_un_ou_plusieurs_fichiers"
w.save()
box(w, "Enregistré", "Le fichier est prêt :\nC:\\Users\\Nom\\Documents\\factures_sigma_2026-11-18_1430.xlsx", QMessageBox.Information,
    [("Ouvrir le fichier", QMessageBox.AcceptRole), ("Ouvrir le dossier", QMessageBox.ActionRole), ("Fermer", QMessageBox.RejectRole)],
    "21_fichier_pret")
box(w, "Enregistré", "8 fichiers sont prêts, un par document, dans le dossier :\nC:\\Users\\Nom\\Documents\\sigma_2026-11-18_1430",
    QMessageBox.Information, [("Ouvrir le dossier", QMessageBox.AcceptRole), ("Fermer", QMessageBox.RejectRole)],
    "22_fichiers_prets_un_par_document")
box(w, "Fichier ouvert", "Ce fichier est ouvert dans un autre programme. Fermez-le puis réessayez.", QMessageBox.Warning,
    [("OK", QMessageBox.AcceptRole)], "23_fichier_ouvert_ailleurs")

# ---- 8. everyday questions and errors
NAME[0] = "24_nouvelle_lecture"
w.new_batch()
NAME[0] = "25_quitter_pendant_la_lecture"
QMessageBox.question(w, "Quitter", "Une lecture est en cours. Quitter quand même ? Les pages déjà lues seront perdues.")
NAME[0] = "26_supprimer_modele"
QMessageBox.question(w, "Supprimer", "Supprimer le modèle « Sigma équipements » ?")
NAME[0] = "27_modele_garde"
QMessageBox.information(w, "Modèle gardé", "Ce modèle est enregistré : il apparaîtra sur la page d'accueil.")
NAME[0] = "28_raccourci_bureau"
QMessageBox.question(w, "FormScan", "Créer un raccourci FormScan sur le Bureau ?")
NAME[0] = "29_premiere_facture_illisible"
w.prop = {"x": 1}
w.on_proposed({"error": "image vide ou illisible"})
NAME[0] = "30_verification_ia_rien_de_plus"
QMessageBox.information(w, "Vérification", "✔  L'IA ne voit rien de plus sur la page : tout est pris.")
NAME[0] = "31_verification_ia_impossible"
w.on_page_checked({"error": "le moteur ne répond pas"})
NAME[0] = "32_moteur_impossible_a_demarrer"
_data = fa.DATA  # the picture goes in the user guide: a neutral path, never the vendor's own user name
fa.DATA = Path(r"C:\Users\Nom\AppData\Local\FormScan")
w.on_failed("Mémoire insuffisante pour charger le modèle.")
fa.DATA = _data
NAME[0] = "33_erreur_inattendue"
QMessageBox.critical(None, "FormScan", "Une erreur inattendue s'est produite :\nlist index out of range\n\n"
                     "Détails enregistrés dans :\nC:\\Users\\Nom\\AppData\\Local\\FormScan\\formscan.log")
print(len(made), "images ->", OUT)
