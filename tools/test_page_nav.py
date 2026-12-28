"""Owner 2026-11-22: on the check screen, a document of several pages gets ‹ Page 1 / 3 › to look at its other pages.
Page 1 keeps the bands, the places and the drawing; pages 2, 3… are shown to look at (zoom / move), a value clicked in
the lists brings page 1 back. A one-page document shows no buttons. No AI.
Run: QT_QPA_PLATFORM=offscreen python tools/test_page_nav.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="pages_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0055", SCAN_SHOT="1",
                  SCAN_AUTO_DIR=str(tmp / "models"), SCAN_NO_OPTIM="1")
from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import auto_app  # noqa: E402
import factures_app as fa  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail, flush=True)


app = QApplication.instance() or QApplication(sys.argv)
fa.apply_theme(app)
app.setStyleSheet(fa.QSS)
from PySide6.QtGui import QFont  # noqa: E402
app.setFont(QFont("Segoe UI", 12))
fa.Window = auto_app.Window
fa.PageCountDialog.ask = lambda self: self.value()  # no dialog waits on screen
W = auto_app.Window()
W.resize(1400, 900)
W.move(-30000, -30000)  # never on the user's screen when run with the real Windows look
W.show()


def page(text, size=(620, 877)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    d.text((40, 40), text, fill="black")
    for y in range(100, 820, 30):
        d.text((40, y), f"{text} ligne {y}", fill="black")
    return im


pdf = tmp / "facture_3_pages.pdf"
imgs = [page("PAGE UN"), page("PAGE DEUX", (877, 620)), page("PAGE TROIS")]  # page 2 in landscape
imgs[0].save(pdf, save_all=True, append_images=imgs[1:], resolution=75)
first = tmp / "p1.png"
imgs[0].save(first)
W.jobs = [fa.job_of([(str(pdf), 0), (str(pdf), 1), (str(pdf), 2)])]
W.prop = {"kind": "invoice", "page_path": str(first), "cuts": [0.2, 0.6, 0.8]}
W.go(0)
W.show_view_page(0)
app.processEvents()
cv = W.cut_view
check("3 pages : les boutons ‹ › sont là", W.page_nav.isVisibleTo(W) and W.page_label.text().startswith("Page 1 / 3"),
      W.page_label.text())
check("page 1 : ‹ grisé, › actif", not W.page_prev.isEnabled() and W.page_next.isEnabled())
check("page 1 : les bandes et les lignes de découpe", len(cv.handles) == 3 and not cv.view_only)
W.grab().save(str(Path(os.environ.get("SHOT_DIR", tmp)) / "pages_page1.png"))
W.page_next.click()
app.processEvents()
W.grab().save(str(Path(os.environ.get("SHOT_DIR", tmp)) / "pages_page2.png"))
check("› : page 2 affichée (en paysage, comme sur le papier)", W.view_page == 1 and cv.W > cv.H and cv.view_only,
      (W.view_page, cv.W, cv.H))
check("page 2 : pas de bandes ni de lignes", not cv.handles and not cv.bands)
check("page 2 : le texte dit « vue seulement »", "Page 2 / 3" in W.page_label.text() and "vue seulement" in W.page_label.text())
clicks = []
cv.clicked.connect(lambda x, y: clicks.append((x, y)))
cv.press = (cv.mapFromScene(10, 10), 0, 0)
cv.panning = False
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

ev = QMouseEvent(QEvent.MouseButtonRelease, QPointF(10, 10), QPointF(10, 10), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
QApplication.sendEvent(cv.viewport(), ev)
check("page 2 : un clic ne choisit pas une valeur de la page 1", clicks == [])
cv.show_hover([0.1, 0.1, 0.3, 0.2])
check("page 2 : le survol d'une valeur ne dessine rien (les places sont sur la page 1)",
      cv.hover is None or not cv.hover.isVisible())
W.page_next.click()
app.processEvents()
check("› : page 3, › grisé", W.view_page == 2 and not W.page_next.isEnabled() and W.page_prev.isEnabled())
W.page_next.click()
check("› sur la dernière page : rien ne change", W.view_page == 2)
W.page_prev.click()
W.page_prev.click()
app.processEvents()
check("‹ ‹ : retour page 1 avec ses lignes", W.view_page == 0 and len(cv.handles) == 3 and not cv.view_only)
W.show_view_page(2)
app.processEvents()
cv.highlight([0.1, 0.1, 0.4, 0.2])
app.processEvents()
check("une valeur cliquée dans les listes sur la page 3 : retour à la page 1, la valeur s'allume",
      W.view_page == 0 and not cv.view_only and cv.hl is not None and cv.hl.isVisible(), W.view_page)
W.show_view_page(1)
W.pick_on_page()
app.processEvents()
check("« ✚ Sur la page » depuis la page 2 : on dessine sur la page 1", W.view_page == 0 and cv.select_mode)
cv.select_mode = False
W.show_view_page(1)
check("aller sur une autre page arrête un dessin commencé", not cv.select_mode)

# a one-page document: no buttons
W.jobs = [(str(first), 0)]
W.show_view_page(0)
app.processEvents()
check("1 page : pas de boutons ‹ ›", not W.page_nav.isVisibleTo(W))
# a form of 2 pages: also the buttons (forms have no bands)
W.jobs = [fa.job_of([(str(pdf), 0), (str(pdf), 2)])]
W.prop = {"kind": "form", "page_path": str(first), "cuts": []}
W.show_view_page(0)
app.processEvents()
check("formulaire de 2 pages : ‹ Page 1 / 2 ›", W.page_nav.isVisibleTo(W) and W.page_label.text().startswith("Page 1 / 2"))
W.page_next.click()
app.processEvents()
check("formulaire : › page 2", W.view_page == 1 and cv.view_only)
W.pick_start(None)
app.processEvents()
check("nouveau modèle : les boutons disparaissent", not W.page_nav.isVisibleTo(W))

print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"), flush=True)
os._exit(1 if fails else 0)
