"""Owner 2026-11-22: in the page view of the check screen (CutView) and the results screen (ImageView):
- the wheel zooms where the MOUSE is (the point under the mouse stays under it), not in the middle;
- click held + move: the page follows the mouse freely; a plain click still picks the value there;
- zoom stays between half the whole page and 8 times it; double-click = whole page again; the band lines still move.
Run: QT_QPA_PLATFORM=offscreen python tools/test_page_view.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
tmp = Path(tempfile.mkdtemp(prefix="vue_"))
os.environ.update(SCAN_STATE_DIR=str(tmp / "state"), SCAN_DEVICE="AAAA-BBBB-CCCC-0044", SCAN_SHOT="1",
                  SCAN_NO_OPTIM="1")
from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import auto_app  # noqa: E402
import factures_app as fa  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print("OK  " if cond else "FAIL", name, "" if cond else detail, flush=True)


app = QApplication.instance() or QApplication(sys.argv)
page = tmp / "page.png"
im = Image.new("RGB", (1240, 1754), "white")
d = ImageDraw.Draw(im)
for y in range(80, 1700, 60):
    d.text((80, y), f"ligne {y} ........ 1 254,600", fill="black")
im.save(page)


def mouse(view, kind, pos, button=Qt.LeftButton, buttons=None):
    p = QPointF(pos)
    ev = QMouseEvent(kind, p, view.viewport().mapToGlobal(p), button,
                     buttons if buttons is not None else (button if kind != QEvent.MouseButtonRelease else Qt.NoButton),
                     Qt.NoModifier)
    QApplication.sendEvent(view.viewport(), ev)
    app.processEvents()


def wheel(view, pos, up=True):
    mouse(view, QEvent.MouseMove, pos, Qt.NoButton, Qt.NoButton)  # the mouse is there first, like a real hand
    p = QPointF(pos)
    ev = QWheelEvent(p, view.viewport().mapToGlobal(p), QPoint(0, 0), QPoint(0, 120 if up else -120), Qt.NoButton,
                     Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(view.viewport(), ev)
    app.processEvents()


def zoom_checks(view, tag, W):
    target = QPoint(int(view.viewport().width() * 0.8), int(view.viewport().height() * 0.25))  # top right, not middle
    while view.horizontalScrollBar().maximum() == 0 and view.transform().m11() < 4 * base[tag]:
        wheel(view, target, up=True)  # a page narrower than the view sits in the middle: nothing to keep sideways yet
    before = view.mapToScene(target)
    for _ in range(4):
        wheel(view, target, up=True)
    after = view.mapToScene(target)
    k = view.transform().m11()
    check(f"{tag} : la molette zoome", k > 1.5 * base[tag], (k, base[tag]))
    check(f"{tag} : le point sous la souris reste sous la souris (pas le milieu)",
          abs(after.x() - before.x()) < 0.02 * W and abs(after.y() - before.y()) < 0.02 * W,
          (before.toTuple(), after.toTuple()))
    for _ in range(60):
        wheel(view, target, up=True)
    check(f"{tag} : zoom maximum 8 fois la page entière", view.transform().m11() <= 8.05 * base[tag] * 1.0001,
          (view.transform().m11(), base[tag]))
    for _ in range(80):
        wheel(view, target, up=False)
    check(f"{tag} : zoom minimum la moitié de la page entière (la page ne disparaît pas)",
          view.transform().m11() >= 0.49 * base[tag], (view.transform().m11(), base[tag]))


def drag_checks(view, tag, clicks=None):
    for _ in range(6):
        wheel(view, QPoint(200, 200), up=True)
    hb, vb = view.horizontalScrollBar(), view.verticalScrollBar()
    hb.setValue(hb.maximum() // 3)  # room to move both ways
    vb.setValue(vb.maximum() // 3)
    app.processEvents()
    h0, v0 = hb.value(), vb.value()
    a, b = QPoint(300, 400), QPoint(180, 250)
    n0 = len(clicks) if clicks is not None else 0
    mouse(view, QEvent.MouseButtonPress, a)
    for t in range(1, 11):
        mouse(view, QEvent.MouseMove, a + (b - a) * (t / 10), Qt.NoButton, Qt.LeftButton)
    mouse(view, QEvent.MouseButtonRelease, b)
    dh, dv = view.horizontalScrollBar().value() - h0, view.verticalScrollBar().value() - v0
    check(f"{tag} : clic maintenu + glisser : la page suit la souris", abs(dh - 120) <= 3 and abs(dv - 150) <= 3, (dh, dv))
    if clicks is not None:
        check(f"{tag} : glisser n'est pas un clic (aucune valeur choisie)", len(clicks) == n0, clicks[n0:])
        mouse(view, QEvent.MouseButtonPress, QPoint(250, 300))
        mouse(view, QEvent.MouseMove, QPoint(252, 301), Qt.NoButton, Qt.LeftButton)  # a hand never stays still
        mouse(view, QEvent.MouseButtonRelease, QPoint(252, 301))
        check(f"{tag} : un simple clic choisit toujours la valeur à cet endroit", len(clicks) == n0 + 1, clicks[n0:])
        check(f"{tag} : après le glisser, plus de main fermée", view.viewport().cursor().shape() != Qt.ClosedHandCursor)


base = {}
# ---- the check screen view
cv = auto_app.CutView()
cv.resize(520, 600)
cv.show()
cv.load(page, [])  # zoom and drag on the page itself (the band lines are tested at the end)
app.processEvents()
cv.fit()
app.processEvents()
base["vérification"] = cv.transform().m11()
clicks = []
cv.clicked.connect(lambda x, y: clicks.append((round(x, 3), round(y, 3))))
zoom_checks(cv, "vérification", cv.W)
cv.fit()
app.processEvents()
drag_checks(cv, "vérification", clicks)
cv.mouseDoubleClickEvent(None)
app.processEvents()
check("vérification : double-clic = page entière", abs(cv.transform().m11() - base["vérification"]) < 1e-6 and not cv.zoomed)
# the band line (Handle) still moves with the mouse, it is not a pan
cv.load(page, [0.25, 0.6, 0.8])
app.processEvents()
cv.fit()
app.processEvents()
h = cv.handles[1]
y0 = h.y()
p = cv.mapFromScene(QPointF(cv.W / 2, y0))
mouse(cv, QEvent.MouseButtonPress, p)
mouse(cv, QEvent.MouseMove, p + QPoint(0, 40), Qt.NoButton, Qt.LeftButton)
mouse(cv, QEvent.MouseButtonRelease, p + QPoint(0, 40))
check("vérification : la ligne « Fin des articles » se déplace toujours", h.y() > y0 + 10 and cv.press is None, (y0, h.y()))

# ---- « ✚ Sur la page » (draw a box): zoom with the wheel, move with the right button, draw with the left one
cv.load(page, [])
app.processEvents()
cv.fit()
app.processEvents()
boxes = []
cv.selected.connect(boxes.append)
cv.start_select()
target = QPoint(int(cv.viewport().width() * 0.75), int(cv.viewport().height() * 0.3))
for _ in range(5):
    wheel(cv, target, up=True)
check("dessin : la molette zoome aussi en mode « Sur la page »", cv.transform().m11() > 1.8 * base["vérification"]
      and cv.select_mode)
hb, vb = cv.horizontalScrollBar(), cv.verticalScrollBar()
hb.setValue(hb.maximum() // 3)
vb.setValue(vb.maximum() // 3)
app.processEvents()
h0, v0 = hb.value(), vb.value()
n0 = len(clicks)
a, b = QPoint(300, 300), QPoint(220, 200)
mouse(cv, QEvent.MouseButtonPress, a, Qt.RightButton)
for t in range(1, 6):
    mouse(cv, QEvent.MouseMove, a + (b - a) * (t / 5), Qt.NoButton, Qt.RightButton)
mouse(cv, QEvent.MouseButtonRelease, b, Qt.RightButton)
check("dessin : clic droit maintenu = la page bouge", abs(hb.value() - h0 - 80) <= 3 and abs(vb.value() - v0 - 100) <= 3,
      (hb.value() - h0, vb.value() - v0))
check("dessin : déplacer ne dessine rien, ne choisit rien, le mode reste", not boxes and len(clicks) == n0
      and cv.select_mode and cv.rubber is None)
p1, p2 = QPoint(150, 150), QPoint(330, 230)
mouse(cv, QEvent.MouseButtonPress, p1)
mouse(cv, QEvent.MouseMove, QPoint(250, 200), Qt.NoButton, Qt.LeftButton)
wheel_pos = QPoint(250, 200)
p = QPointF(wheel_pos)
ev = QWheelEvent(p, cv.viewport().mapToGlobal(p), QPoint(0, 0), QPoint(0, 120), Qt.LeftButton, Qt.NoModifier,
                 Qt.NoScrollPhase, False)
QApplication.sendEvent(cv.viewport(), ev)  # zoom in the middle of drawing
app.processEvents()
corner = cv.mapToScene(wheel_pos)
r = cv.rubber.rect() if cv.rubber is not None else None
check("dessin : zoomer pendant le dessin, le coin du cadre reste sur la souris",
      r is not None and min(abs(r.right() - corner.x()), abs(r.left() - corner.x())) < 3
      and min(abs(r.bottom() - corner.y()), abs(r.top() - corner.y())) < 3, (r, corner))
mouse(cv, QEvent.MouseMove, p2, Qt.NoButton, Qt.LeftButton)
mouse(cv, QEvent.MouseButtonRelease, p2)
check("dessin : le cadre dessiné est rendu, le mode s'arrête", len(boxes) == 1 and not cv.select_mode
      and all(0 <= v <= 1 for v in boxes[0]) and boxes[0][2] > boxes[0][0] and boxes[0][3] > boxes[0][1], boxes)
s0 = (hb.value(), vb.value())
mouse(cv, QEvent.MouseButtonPress, QPoint(300, 300), Qt.MiddleButton)
mouse(cv, QEvent.MouseMove, QPoint(280, 260), Qt.NoButton, Qt.MiddleButton)
mouse(cv, QEvent.MouseButtonRelease, QPoint(280, 260), Qt.MiddleButton)
check("hors dessin : le bouton de la molette maintenu bouge aussi la page", (hb.value(), vb.value()) != s0
      and len(clicks) == n0)

# ---- the results screen view
iv = fa.ImageView()
iv.resize(520, 600)
iv.show()
iv.show_image(page)
app.processEvents()
iv.fit()
app.processEvents()
base["résultats"] = min((iv.viewport().width() - 10) / 1240, (iv.viewport().height() - 10) / 1754)
iv.fit()
app.processEvents()
zoom_checks(iv, "résultats", 1240)
iv.fit()
drag_checks(iv, "résultats")

print("\n" + ("TOUT OK" if not fails else f"{fails} ÉCHEC(S)"), flush=True)
os._exit(1 if fails else 0)
