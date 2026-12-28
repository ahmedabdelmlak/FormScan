"""FormScan, automatic mode (demo): no modèle to choose or to prepare.

1 Documents  add documents of the same kind (photos, scans, PDF): invoices of one supplier, or filled forms
2 Format     Excel / Word / PDF
3 1er document  FormScan reads the FIRST one and shows how it understood it:
                type (invoice with an article table / form without), coloured cut lines (draggable), every information
                it found (keep / remove / rename / add / correct), the article columns (keep / remove / add / rename / move),
                with a live preview
4 Lecture    the other documents are read the same way (aligned on the first one)
5 Vérification  same review and export as the normal app
The checked layout is saved (%LOCALAPPDATA%/FormScan/modeles_auto) and recognised automatically next time.
Lecture rapide (quick use): same steps for a few copies read once; the model stays in the temp folder and is not
listed on the start page ("Garder ce modèle" on the review screen keeps it after all).
Run: python auto_app.py
"""
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QGraphicsItem, QGraphicsLineItem, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QHeaderView, QLineEdit, QListWidgetItem, QMessageBox,
    QLabel, QProgressBar, QPushButton, QScrollArea, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolTip, QVBoxLayout, QWidget,
)

import auto_layout as al
import factures_app as fa
import invoice
from factures_app import label

AUTO_DIR = Path(os.environ.get("SCAN_AUTO_DIR", fa.DATA / "modeles_auto"))


def _fold(text):
    """Lower case without accents: « Fiche Café » is found by « cafe »."""
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(c) != "Mn")


def al_same_value(a, b):
    """Two folded values are the same information: equal, or one is the other after a short word ('le20112026' /
    '20112026'). A value INSIDE a longer one ('mf…tel…' stored as an address) is not the same."""
    if a == b:
        return True
    long_, short = (a, b) if len(a) > len(b) else (b, a)
    return len(short) >= 6 and long_.endswith(short) and len(long_) - len(short) <= 8 and long_[:len(long_) - len(short)].isalpha()


class _OnResize(QObject):
    """Calls back when the watched widget changes size (the models list: 2 or 3 cards per row)."""

    def __init__(self, cb):
        super().__init__()
        self.cb = cb

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize:
            QTimer.singleShot(0, self.cb)
        return False


TYPES = {"num": "Nombre", "int": "Entier", "text": "Texte"}
RAPID_DIR = fa.TMP / "rapide"  # quick use: the model lives only until the app closes
KINDS = [("invoice", "Facture (avec un tableau d'articles)"), ("form", "Formulaire / fiche (sans tableau)")]


# ------------------------------------------------------------------ worker: + read the first document
class AutoWorker(fa.Worker):
    proposed = Signal(dict)
    step = Signal(str)  # what the AI reads now (first document), for the progress card
    page_checked = Signal(dict)  # the whole page read by the AI: blocks it sees (fields, tables)

    def check_page(self, page_path):
        try:
            txt = self.reader._ask(Image.open(page_path).convert("RGB"), al.WHOLE_PAGE_PROMPT, max_new_tokens=3000,
                                   max_side=1280, keep_lines=True)
            self.page_checked.emit({"text": txt})
        except Exception as e:  # noqa: BLE001
            fa.log.exception("check_page")
            self.page_checked.emit({"error": str(e)})
    located = Signal(dict)  # {page_path, boxes}: where each information is, to highlight it
    area_read = Signal(dict)  # text of an area the user drew on the page

    def read_area(self, page_path, box, mode):
        try:
            pg = Image.open(page_path).convert("RGB")
            if mode == "column":  # box = {"box": what the user drew, "grid": the table}
                col = al.read_column(self.reader, pg, box["box"], box.get("grid"))
                self.area_read.emit({"mode": mode, "box": box["box"], "column": col, "page_path": page_path})
                return
            text = invoice.read_area(self.reader, pg, box, lines=False)
            self.area_read.emit({"mode": mode, "box": box, "text": text, "page_path": page_path})
        except Exception as e:  # noqa: BLE001
            fa.log.exception("read_area")
            self.area_read.emit({"error": str(e)})

    last_page = None  # (path, page) of the last page of the first invoice, when it has several pages

    second_page = None  # [(path, page)] of the next documents (up to 3): what changes between copies is filled in
    # saved models the first page may be matched with: None for a NEW model or a quick reading (owner 2026-11-21: an
    # old model's « Adresse » and its removed names came back), [model] when the user revises that one model
    models_root = None

    def second_image(self):
        out = []
        for job in self.second_page or []:
            try:
                out.append(invoice.open_page(*job))
            except Exception:  # noqa: BLE001
                pass
        return out or None

    def last_image(self):
        return invoice.open_page(*self.last_page) if self.last_page else None

    def propose(self, path, page, cuts, page_path, kind, fields):
        reader, own = self.reader, "_ask" in vars(self.reader)
        ask = reader._ask

        def told(image, prompt, *a, **k):  # each AI request: tell the window which step it is
            self.step.emit(step_name(prompt))
            return ask(image, prompt, *a, **k)

        reader._ask = told
        try:
            self._propose(path, page, cuts, page_path, kind, fields)
        finally:
            if own:
                reader._ask = ask
            else:
                del reader._ask

    def _propose(self, path, page, cuts, page_path, kind, fields):
        try:
            t = time.perf_counter()
            self.step.emit("Préparation de la page")
            if page_path and fields is not None:  # "Relire": same page, the cuts and the fields the user checked
                pg = Image.open(page_path).convert("RGB")
                prop = {"page": pg, "cuts": cuts, "raw": al.read_bands(self.reader, pg, cuts, kind, fields), "reread": True}
            elif page_path:  # the user changed the type: read the same straightened page again from scratch
                prop = al.propose(self.reader, Image.open(page_path).convert("RGB"), True, None, kind=kind, straight=True,
                                  last=self.last_image(), second=self.second_image())
            else:
                pdf = Path(path).suffix.lower() == ".pdf"
                prop = al.propose(self.reader, invoice.open_page(path, page if pdf else 0), pdf, self.models_root, kind=kind or "",
                                  last=self.last_image(), second=self.second_image())  # the type the user chose: no second reading
            prop["seconds"] = time.perf_counter() - t
            out = fa.TMP / f"premiere_{int(time.time() * 1000)}.png"
            pg = prop.pop("page")
            pg.save(out)
            prop["page_path"] = str(out)
            self.proposed.emit(prop)
        except Exception as e:  # noqa: BLE001
            fa.log.exception("propose")
            self.proposed.emit({"error": str(e)})
            return
        try:  # then, while the user looks: where is each information on the page (about a minute)
            known = prop.get("known") or {}
            if known.get("boxes") and not prop.get("reread"):
                boxes = known["boxes"]
            else:
                todo = [f for f in (fields if fields is not None else prop.get("fields", [])) if not f.get("hidden")]
                todo += [{"key": "tot." + x["key"], "name": x["name"]} for x in prop.get("totals") or [] if x.get("name")]
                boxes = al.locate(self.reader, pg, prop.get("kind", kind), prop.get("cuts"), todo) if todo else {}
            tots = [x for x in prop.get("totals") or [] if x.get("name")]
            if tots and prop.get("kind", kind) == "invoice":  # the whole row of each total in its ruled box
                ai = {i: boxes["tot." + x["key"]] for i, x in enumerate(tots) if boxes.get("tot." + x["key"])}
                for i, row in al.totals_rows(pg, prop.get("cuts"), len(tots), ai).items():
                    boxes["tot." + tots[i]["key"]] = row
            self.located_boxes = (str(out), boxes)  # for a reading started before the window got them
            self.located.emit({"page_path": str(out), "boxes": boxes})
        except Exception:  # noqa: BLE001
            fa.log.exception("locate")


fa.Worker = AutoWorker  # the window creates its worker from this name


# ------------------------------------------------------------------ the page with draggable cut lines
class Handle(QGraphicsRectItem):
    def __init__(self, view, i, y, W, color, text):
        super().__init__(0, -22, W, 44)
        self.view, self.i = view, i
        self.setBrush(QColor(0, 0, 0, 1))
        self.setPen(QPen(Qt.NoPen))
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setCursor(Qt.SizeVerCursor)
        self.setZValue(10)
        line = QGraphicsLineItem(0, 0, W, 0, self)
        line.setPen(QPen(QColor(color), 8))
        tag = QGraphicsSimpleTextItem(text)
        f = QFont("Segoe UI")
        f.setPixelSize(34)
        f.setBold(True)
        tag.setFont(f)
        tag.setBrush(QColor("white"))
        r = tag.boundingRect()
        bg = QGraphicsRectItem(0, 0, r.width() + 40, r.height() + 14, self)
        bg.setBrush(QColor(color))
        bg.setPen(QPen(Qt.NoPen))
        bg.setPos(W - r.width() - 70, -(r.height() + 14) / 2)
        tag.setParentItem(bg)
        tag.setPos(20, 7)
        self.setPos(0, y)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            lo, hi = self.view.limits(self.i)
            return QPointF(0, min(max(value.y(), lo), hi))
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.view.update_bands()
        return super().itemChange(change, value)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.view.moved.emit()


class CutView(QGraphicsView):
    moved = Signal()
    clicked = Signal(float, float)  # page fractions
    hovered = Signal(float, float)
    selected = Signal(list)  # [x1, y1, x2, y2] fractions of an area the user drew
    BANDS = [("En-tête", "#1b5fd1"), ("Articles", "#13a394"), ("Totaux", "#ff6a00")]
    TAGS = ["Début des articles", "Fin des articles", "Fin des totaux"]

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.pix = QGraphicsPixmapItem()
        self.scene().addItem(self.pix)
        self.bands, self.handles, self.W, self.H = [], [], 1, 1
        self.hl = self.hover = self.rubber = None
        self.select_mode = False
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        # owner 2026-11-22: the wheel zooms where the mouse is (not the middle); click held + move = the page follows
        self.press = None  # (where the button went down, scroll values then) while a button is held on the page
        self.panning = False
        self.pan_button = Qt.LeftButton  # right / wheel button: always a move (the left one draws in « Sur la page »)
        self.view_only = False  # pages 2, 3… of the document: look, zoom, move; the places found belong to page 1
        self.back_to_first = None  # called when a value of page 1 must be shown while another page is on screen

    def load(self, path, cuts, view_only=False):
        cuts = cuts or []
        self.view_only = view_only
        for it in self.bands + self.handles + [x for x in (self.hl, self.hover) if x]:
            self.scene().removeItem(it)
        self.hl = self.hover = None
        self.bands, self.handles = [], []
        pm = QPixmap(str(path)) if path else QPixmap()
        self.pix.setPixmap(pm)
        if pm.isNull():
            self.W = self.H = 1
            return
        self.W, self.H = pm.width(), pm.height()
        if view_only:  # no bands, no lines: only the page
            self.scene().setSceneRect(0, 0, self.W, self.H)
            QTimer.singleShot(0, self.fit)
            return
        f = QFont("Segoe UI")
        f.setPixelSize(40)
        f.setBold(True)
        for name, color in (self.BANDS if cuts else [("Formulaire : toute la page est lue", "#1b5fd1")]):
            r = QGraphicsRectItem()
            c = QColor(color)
            c.setAlpha(34)
            r.setBrush(c)
            r.setPen(QPen(Qt.NoPen))
            t = QGraphicsSimpleTextItem(name, r)
            t.setFont(f)
            t.setBrush(QColor(color))
            self.scene().addItem(r)
            self.bands.append(r)
        for i, y in enumerate(cuts):
            h = Handle(self, i, y * self.H, self.W, self.BANDS[min(i + 1, 2)][1], self.TAGS[i])
            self.scene().addItem(h)
            self.handles.append(h)
        self.scene().setSceneRect(0, 0, self.W, self.H)
        if not cuts:
            self.bands[0].setRect(0, 0, self.W, self.H)
            self.bands[0].childItems()[0].setPos(24, 12)
        self.update_bands()
        QTimer.singleShot(0, self.fit)

    def limits(self, i):
        if len(self.handles) < 3:
            return 0, self.H
        lo = self.handles[i - 1].y() if i else 0
        hi = self.handles[i + 1].y() if i < 2 else self.H
        return lo + 50, hi - 50

    def cuts(self):
        return [round(h.y() / self.H, 4) for h in self.handles]

    def update_bands(self):
        if len(self.handles) < 3:
            return
        ys = [0] + [h.y() for h in self.handles]
        for i, b in enumerate(self.bands):
            b.setRect(0, ys[i], self.W, ys[i + 1] - ys[i])
            b.childItems()[0].setPos(24, ys[i] + 12)

    def fit(self):
        self.zoomed = False
        if self.W > 1:
            self.fitInView(self.scene().sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not getattr(self, "zoomed", False):  # keep the zoom on a highlighted value
            self.fit()

    def wheelEvent(self, e):
        fa.zoom_view(self, 1.15 if e.angleDelta().y() > 0 else 1 / 1.15, self.W, e.position().toPoint())
        if self.rubber is not None:  # zoomed while drawing a box: its corner stays on the mouse
            from PySide6.QtCore import QRectF

            self.rubber.setRect(QRectF(self.sel_start, self.mapToScene(e.position().toPoint())).normalized())

    def highlight(self, box):
        if self.view_only and box and self.back_to_first:  # a value of page 1 asked while page 2… is shown
            self.back_to_first()
        highlight(self, box, self.W, self.H)

    def show_hover(self, box):
        if self.view_only and box:  # the places are on page 1
            return
        if self.hover is None or self.hover.scene() is None:
            self.hover = QGraphicsRectItem()
            pen = QPen(QColor("#ff6a00"), 3, Qt.DashLine)
            pen.setCosmetic(True)
            self.hover.setPen(pen)
            c = QColor("#ffb066")
            c.setAlpha(40)
            self.hover.setBrush(c)
            self.hover.setZValue(25)
            self.scene().addItem(self.hover)
        if not box or self.W <= 1:
            self.hover.hide()
            return
        from PySide6.QtCore import QRectF

        self.hover.setRect(QRectF(box[0] * self.W - 6, box[1] * self.H - 5, (box[2] - box[0]) * self.W + 12, (box[3] - box[1]) * self.H + 10))
        self.hover.show()

    def bring(self, box):
        if box and self.W > 1 and not self.view_only:
            from PySide6.QtCore import QRectF

            self.ensureVisible(QRectF(box[0] * self.W, box[1] * self.H, (box[2] - box[0]) * self.W, (box[3] - box[1]) * self.H), 60, 60)

    def start_select(self):
        self.select_mode = True
        self.viewport().setCursor(Qt.CrossCursor)

    def mouseMoveEvent(self, e):
        if self.press is not None and e.buttons() & self.pan_button:  # click held: the page follows the mouse
            start, h0, v0 = self.press
            d = e.position().toPoint() - start
            if not self.panning and (abs(d.x()) + abs(d.y()) > 5 or self.pan_button != Qt.LeftButton):  # a shake = click
                self.panning = True
                self.viewport().setCursor(Qt.ClosedHandCursor)
            if self.panning:
                self.horizontalScrollBar().setValue(h0 - d.x())
                self.verticalScrollBar().setValue(v0 - d.y())
            return
        if self.rubber is not None:
            from PySide6.QtCore import QRectF

            a, b = self.sel_start, self.mapToScene(e.position().toPoint())
            self.rubber.setRect(QRectF(a, b).normalized())
            return
        super().mouseMoveEvent(e)
        if self.W > 1 and e.buttons() == Qt.NoButton and not self.select_mode and not self.view_only:
            pt = self.mapToScene(e.position().toPoint())
            self.hovered.emit(pt.x() / self.W, pt.y() / self.H)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.show_hover(None)
        QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        if self.rubber is not None:
            r = self.rubber.rect()
            self.scene().removeItem(self.rubber)
            self.rubber = None
            self.select_mode = False
            self.viewport().unsetCursor()
            if r.width() > 12 and r.height() > 8:
                x1, y1 = max(0, r.left()) / self.W, max(0, r.top()) / self.H
                x2, y2 = min(self.W, r.right()) / self.W, min(self.H, r.bottom()) / self.H
                self.selected.emit([round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)])
            return
        if self.press is not None and e.button() == self.pan_button:
            start, _, _ = self.press
            moved, self.press, self.panning = self.panning, None, False
            left, self.pan_button = self.pan_button == Qt.LeftButton, Qt.LeftButton
            self.viewport().setCursor(Qt.CrossCursor) if self.select_mode else self.viewport().unsetCursor()
            if left and not moved and self.W > 1 and not self.view_only:  # a click: the value at that place
                pt = self.mapToScene(start)
                self.clicked.emit(pt.x() / self.W, pt.y() / self.H)
            return
        super().mouseReleaseEvent(e)

    def mousePressEvent(self, e):
        if e.button() in (Qt.RightButton, Qt.MiddleButton) and self.W > 1 and self.rubber is None:
            # right or wheel button held: move the page (also while « Sur la page » waits for a box)
            self.press = (e.position().toPoint(), self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.panning, self.pan_button = False, e.button()
            return
        if self.select_mode and e.button() == Qt.LeftButton and self.W > 1:
            self.sel_start = self.mapToScene(e.position().toPoint())
            self.rubber = QGraphicsRectItem()
            pen = QPen(QColor("#1b5fd1"), 3, Qt.DashLine)
            pen.setCosmetic(True)
            self.rubber.setPen(pen)
            c = QColor("#1b5fd1")
            c.setAlpha(35)
            self.rubber.setBrush(c)
            self.rubber.setZValue(40)
            self.scene().addItem(self.rubber)
            return
        it = self.itemAt(e.position().toPoint())
        while it is not None and not isinstance(it, Handle):
            it = it.parentItem()
        if it is None and e.button() == Qt.LeftButton and self.W > 1:  # the page: a click, or held + moved = pan
            self.press = (e.position().toPoint(), self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.panning = False
            return
        super().mousePressEvent(e)  # a band line (Handle) is dragged as before

    def mouseDoubleClickEvent(self, e):
        self.fit()  # back to the whole page


def highlight(view, box, W, H):
    """Orange frame around box (page fractions) in a page view, zoomed and scrolled to it. box=None hides it."""
    from PySide6.QtCore import QRectF

    hl = getattr(view, "hl", None)
    if hl is None or hl.scene() is None:
        hl = QGraphicsRectItem()
        pen = QPen(QColor("#ff6a00"), 6)
        hl.setPen(pen)
        c = QColor("#ff6a00")
        c.setAlpha(45)
        hl.setBrush(c)
        hl.setZValue(30)
        view.scene().addItem(hl)
        view.hl = hl
    if not box or W <= 1:
        hl.hide()
        return
    r = QRectF(box[0] * W - 10, box[1] * H - 8, (box[2] - box[0]) * W + 20, (box[3] - box[1]) * H + 16)
    hl.setRect(r)
    hl.show()
    vw = max(100, view.viewport().width())
    fit = (vw - 10) / W
    k = min(max(fit, vw * 0.45 / max(r.width(), 1)), fit * 2.6)  # the box about half the view wide, at most 2.6x
    view.resetTransform()
    view.scale(k, k)
    view.centerOn(r.center())
    view.zoomed = True


# ------------------------------------------------------------------ live progress of the first reading
ENGINE_STEP = "Démarrage du moteur IA"
STEP_DEFAULT = {ENGINE_STEP: 25, "Préparation de la page": 3, "Lecture des informations": 15,
                "Vérification mot à mot du texte": 10, "Lecture des cadres de la page": 8, "Lecture du bas de page": 10,
                "Lecture des articles": 25, "Lecture des totaux": 7, "Recherche d'autres tableaux": 20,
                "Lecture du texte": 15, "Analyse de la page": 10}
PLAN = {"invoice": ["Préparation de la page", "Lecture des informations", "Vérification mot à mot du texte",
                    "Lecture des articles", "Lecture des totaux"],
        "form": ["Préparation de la page", "Lecture des informations", "Vérification mot à mot du texte"]}
TIMES_FILE = fa.DATA / "durees_lecture.json"


def step_name(prompt):
    """What the AI is reading now, in words, from who asked (the functions on the call stack)."""
    funcs, f = {}, sys._getframe(2)
    while f is not None:
        funcs.setdefault(f.f_code.co_name, f)
        f = f.f_back
    if "_locate" in funcs:
        return "Repérage des informations sur la page"
    if "other_tables" in funcs:
        return "Recherche d'autres tableaux"
    if "ask_totals" in funcs or "last_page_totals" in funcs:
        return "Lecture des totaux"
    if "ask_table" in funcs:
        return "Lecture des articles" if "read_bands" in funcs else "Recherche d'autres tableaux"
    if prompt == al.TRANSCRIBE_PROMPT:
        return "Vérification mot à mot du texte"
    if prompt == al.PROSE_PROMPT:
        return "Lecture du texte"
    if "read_bands" in funcs:
        loc = funcs["read_bands"].f_locals
        if "y_end" in loc:
            return "Lecture des cadres de la page"
        if "foot" in loc:
            return "Lecture du bas de page"
        return "Lecture des informations"
    return "Analyse de la page"


def load_times():
    try:
        return json.loads(TIMES_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_times(d):
    try:
        TIMES_FILE.parent.mkdir(parents=True, exist_ok=True)
        TIMES_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


class ReadProgress(QWidget):
    """Shown where the page will be while the first document is read: the file, each step (done / now / to come)
    and the time left. The time of each step is learnt on this PC, so the estimate gets better each time."""

    def __init__(self):
        super().__init__(objectName="readProgress")
        self.setStyleSheet("#readProgress{background:#f3f7fc;border-radius:14px}")
        v = QVBoxLayout(self)
        v.setContentsMargins(34, 30, 34, 30)
        v.setSpacing(12)
        self.title = label("Lecture en cours…", "h1")
        v.addWidget(self.title)
        self.file = label("", wrap=True)
        self.file.setStyleSheet("font-size:17px;color:#33475b")
        v.addWidget(self.file)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(16)
        self.bar.setStyleSheet("QProgressBar{background:#dfe8f3;border:none;border-radius:8px}"
                               "QProgressBar::chunk{background:#1b5fd1;border-radius:8px}")
        v.addWidget(self.bar)
        self.left = label("")
        self.left.setStyleSheet("font-size:22px;font-weight:700;color:#0d3b66")
        v.addWidget(self.left)
        self.elapsed = label("", "note")
        v.addWidget(self.elapsed)
        v.addSpacing(8)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(8)
        v.addLayout(self.list_box)
        v.addStretch(1)
        v.addWidget(label("Les boutons à droite s'activent dès que la lecture est finie.", "note", wrap=True))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.steps, self.cur, self.t0 = [], None, 0.0
        self.times = {}

    def start(self, name, kind, engine):
        self.times = load_times()
        self.kind = kind if kind in PLAN else "invoice"
        plan = list(self.times.get("order", {}).get(self.kind) or PLAN[self.kind])
        self.steps = [{"name": n, "state": "todo", "secs": 0.0} for n in ([ENGINE_STEP] if engine else []) + plan]
        self.file.setText(f"Fichier : <b>{name}</b>")
        self.title.setText("Lecture en cours…")
        self.t0 = time.perf_counter()
        self.cur = None
        self.step(ENGINE_STEP if engine else "Préparation de la page")
        self.timer.start(500)

    def est(self, name):
        return float(self.times.get("steps", {}).get(name, STEP_DEFAULT.get(name, 10)))

    def step(self, name):
        now = time.perf_counter()
        if not self.steps or (self.cur and self.cur["name"] == name):
            return
        if self.cur:
            self.cur["state"], self.cur["secs"] = "done", self.cur["secs"] + now - self.cur["t"]
        hit = next((s for s in self.steps if s["name"] == name and s["state"] != "done"), None)
        if hit is None:
            hit = next((s for s in self.steps if s["name"] == name), None)
        if hit is None:  # a step this page needs and the plan did not have: before the steps still to come
            hit = {"name": name, "state": "todo", "secs": 0.0}
            i = next((k for k, s in enumerate(self.steps) if s["state"] == "todo"), len(self.steps))
            self.steps.insert(i, hit)
        else:  # the steps planned before it did not happen on this page: not shown
            i = self.steps.index(hit)
            self.steps = [s for s in self.steps[:i] if s["state"] == "done"] + self.steps[i:]
        hit["state"], hit["t"] = "now", now
        self.cur = hit
        self.paint()
        self.tick()

    def paint(self):
        while self.list_box.count():
            it = self.list_box.takeAt(0)
            if it.widget():
                it.widget().hide()  # gone at once (deleteLater alone leaves it painted under the new list)
                it.widget().deleteLater()
        for s in self.steps:
            if s["state"] == "done":
                text, style = f"✔  {s['name']}  <span style='color:#6b7f95'>({s['secs']:.0f} s)</span>", "color:#1f7a3e"
            elif s["state"] == "now":
                text, style = f"▶  <b>{s['name']}…</b>", "color:#1b5fd1"
            else:
                text, style = f"○  {s['name']}", "color:#9aabbd"
            lb = label(text)
            lb.setTextFormat(Qt.RichText)
            lb.setStyleSheet(f"font-size:17px;{style}")
            self.list_box.addWidget(lb)

    def remaining(self):
        now = time.perf_counter()
        left = sum(self.est(s["name"]) for s in self.steps if s["state"] == "todo")
        if self.cur:
            left += max(self.est(self.cur["name"]) - (now - self.cur["t"]), 1.0)
        return left

    def tick(self):
        if not self.steps:
            return
        el = time.perf_counter() - self.t0
        left = self.remaining()
        self.bar.setValue(int(1000 * min(0.98, el / max(el + left, 1))))
        if left <= 4:
            txt = "Presque fini…"
        elif left < 60:
            txt = f"Encore environ {max(5, int(round(left / 5)) * 5)} secondes"
        else:
            m = int(round(left / 60))
            txt = f"Encore environ {m} minute{'s' if m > 1 else ''}"
        self.left.setText(txt)
        self.elapsed.setText(f"Temps écoulé : {int(el) // 60}:{int(el) % 60:02d}")

    def finish(self):
        """Stop, and learn this PC's time for each step (and the order of the steps) for the next estimate."""
        self.timer.stop()
        if not self.steps:
            return
        now = time.perf_counter()
        if self.cur:
            self.cur["state"], self.cur["secs"] = "done", self.cur["secs"] + now - self.cur["t"]
        done = [s for s in self.steps if s["state"] == "done"]
        steps = self.times.setdefault("steps", {})
        for s in done:
            old = steps.get(s["name"])
            steps[s["name"]] = round(s["secs"] if old is None else 0.5 * old + 0.5 * s["secs"], 1)
        self.times.setdefault("order", {})[self.kind] = [s["name"] for s in done if s["name"] != ENGINE_STEP]
        save_times(self.times)
        self.steps, self.cur = [], None


# ------------------------------------------------------------------ window
def check_style(t):
    t.setStyleSheet(
        "QTableWidget{font-size:16px} QTableWidget::indicator{width:22px;height:22px;border:2px solid #8aa0b8;"
        "border-radius:6px;background:white} QTableWidget::indicator:checked{background:#1b5fd1;border-color:#1b5fd1}")


def side_buttons(items):
    cb = QVBoxLayout()
    for text, fn in items:
        b = QPushButton(text)
        b.setStyleSheet("padding:8px 14px")
        b.clicked.connect(fn)
        cb.addWidget(b)
    cb.addStretch(1)
    return cb


class Window(fa.Window):
    ask_propose = Signal(str, int, object, str, str, object)
    ask_area = Signal(str, object, str)
    ask_check = Signal(str)
    KEEP_ENGINE = {0, 3}  # the check screen (reads areas, re-reads) and the reading screen
    START = 5  # the start page (ready models) is added after the base pages; the base "Format" page (2) is not used any more
    ORDER = [5, 1, 0, 3, 4]  # stack page shown at each step: Modèle, Documents, 1er document, Lecture, Vérification

    def __init__(self):
        self.prop, self.fields, self.columns, self.totals, self.read_model, self.offset = None, [], [], [], None, 1
        self.xtables = []  # the other tables of the page (stage 2): [{key, title, box, columns, raw, hidden}]
        self.xtabs = {}  # review: table key -> its tab
        self.xwidgets = []  # check screen: the table widget of each other table
        self.boxes, self.grid, self.grid_key, self.view_grids = {}, None, None, {}
        self.ready_model = None  # a saved model chosen on the start page: read everything with it, no check screen
        self.want_kind = None  # what the user said he reads (new model): "invoice" or "form"
        self._forcing = False
        self.rapid = False  # quick use: a few copies read once, the model is not kept
        super().__init__()
        self.stack.addWidget(self.page_start())
        self.ask_propose.connect(self.worker.propose)
        self.worker.proposed.connect(self.on_proposed)
        self.worker.located.connect(self.on_located)
        self.worker.step.connect(self.on_step)
        self.fld_table.currentCellChanged.connect(lambda r, *_: self.hl_field(r))
        self.col_table.currentCellChanged.connect(lambda r, *_: self.hl_col(r))
        self.prev_table.currentCellChanged.connect(lambda r, c, *_: self.hl_cell(r, c))
        self.cut_view.clicked.connect(self.page_clicked)
        self.cut_view.hovered.connect(self.page_hovered)
        self.track(self.fld_table, lambda r, c: self.boxes.get(self.fields[r]["key"]) if r < len(self.fields) else None)
        self.track(self.prev_table, lambda r, c: self.cell_box(r, c))
        self.track(self.tot_table, lambda r, c: self.boxes.get(self.tot_key(r)))
        self.cut_view.selected.connect(self.area_selected)
        self.ask_area.connect(self.worker.read_area)
        self.ask_check.connect(self.worker.check_page)
        self.worker.page_checked.connect(self.on_page_checked)
        self.worker.area_read.connect(self.on_area_read)
        for b in self.stack.widget(1).findChildren(QPushButton):  # files page: back = the start page, next = read
            if "Retour" in b.text():
                b.clicked.disconnect()
                b.clicked.connect(lambda: self.go(self.START))
        self.files_next.clicked.disconnect()
        self.files_next.clicked.connect(self.files_go)
        self.files_next.setText("Lancer la lecture  →")
        for b in self.fmt_buttons.values():  # the format is chosen when saving
            b.hide()
        self.keep_btn = QPushButton("★  Garder ce modèle")
        self.keep_btn.setToolTip("Lecture rapide : enregistrer quand même ce modèle pour la prochaine fois")
        self.keep_btn.clicked.connect(self.keep_model)
        page = self.stack.widget(4).layout()
        page.itemAt(page.count() - 1).layout().insertWidget(1, self.keep_btn)
        self.keep_btn.hide()
        self.model = {"id": "auto"}  # the real model comes from the first document
        self.go(self.START)

    def doc_kind(self):
        if self.stack.currentIndex() == self.START and not self.reading:
            return None  # nothing chosen yet
        if self.ready_model:
            return self.ready_model.get("kind", "invoice")
        if self.prop:
            return self.prop.get("kind", "invoice")
        if self.want_kind:
            return self.want_kind
        if self.read_model:
            return self.read_model.get("kind", "invoice")
        return None

    def refresh_words(self):
        super().refresh_words()
        w = self.words()
        if len(getattr(self, "step_labels", [])) > 2:
            first = {"invoice": "1re facture", "form": "1er formulaire"}.get(w.kind, "Le premier")
            for k, name in enumerate(["Modèle", w.caps, first, "Lecture", "Vérification"]):
                self.step_labels[k].setText(f"{k + 1}  {name}")
        if getattr(self, "lay_h1", None):
            self.lay_h1.setText(f"Vérifiez {w.premier}")
            self.reread_btn.setToolTip(f"Relire {w.premier} avec les lignes et les informations choisies")

    def stepbar(self):
        w = super().stepbar()
        for k, (lb, name) in enumerate(zip(self.step_labels, ["Modèle", "Factures", "1re facture", "Lecture", "Vérification"])):
            lb.setText(f"{k + 1}  {name}")
        return w

    def go(self, i):
        i = 1 if i == 2 else i  # the base window still sends some screens to "Format": that is the files page now
        if i == self.START:
            self.fill_start()
        self.stack.setCurrentIndex(i)
        self.touch_idle()
        self.refresh_words()
        step = self.ORDER.index(i)
        for k, lb in enumerate(self.step_labels):
            lb.setProperty("on", "true" if k == step else "false")
            lb.style().unpolish(lb)
            lb.style().polish(lb)

    # ---------------- 3. the first document: a simple screen (summary, 3 numbered parts, advanced options folded)
    def page_models(self):
        w = QWidget(objectName="checkPage")
        w.setStyleSheet("#checkPage, #checkRight {background:white}")
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 16, 28, 16)
        v.setSpacing(8)
        self.lay_h1 = label("Vérifiez la première facture", "h1")
        v.addWidget(self.lay_h1)
        self.lay_sub = label("", "h2", wrap=True)
        v.addWidget(self.lay_sub)
        split = QSplitter()
        self.cut_view = CutView()
        self.cut_view.moved.connect(lambda: self.lay_note.setText("Lignes déplacées : cliquez « Relire »."))
        self.cut_view.back_to_first = lambda: self.show_view_page(0)
        # owner 2026-11-22: a document of several pages: ‹ › to look at its other pages
        page_box = QWidget()
        pv = QVBoxLayout(page_box)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(6)
        self.page_nav = QWidget()
        nav = QHBoxLayout(self.page_nav)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(8)
        nav_css = ("QPushButton{padding:0px 14px 4px 14px;font-size:28px;font-weight:800;border-radius:10px;min-width:34px}")
        self.page_prev = QPushButton("‹")
        self.page_next = QPushButton("›")
        for b, step, tip in ((self.page_prev, -1, "Page précédente"), (self.page_next, 1, "Page suivante")):
            b.setStyleSheet(nav_css)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=step: self.show_view_page(self.view_page + k))
        self.page_label = label("", "note")
        self.page_label.setAlignment(Qt.AlignCenter)
        nav.addStretch(1)
        nav.addWidget(self.page_prev)
        nav.addWidget(self.page_label)
        nav.addWidget(self.page_next)
        nav.addStretch(1)
        pv.addWidget(self.page_nav)
        pv.addWidget(self.cut_view, 1)
        self.page_nav.hide()
        self.view_page = 0
        self.left_stack = QStackedWidget()
        self.left_stack.addWidget(page_box)
        self.progress = ReadProgress()
        self.left_stack.addWidget(self.progress)
        split.addWidget(self.left_stack)
        right = QWidget(objectName="checkRight")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(14, 0, 8, 0)
        rv.setSpacing(10)
        # what was found
        rv.addWidget(label("Voici ce que FormScan a trouvé", "cardTitle"))
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.tiles = {}
        for k, text in (("info", "informations"), ("lines", "articles"), ("totals", "totaux"), ("tables", "autres tableaux")):
            box = QFrame()
            box.setStyleSheet("QFrame{background:#f3f7fc;border-radius:12px} QLabel{background:transparent}")
            bv = QVBoxLayout(box)
            bv.setContentsMargins(10, 8, 10, 8)
            num = label("–", align=Qt.AlignCenter)
            num.setStyleSheet("font-size:28px;font-weight:800;color:#0b3d5c")
            bv.addWidget(num)
            bv.addWidget(label(text, "note", align=Qt.AlignCenter))
            self.tiles[k] = (box, num)
            tiles.addWidget(box)
        rv.addLayout(tiles)
        self.state_line = label("", wrap=True)
        self.state_line.setTextFormat(Qt.RichText)
        rv.addWidget(self.state_line)
        self.lay_note = label("", "note", wrap=True)
        rv.addWidget(self.lay_note)
        nm = QHBoxLayout()
        self.name_label = label("<b>Nom du modèle</b>")
        nm.addWidget(self.name_label)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Nom de ce modèle")
        self.title_edit.setStyleSheet("padding:7px;border:2px solid #c9d7e6;border-radius:10px;background:white")
        nm.addWidget(self.title_edit, 1)
        rv.addLayout(nm)
        # 1. informations
        rv.addWidget(label("1.  Les informations", "cardTitle"))
        rv.addWidget(label("Décochez ce que vous ne voulez pas garder. Double-cliquez une valeur pour la corriger.", "note",
                           wrap=True))
        r1 = QHBoxLayout()
        self.fld_table = QTableWidget(0, 3)
        self.fld_table.setHorizontalHeaderLabels(["Garder", "Information", "Valeur lue"])
        self.fld_table.verticalHeader().setVisible(False)
        self.fld_table.verticalHeader().setDefaultSectionSize(40)
        self.fld_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.fld_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.fld_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.fld_table.setSelectionMode(QTableWidget.SingleSelection)
        check_style(self.fld_table)
        self.fld_table.itemChanged.connect(self.fld_edited)
        r1.addWidget(self.fld_table, 1)
        r1.addLayout(side_buttons([("✚ Sur la page", self.pick_on_page), ("− Supprimer", self.del_fld)]))
        rv.addLayout(r1)
        self.more_btn = QPushButton("")
        self.more_btn.setStyleSheet("border:none;color:#1b5fd1;text-align:left;padding:2px 4px;font-weight:600")
        self.more_btn.clicked.connect(self.toggle_more_fields)
        rv.addWidget(self.more_btn)
        self.fold_fields = True
        # 2. articles (invoices)
        self.cols_box = QWidget()
        cv = QVBoxLayout(self.cols_box)
        cv.setContentsMargins(0, 4, 0, 0)
        self.lines_title = label("2.  Les articles", "cardTitle")
        cv.addWidget(self.lines_title)
        self.prev_table = QTableWidget(0, 0)
        self.prev_table.verticalHeader().setVisible(False)
        self.prev_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.prev_table.verticalHeader().setDefaultSectionSize(34)
        self.prev_table.setMinimumHeight(200)
        self.prev_table.setStyleSheet("QTableWidget{font-size:16px} QHeaderView::section{font-size:15px;padding:6px}")
        cv.addWidget(self.prev_table, 1)
        # 3. totals
        cv.addWidget(label("3.  Les totaux", "cardTitle"))
        self.tot_table = QTableWidget(0, 2)
        self.tot_table.setHorizontalHeaderLabels(["Total", "Valeur"])
        self.tot_table.verticalHeader().setVisible(False)
        self.tot_table.horizontalHeader().setStretchLastSection(True)
        self.tot_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tot_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.tot_table.verticalHeader().setDefaultSectionSize(34)
        self.tot_table.setStyleSheet("QTableWidget{font-size:16px;background:#f3f7fc} QHeaderView::section{font-size:15px;padding:6px}")
        self.tot_table.currentCellChanged.connect(lambda r, *_: self.hl_total(r))
        cv.addWidget(self.tot_table)
        rv.addWidget(self.cols_box, 1)
        self.prev_info = label("", "note", wrap=True)  # kept for older code paths; the summary shows the state
        self.prev_info.hide()
        rv.addWidget(self.prev_info)
        # other tables of the page
        self.tables_box = QWidget()
        self.tables_lay = QVBoxLayout(self.tables_box)
        self.tables_lay.setContentsMargins(0, 8, 0, 0)
        self.tables_lay.setSpacing(6)
        rv.addWidget(self.tables_box)
        self.tables_box.hide()
        # advanced options, folded
        self.adv_btn = QPushButton("▸  Options avancées")
        self.adv_btn.setStyleSheet("text-align:left;padding:8px 14px;color:#5b6f86")
        self.adv_btn.clicked.connect(self.toggle_advanced)
        rv.addWidget(self.adv_btn)
        self.adv_box = QWidget()
        av = QVBoxLayout(self.adv_box)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(8)
        r0 = QHBoxLayout()
        r0.addWidget(label("<b>Type</b>"))
        self.kind_box = QComboBox()
        for k, text in KINDS:
            self.kind_box.addItem(text, k)
        self.kind_box.activated.connect(self.change_kind)
        r0.addWidget(self.kind_box, 1)
        self.reread_btn = QPushButton("↻  Relire")
        self.reread_btn.setToolTip("Relire avec les lignes et les informations choisies")
        self.reread_btn.clicked.connect(self.reread)
        r0.addWidget(self.reread_btn)
        self.ai_btn = QPushButton("Vérifier toute la page avec l'IA")
        self.ai_btn.setToolTip("L'IA relit toute la page et dit ce que FormScan n'a pas pris (1 à 3 minutes)")
        self.ai_btn.clicked.connect(self.check_whole_page)
        r0.addWidget(self.ai_btn)
        av.addLayout(r0)
        self.cut_help = label("<b>Les découpes</b> : si une partie est mal coupée, glissez la ligne de couleur sur la page, "
                              "puis « Relire ».", wrap=True)
        av.addWidget(self.cut_help)
        self.unused_title = label("", wrap=True)
        self.unused_title.setTextFormat(Qt.RichText)
        av.addWidget(self.unused_title)
        r3 = QHBoxLayout()
        from PySide6.QtWidgets import QListWidget
        self.unused_list = QListWidget()
        self.unused_list.setStyleSheet("QListWidget{background:#fffaf0;border:2px solid #f5d899;border-radius:12px;font-size:15px}"
                                       "QListWidget::item{padding:4px}")
        self.unused_list.itemDoubleClicked.connect(lambda _: self.add_unused())
        r3.addWidget(self.unused_list, 1)
        self.unused_btns = side_buttons([])  # double-click a line to make it an information
        r3.addLayout(self.unused_btns)
        av.addLayout(r3)
        self.cols_adv = QWidget()
        ca = QVBoxLayout(self.cols_adv)
        ca.setContentsMargins(0, 4, 0, 0)
        ca.addWidget(label("<b>Les colonnes des articles</b> : décochez pour ne pas garder, double-cliquez un nom pour "
                           "le changer, ajoutez une colonne si deux ont été collées.", wrap=True))
        r2 = QHBoxLayout()
        self.col_table = QTableWidget(0, 3)
        self.col_table.setHorizontalHeaderLabels(["Garder", "Nom de la colonne", "Type"])
        self.col_table.verticalHeader().setVisible(False)
        self.col_table.verticalHeader().setDefaultSectionSize(36)
        self.col_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.col_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.col_table.setSelectionMode(QTableWidget.SingleSelection)
        check_style(self.col_table)
        self.col_table.itemChanged.connect(self.col_edited)
        r2.addWidget(self.col_table, 1)
        r2.addLayout(side_buttons([("✚ Sur la page", self.pick_on_page), ("− Supprimer", self.del_col),
                                   ("↑  Monter", lambda: self.move_col(-1)), ("↓  Descendre", lambda: self.move_col(1))]))
        ca.addLayout(r2)
        av.addWidget(self.cols_adv)
        rv.addWidget(self.adv_box)
        self.adv_box.hide()
        rv.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:white}")
        scroll.setWidget(right)
        self.right_scroll = scroll
        split.addWidget(scroll)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([520, 820])
        v.addWidget(split, 1)
        bottom = QHBoxLayout()
        back = QPushButton("←  Retour")
        back.clicked.connect(lambda: self.go(1))
        bottom.addWidget(back)
        bottom.addStretch(1)
        self.lay_status = label("", "summary")
        bottom.addWidget(self.lay_status)
        bottom.addSpacing(14)
        self.confirm_btn = QPushButton("C'est bon, continuer  →", objectName="primary")
        self.confirm_btn.clicked.connect(self.confirm)
        bottom.addWidget(self.confirm_btn)
        v.addLayout(bottom)
        self.set_busy(True, "")
        return w

    def check_whole_page(self):
        if not self.prop or not self.ready:
            return
        self.set_busy(True, "L'IA relit toute la page…  (1 à 3 minutes)")
        self.ask_check.emit(self.prop["page_path"])

    def on_page_checked(self, d):
        self.set_busy(False, "")
        if "error" in d:
            QMessageBox.warning(self, "FormScan", f"La vérification n'a pas pu se faire :\n{d['error']}")
            return
        miss_f, miss_t = al.whole_page_missing(d["text"], self.fields, self.prop["raw"], self.xtables)
        if not miss_f and not miss_t:
            QMessageBox.information(self, "Vérification", "✔  L'IA ne voit rien de plus sur la page : tout est pris.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Vérification de toute la page")
        dlg.setMinimumWidth(720)
        lv = QVBoxLayout(dlg)
        lv.setContentsMargins(26, 22, 26, 20)
        lv.addWidget(label("L'IA voit aussi sur la page :", "h1"))
        boxes = []
        if miss_f:
            lv.addWidget(label("Cochez les informations à ajouter :", wrap=True))
            for name, value in miss_f[:15]:
                cb = QCheckBox(f"{name} :  {value}")
                cb.setChecked(True)
                cb.setStyleSheet("font-size:17px;padding:4px")
                lv.addWidget(cb)
                boxes.append((cb, name, value))
        for title, n in miss_t:
            lv.addWidget(label(f"• Un tableau « {title} » ({n} ligne{'s' if n > 1 else ''}) que FormScan n'a pas trouvé. "
                               "Pour le garder, utilisez « Sur la page » dans les colonnes.", "note", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        no = QPushButton("Fermer")
        no.clicked.connect(dlg.reject)
        row.addWidget(no)
        if boxes:
            ok = QPushButton("Ajouter", objectName="primary")
            ok.clicked.connect(dlg.accept)
            row.addWidget(ok)
        lv.addLayout(row)
        if dlg.exec() and boxes:
            used = {f["key"] for f in self.fields}
            for cb, name, value in boxes:
                if cb.isChecked():  # read on the whole page on the next documents (it was found there)
                    self.fields.append(al.make_field(name, value, used, self.kind()) | {"zone": "page"})
            self.fold_fields = False
            self.fill_fields()
            self.refresh_preview()
            self.lay_note.setText("✔  Informations ajoutées : elles seront lues sur les autres documents.")

    def toggle_advanced(self):
        on = not self.adv_box.isVisible()
        self.adv_box.setVisible(on)
        self.adv_btn.setText(("▾" if on else "▸") + "  Options avancées")
        if on:
            QTimer.singleShot(50, lambda: self.right_scroll.ensureWidgetVisible(self.adv_box, 0, 40))

    def toggle_more_fields(self):
        self.fold_fields = not self.fold_fields
        self.apply_fold()

    def apply_fold(self):
        """The important informations first (number, date, client, the yellow ones, the first 5): the rest behind a link."""
        t, n = self.fld_table, len(self.fields)
        flagged = {r for r in range(n) if t.item(r, 2) and t.item(r, 2).toolTip()}
        keep = {r for r, f in enumerate(self.fields) if f["key"] in ("numero", "date", "client")} | flagged | set(range(min(5, n)))
        hidden = 0
        for r in range(n):
            hide = self.fold_fields and r not in keep
            t.setRowHidden(r, hide)
            hidden += hide
        shown = n - hidden
        t.setFixedHeight(min(max(shown, 2), 12) * 40 + 46)
        self.more_btn.setVisible(n > len(keep) or not self.fold_fields)
        self.more_btn.setText(f"▸  Voir les {hidden} autres informations" if self.fold_fields and hidden else
                              "▴  Montrer moins")

    def set_busy(self, busy, text):
        for b in (self.reread_btn, self.confirm_btn, self.kind_box, self.ai_btn):
            b.setEnabled(not busy)
        self.right_scroll.widget().setEnabled(not busy)  # nothing on the right can be clicked while the AI reads
        self.lay_status.setText(text)
        self.busy_text = text

    def show_progress(self, on):
        """The first reading: the progress card where the page will be; then the page."""
        if on:
            name = Path(self.first_job()[0]).name if self.jobs else ""
            self.progress.start(name, self.want_kind or "invoice", not self.ready)
            self.left_stack.setCurrentIndex(1)
        else:
            self.progress.finish()
            self.left_stack.setCurrentIndex(0)

    def on_step(self, name):
        if self.left_stack.currentIndex() == 1:
            self.progress.step(name)
        elif getattr(self, "busy_text", "") and name != "Repérage des informations sur la page":
            self.lay_status.setText(f"{self.busy_text.rstrip('…. ')} · {name}…")  # « Relire »: the step in the status line

    def first_job(self):
        return self.jobs[0]

    def view_pages(self):
        """The pages of the first document (only the first one for a one-page document)."""
        try:
            return fa.pages_of(self.first_job()) if self.jobs else []
        except Exception:  # noqa: BLE001
            return []

    def show_view_page(self, i):
        """Show page i of the first document on the check screen (owner 2026-11-22: ‹ › between its pages). Page 1 is
        the one with the bands, the places and the drawing; the others are shown to look at, zoom and move."""
        pages = self.view_pages() if self.prop else []
        n = max(1, len(pages))
        i = max(0, min(n - 1, i))
        self.view_page = i
        self.page_nav.setVisible(n > 1)
        self.page_prev.setEnabled(i > 0)
        self.page_next.setEnabled(i < n - 1)
        self.page_label.setText(f"Page {i + 1} / {n}" + ("" if i == 0 else "  ·  vue seulement (réglages sur la page 1)"))
        if not self.prop:
            return
        if i == 0:
            inv_kind = self.prop.get("kind") == "invoice"
            self.cut_view.load(self.prop["page_path"], self.prop.get("cuts") if inv_kind else [])
            return
        if self.cut_view.select_mode:  # a box is being drawn on page 1: not on another page
            self.cut_view.select_mode = False
            self.cut_view.viewport().unsetCursor()
        path, page = pages[i]
        out = fa.TMP / f"vue_page_{i}_{abs(hash((str(path), page))) % 10 ** 8}.png"
        if not out.exists():
            try:
                fa.TMP.mkdir(parents=True, exist_ok=True)
                invoice.open_page(path, page).convert("RGB").save(out)
            except Exception as e:  # noqa: BLE001
                fa.log.warning("page %s: %s", i + 1, e)
                self.page_label.setText(f"Page {i + 1} / {n}  ·  impossible d'ouvrir cette page")
                return
        self.cut_view.load(out, [], view_only=True)

    def kind(self):
        return self.prop["kind"] if self.prop else "invoice"

    def check_first_pages(self) -> bool:
        """Invoices of several pages: show the pages taken for the first one; the user removes, adds or moves pages."""
        d = fa.PagesDialog(self, fa.pages_of(self.jobs[0]), self.pool, self.doc_pages, self.file_count, self.words())
        if not d.exec():
            return False
        self.pool += [x for x in d.added if x not in self.pool]
        chosen = d.chosen
        removed = set(fa.pages_of(self.jobs[0])) - set(chosen)  # a page taken out of the first invoice is not read
        self.pool = [x for x in self.pool if x not in removed]
        if len(chosen) != self.doc_pages:
            k = len(chosen)
            box = QMessageBox(self)
            w = self.words()
            box.setWindowTitle(f"Pages par {w.one}")
            box.setIcon(QMessageBox.Question)
            box.setText(f"{w.up(w.premier)} a maintenant {k} page{'s' if k > 1 else ''}, mais vous avez dit "
                        f"{self.doc_pages} pages par {w.one}.\n\n{w.up(w.toutes)} de ce modèle ont-{'elles' if w.fem else 'ils'} "
                        f"{k} page{'s' if k > 1 else ''} ?")
            yes = box.addButton(f"Oui, {k} page{'s' if k > 1 else ''} par {w.one}", QMessageBox.YesRole)
            no = box.addButton(f"Non, garder {self.doc_pages} pages", QMessageBox.NoRole)
            box.addButton("Annuler", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is yes:
                if k == 1:
                    self.first_doc = None
                    self.set_doc_pages(1)
                    self.jobs.remove(chosen[0]) if chosen[0] in self.jobs else None
                    self.jobs.insert(0, chosen[0])
                    self.fill_file_list()
                    return True
                self.doc_pages = k
                self.show_pages_note()
            elif box.clickedButton() is not no:
                return False
        self.first_doc = chosen
        self.regroup()
        return True

    def start(self):  # "Lancer la lecture": read the first document only, then the check screen
        if not self.jobs:
            return
        if self.doc_pages > 1 and not self.rapid and not self.check_first_pages():  # quick: one document, nothing to ask
            return
        if not self.fit_batch():
            self.refresh_license()
            return
        self.refresh_license()
        if not self.ensure_engine():
            return
        self.prop, self.boxes, self.grid, self.grid_key = None, {}, None, None
        self.cut_view.load(None, [])
        self.page_nav.hide()
        self.lay_sub.setText(f"Lecture {self.words().de_premier} : <b>{Path(self.first_job()[0]).name}</b>…")
        for t in (self.fld_table, self.col_table, self.prev_table):
            t.setRowCount(0)
        self.prev_info.setText("")
        self.lay_note.setText("")
        self.title_edit.setText("")
        self.set_busy(True, "Lecture en cours…")
        pages = fa.pages_of(self.first_job())
        self.worker.last_page = pages[-1] if len(pages) > 1 else None
        self.worker.second_page = [tuple(j[:2]) for j in self.jobs[1:4]] or None  # forms: blanks filled (up to 3 docs)
        self.go(0)
        self.show_progress(True)
        if not self.ready:
            self.pending_propose = True
            self.lay_status.setText("Démarrage du modèle IA…")
            self.ask_order()
            return
        self.ask_propose.emit(self.first_job()[0], self.first_job()[1], None, "", self.want_kind or "", None)
        self.ask_order()

    def on_loaded(self, secs):
        direct = getattr(self, "pending_start", False)  # a ready model was waiting for the engine
        self.pending_start = False
        super().on_loaded(secs)
        if direct:
            self.started = time.perf_counter()
            self.worker.stop = False
            self.reading = True
            self.ask_run.emit(list(self.jobs), self.read_model)  # the full model (hidden columns are still read)
        if getattr(self, "pending_propose", False):
            self.pending_propose = False
            self.lay_status.setText("Lecture en cours…")
            self.on_step("Préparation de la page")
            self.ask_propose.emit(self.first_job()[0], self.first_job()[1], None, "", self.want_kind or "", None)

    def on_proposed(self, prop):
        if "error" in prop:
            self.set_busy(False, "")
            self.show_progress(False)
            w = self.words()
            QMessageBox.warning(self, "FormScan", f"{w.up(w.premier)} n'a pas pu être lu{w.e} :\n{prop['error']}")
            if not self.prop:
                self.go(2)
            return
        if (not prop.get("reread") and not prop.get("known") and self.want_kind and prop.get("kind") != self.want_kind
                and not self._forcing):
            self._forcing = True
            self.lay_status.setText("Lecture comme " + ("facture" if self.want_kind == "invoice" else "formulaire") + "…")
            self.ask_propose.emit(self.first_job()[0], self.first_job()[1], None, prop["page_path"], self.want_kind, None)
            return
        self._forcing = False
        if prop.get("reread") and self.prop:
            kept = ("transcript", "boxes", "tables") + (("totals",) if self.worker.last_page else ())  # totals of the last page
            keep = {k: self.prop["raw"].get(k) for k in kept if self.prop["raw"].get(k)}
            self.prop.update(raw=dict(prop["raw"], **keep), cuts=prop["cuts"], page_path=prop["page_path"], seconds=prop["seconds"])
            al.first_values(self.fields, prop["raw"])
            self.lay_note.setText("✔  Relu.")
        else:
            self.prop = prop
            self.fields = [dict(f) for f in prop["fields"]]
            self.columns = [dict(c) for c in prop["columns"]]
            self.totals = prop["totals"]
            self.xtables = [dict(t) for t in prop.get("tables", [])]
            self.fold_fields = True
            self.title_edit.setText(prop.get("title") or Path(self.first_job()[0]).stem)
            self.lay_note.setText("")
        known = self.prop.get("known")
        inv_kind = self.kind() == "invoice"
        self.kind_box.setCurrentIndex(0 if inv_kind else 1)
        self.cut_help.setVisible(inv_kind)
        self.cols_box.setVisible(inv_kind)
        self.cols_adv.setVisible(inv_kind)
        name = Path(self.first_job()[0]).name
        what = "cette facture" if inv_kind else "ce formulaire"
        self.title_edit.setVisible(not self.rapid)
        self.name_label.setVisible(not self.rapid)
        self.lay_sub.setText(("<b>⚡ Lecture rapide</b> (modèle non gardé). " if self.rapid else "")
                             + (f"Modèle reconnu : <b>{known['title']}</b>. " if known else "")
                             + f"Voici comment FormScan a compris {what} (<b>{name}</b>). Corrigez si besoin, puis continuez."
                             + (f"<br><b>{self.words().cap} de {self.doc_pages} pages</b> : vous réglez ici la page 1. Les articles des "
                                "autres pages sont lus avec les mêmes colonnes, et les totaux sont pris sur la dernière page."
                                if self.doc_pages > 1 else ""))
        if self.left_stack.currentIndex() == 1:
            self.show_progress(False)
        self.view_page = 0
        self.show_view_page(0)
        self.fill_fields()
        self.fill_cols()
        self.refresh_preview()
        self.fill_tables()
        n = len(self.jobs) - 1
        self.confirm_btn.setText(f"C'est bon, lire les {n} autres  →" if n > 1 else "C'est bon, lire l'autre  →" if n
                                 else "C'est bon, voir le résultat  →")
        self.set_busy(False, f"Lu en {self.prop['seconds']:.0f} s")

    def current_model(self):
        known = self.prop.get("known") or {}
        return al.build_model(self.kind(), self.cut_view.cuts() if self.cut_view.handles else self.prop["cuts"], self.fields,
                              self.columns, self.totals, self.prop["raw"], self.title_edit.text().strip(),
                              mid=known.get("id", "") or self.new_id(),
                              tables=self.xtables)

    def new_id(self):
        """A new model never takes the folder of a saved one (same title = « … (2) »), so it never mixes with it."""
        root = RAPID_DIR if self.rapid else AUTO_DIR
        base = al.slug(self.title_edit.text().strip())[:40] or f"modele_{int(time.time())}"
        mid, k = base, 2
        while (root / mid).exists() and (self.read_model is None or Path(self.read_model.get("_dir", "")) != root / mid):
            mid, k = f"{base}_{k}", k + 1
        return mid

    # ---------------- the other tables of the page (stage 2)
    def fill_tables(self):
        lay = self.tables_lay
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.xwidgets = []
        self.tables_box.setVisible(bool(self.xtables))
        if not self.xtables:
            return
        n = len(self.xtables)
        lay.addWidget(label(f"<b>{'Autre tableau trouvé' if n == 1 else f'{n} autres tableaux trouvés'} sur la page</b> : "
                            "décochez pour ne pas le garder, changez son nom si besoin. Il est lu aussi sur les autres "
                            f"{self.words().many} et enregistré à part (une feuille Excel par tableau).", wrap=True))
        for i, t in enumerate(self.xtables):
            head = QHBoxLayout()
            keep = QCheckBox()
            keep.setChecked(not t.get("hidden"))
            keep.toggled.connect(lambda on, k=i: self.xtables[k].update(hidden=not on))
            head.addWidget(keep)
            name = QLineEdit(t["title"])
            name.setStyleSheet("padding:5px;border:2px solid #c9d7e6;border-radius:8px;background:white;font-weight:700")
            name.textEdited.connect(lambda s, k=i: self.xtables[k].update(title=s.strip() or self.xtables[k]["title"]))
            head.addWidget(name, 1)
            rows = invoice.parse_lines(t.get("raw", ""), t["columns"])
            head.addWidget(label(f"{len(rows)} ligne{'s' if len(rows) > 1 else ''}", "note"))
            box = QWidget()
            box.setLayout(head)
            lay.addWidget(box)
            tw = QTableWidget(len(rows), len(t["columns"]))
            tw.setHorizontalHeaderLabels([c["name"] for c in t["columns"]])
            tw.verticalHeader().setVisible(False)
            tw.setEditTriggers(QTableWidget.NoEditTriggers)
            tw.verticalHeader().setDefaultSectionSize(30)
            tw.setStyleSheet("QTableWidget{font-size:14px} QHeaderView::section{font-size:13px;padding:5px}")
            for r, row in enumerate(rows):
                for c, col in enumerate(t["columns"]):
                    tw.setItem(r, c, QTableWidgetItem(str(row.get(col["key"], ""))))
            tw.resizeColumnsToContents()
            tw.setFixedHeight(tw.horizontalHeader().sizeHint().height() + 30 * max(1, min(len(rows), 10)) + 8)  # every row is there; more than 10: scroll inside
            tw.setSelectionMode(QTableWidget.SingleSelection)
            lay.addWidget(tw)
            t["_grid"] = self.xgrid(t, len(rows))
            self.xwidgets.append(tw)
            tw.currentCellChanged.connect(lambda r, c, *_, k=i: self.hl_xcell(k, r, c))
            self.track(tw, lambda r, c, k=i: self.xcell_box(k, r, c))

    # ---------------- informations
    def fill_fields(self):
        t = self.fld_table
        t.blockSignals(True)
        t.setRowCount(len(self.fields))
        for r, f in enumerate(self.fields):
            keep = QTableWidgetItem()
            keep.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            keep.setCheckState(Qt.Unchecked if f.get("hidden") else Qt.Checked)
            t.setItem(r, 0, keep)
            t.setItem(r, 1, QTableWidgetItem(f["name"]))
            val = QTableWidgetItem(f["value"] if f.get("value") is not None else "— cliquez « Relire »")
            if f.get("value") is None:
                val.setForeground(QColor("#8aa0b8"))
            t.setItem(r, 2, val)
        t.setColumnWidth(0, 78)
        t.setColumnWidth(1, 220)
        t.blockSignals(False)
        self.paint_field_flags()
        self.apply_fold()
        self.refresh_unused()

    def paint_field_flags(self):
        if not self.prop:
            return
        flags = al.parse_with(self.current_model(), self.prop["raw"], [dict(f) for f in self.fields])["flags"]
        self.fld_table.blockSignals(True)
        for r, f in enumerate(self.fields):
            it = self.fld_table.item(r, 2)
            reason = flags.get(f"header.{f['key']}")
            it.setBackground(fa.YELLOW if reason else QColor("white"))
            it.setToolTip(reason or "")
        self.fld_table.blockSignals(False)

    def refresh_unused(self):
        lines = al.unused_lines(self.fields, (self.prop or {}).get("raw", {}).get("transcript", "")) if self.prop else []
        self.unused_list.clear()
        self.unused_list.addItems(lines)
        self.unused_list.setVisible(bool(lines))
        for i in range(self.unused_btns.count()):
            w = self.unused_btns.itemAt(i).widget()
            if w:
                w.setVisible(bool(lines))
        self.unused_list.setFixedHeight(min(len(lines), 5) * 30 + 14)
        if not self.prop or not self.prop.get("raw", {}).get("transcript"):
            self.unused_title.setText("")
        elif lines:
            self.unused_title.setText(f"<b>Texte lu mais pas utilisé ({len(lines)})</b> : vérifiez qu'il ne manque rien. "
                                      "Double-cliquez une ligne pour en faire une information.")
        else:
            self.unused_title.setText("<span style='color:#1f7a3e'>✔  Tout le texte lu sur la page est dans les informations.</span>")

    def add_unused(self):
        it = self.unused_list.currentItem() or self.unused_list.item(0)
        if not it or not self.prop:
            return
        line = it.text()
        name, sep, value = line.partition(":")
        if not sep or not value.strip():
            name, value = "Nouvelle information", line
        f = al.make_field(name.strip(), value.strip(), {x["key"] for x in self.fields}, self.kind())
        self.fields.append(f)
        self.fill_fields()
        self.refresh_preview()
        r = len(self.fields) - 1
        self.fld_table.setCurrentCell(r, 1)
        if not sep:
            self.fld_table.editItem(self.fld_table.item(r, 1))
            self.lay_note.setText("Donnez un nom à cette information.")

    def fld_edited(self, it):
        r = it.row()
        if not 0 <= r < len(self.fields):
            return
        f = self.fields[r]
        if it.column() == 0:
            f["hidden"] = it.checkState() != Qt.Checked
        elif it.column() == 1 and it.text().strip():
            al.rename_field(self.fields, r, it.text().strip())
        elif it.column() == 2 and f.get("value") is not None:
            f["value"] = it.text().strip()
        self.refresh_preview()
        self.paint_field_flags()
        self.refresh_unused()

    def add_fld(self):
        self.fold_fields = False
        if not self.prop:
            return
        r = self.fld_table.currentRow()
        r = len(self.fields) - 1 if r < 0 else r
        self.fields.insert(r + 1, al.add_field(self.fields, "Nouvelle information", self.kind()))
        self.fill_fields()
        self.fld_table.setCurrentCell(r + 1, 1)
        self.fld_table.editItem(self.fld_table.item(r + 1, 1))
        self.lay_note.setText(f"Tapez le nom de l'information (comme sur {self.words().le}), puis cliquez « Relire ».")

    def del_fld(self):
        r = self.fld_table.currentRow()
        if self.prop and 0 <= r < len(self.fields):
            self.fields.pop(r)
            self.fill_fields()
            self.refresh_preview()

    # ---------------- columns
    def fill_cols(self):
        t = self.col_table
        t.blockSignals(True)
        t.setRowCount(len(self.columns))
        for r, c in enumerate(self.columns):
            keep = QTableWidgetItem()
            keep.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            keep.setCheckState(Qt.Unchecked if c.get("hidden") else Qt.Checked)
            t.setItem(r, 0, keep)
            t.setItem(r, 1, QTableWidgetItem(c["name"]))
            ty = QTableWidgetItem(TYPES.get(c.get("type"), "Texte"))
            ty.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            ty.setForeground(QColor("#5b6f86"))
            t.setItem(r, 2, ty)
        t.setColumnWidth(0, 78)
        t.setColumnWidth(2, 100)
        t.setFixedHeight(min(max(len(self.columns), 2), 7) * 36 + 46)
        t.blockSignals(False)

    def col_edited(self, it):
        r = it.row()
        if not 0 <= r < len(self.columns):
            return
        if it.column() == 0:
            self.columns[r]["hidden"] = it.checkState() != Qt.Checked
        elif it.column() == 1 and it.text().strip():
            al.rename(self.columns, r, it.text().strip())
        self.refresh_preview()

    def changed_structure(self, select):
        al.guess_types(self.columns, self.prop["raw"]["lines"])
        self.fill_cols()
        if 0 <= select < len(self.columns):
            self.col_table.selectRow(select)
        self.refresh_preview()

    def add_col(self):
        if not self.prop:
            return
        r = self.col_table.currentRow()
        r = len(self.columns) - 1 if r < 0 else r
        self.columns.insert(r + 1, al.new_column(self.columns))
        self.changed_structure(r + 1)

    def del_col(self):
        r = self.col_table.currentRow()
        if self.prop and 0 <= r < len(self.columns) and len(self.columns) > 1:
            self.columns.pop(r)
            self.changed_structure(min(r, len(self.columns) - 1))

    def move_col(self, d):
        r = self.col_table.currentRow()
        if self.prop and 0 <= r < len(self.columns) and 0 <= r + d < len(self.columns):
            self.columns[r], self.columns[r + d] = self.columns[r + d], self.columns[r]
            self.changed_structure(r + d)

    # ---------------- preview
    def refresh_preview(self):
        if not self.prop:
            return
        m = self.current_model()
        inv = al.parse_with(m, self.prop["raw"], [dict(f) for f in self.fields])
        view = al.finish({k: (v if k != "lines" else [dict(x) for x in v]) for k, v in inv.items()}, m)
        if self.kind() == "invoice":
            cols = m["columns"]
            npos = sum(1 for c in cols if not c.get("box"))
            key = (tuple(m["cuts"]), npos, len(inv["lines"]), self.prop["page_path"])
            if key != self.grid_key:
                self.grid_key = key
                self.grid = al.table_grid(Image.open(self.prop["page_path"]).convert("RGB"), m["cuts"], npos, len(inv["lines"]))
            t = self.prev_table
            t.setColumnCount(len(cols))
            t.setHorizontalHeaderLabels([c["name"] + ("  (non gardée)" if c.get("hidden") else "") for c in cols])
            t.setRowCount(len(inv["lines"]))
            for r, ln in enumerate(inv["lines"]):
                for c, col in enumerate(cols):
                    it = QTableWidgetItem(str(ln.get(col["key"], "")))
                    if col.get("hidden"):
                        it.setForeground(QColor("#a8b6c5"))
                    elif f"lines.{r}.{col['key']}" in view["flags"]:
                        it.setBackground(fa.YELLOW)
                        it.setToolTip(view["flags"][f"lines.{r}.{col['key']}"])
                    t.setItem(r, c, it)
            t.resizeColumnsToContents()
        tots = "  ·  ".join(f"{x['name']} : <b>{inv['totals'].get(x['key']) or '—'}</b>" for x in al.view_model(m)["totals"])
        n = len(view["flags"])
        what = f"dans {self.words().ce}"
        state = (f"<span style='color:#8a5a00'>⚠  {n} valeur{'s' if n > 1 else ''} à vérifier : "
                 + "; ".join(sorted(set(view["flags"].values()))[:3]) + "</span>") if n else \
            f"<span style='color:#1f7a3e'>✔  Rien d'anormal {what}.</span>"
        kept = sum(1 for f in self.fields if not f.get("hidden"))
        info = f"{kept} information{'s' if kept > 1 else ''} gardée{'s' if kept > 1 else ''}"
        self.prev_info.setText((f"<b>Totaux</b>  {tots}<br>" if tots else "") + f"{info}<br><b>{state}</b>")
        # the summary at the top: what was found, and one clear line
        inv_kind = self.kind() == "invoice"
        nt = sum(1 for x in al.view_model(m)["totals"] if inv["totals"].get(x["key"]))
        xt = sum(1 for t in self.xtables if not t.get("hidden"))
        for k, val, show in (("info", kept, True), ("lines", len(inv["lines"]), inv_kind), ("totals", nt, inv_kind),
                             ("tables", xt, bool(self.xtables))):
            self.tiles[k][1].setText(str(val))
            self.tiles[k][0].setVisible(show)
        self.lines_title.setText(f"2.  Les articles ({len(inv['lines'])})")
        self.fill_totals(m, inv)
        self.tot_label_text = ("  ·  ".join(f"{x['name']} : <b>{inv['totals'].get(x['key']) or '—'}</b>"
                                            for x in al.view_model(m)["totals"]) or "Aucun total trouvé")
        if n:
            self.state_line.setText(f"⚠  <b>{n} valeur{'s' if n > 1 else ''} à vérifier</b> (en jaune) : comparez avec la page à gauche.")
            self.state_line.setStyleSheet("background:#fff4d6;border:1px solid #f5c95b;border-radius:12px;padding:10px 14px;"
                                          "color:#6b4a00;font-size:17px")
        else:
            self.state_line.setText("✔  <b>Tout est cohérent.</b> Vérifiez seulement les noms et les numéros.")
            self.state_line.setStyleSheet("background:#e3f6e8;border:1px solid #8fd3a5;border-radius:12px;padding:10px 14px;"
                                          "color:#1f5f33;font-size:17px")

    def change_kind(self, i):
        k = self.kind_box.itemData(i)
        if not self.prop or k == self.kind():
            return
        self.want_kind = k
        self.set_busy(True, "Nouvelle lecture…")
        self.ask_propose.emit(self.first_job()[0], self.first_job()[1], None, self.prop["page_path"], k, None)

    def reread(self):
        if not self.prop:
            return
        self.set_busy(True, "Relecture…")
        self.lay_note.setText("")
        cuts = self.cut_view.cuts() if (self.kind() == "invoice" and self.cut_view.handles) else self.prop["cuts"]
        fields = [{k: v for k, v in f.items() if k != "value"} for f in self.fields if not f.get("hidden") and not f.get("box")]
        self.ask_propose.emit(self.first_job()[0], self.first_job()[1], cuts, self.prop["page_path"], self.kind(), fields)

    # ---------------- highlight: table <-> page
    def on_located(self, d):
        if not self.prop or d["page_path"] != self.prop["page_path"]:
            return
        old = {k: v for k, v in (self.boxes or {}).items() if k.startswith("tot.")}
        self.boxes = old | d["boxes"]
        if self.read_model is not None and self.stack.currentIndex() != 0:
            self.read_model["boxes"] = self.boxes
            try:  # confirmed before the places were found: they go into the saved model too (stamp check, hover)
                mj = Path(self.read_model["_dir"]) / "model.json"
                saved = json.loads(mj.read_text(encoding="utf-8"))
                saved["boxes"] = self.boxes
                mj.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
        n = sum(1 for f in self.fields if f["key"] in self.boxes)
        self.lay_note.setText(f"✔  Cliquez une information, une colonne ou une case : elle s'allume sur la page "
                              f"({n} information{'s' if n > 1 else ''} repérée{'s' if n > 1 else ''}). Double-cliquez la page pour la revoir en entier.")

    def hl_field(self, r):
        if not (0 <= r < len(self.fields)):
            return
        box = self.boxes.get(self.fields[r]["key"])
        if box:
            self.cut_view.highlight(box)
        elif not self.boxes:
            self.lay_note.setText("Repérage des informations sur la page en cours… (environ une minute)")

    def col_x(self, i):
        """x range (page fractions) of article column i: its own box when chosen on the page, else the table's ruled lines."""
        if not 0 <= i < len(self.columns):
            return None
        c = self.columns[i]
        if c.get("box"):
            return c["box"]
        g = self.grid or {}
        j = [x for x in self.columns if not x.get("box")].index(c)
        return g["cols"][j] if g.get("cols") and j < len(g["cols"]) else None

    def hl_col(self, r):
        g, x = self.grid or {}, self.col_x(r)
        if g and x:
            self.cut_view.highlight([x[0], g["box"][1], x[1], g["box"][3]])

    def hl_cell(self, r, c):
        g = self.grid or {}
        if not g or r < 0:
            return
        self.cut_view.highlight(self.cell_box(r, c))

    def cell_box(self, r, c):
        g = self.grid or {}
        if not g:
            return None
        y1, y2 = g["rows"][r] if 0 <= r < len(g.get("rows", [])) else (g["box"][1], g["box"][3])
        x1, x2 = self.col_x(c) or (g["box"][0], g["box"][2])
        return [x1, y1, x2, y2]

    def find_at(self, fx, fy):
        """('field', row) / ('total', row) / ('xcell', table, row, col) / ('xtable', table) / ('cell', row, col) /
        ('col', col) / None for a point of the page."""
        inside = lambda b: b[0] <= fx <= b[2] and b[1] <= fy <= b[3]  # noqa: E731
        near = lambda b: inside([b[0] - 0.01, b[1] - 0.006, b[2] + 0.01, b[3] + 0.006])  # noqa: E731
        for r, f in enumerate(self.fields):
            b = self.boxes.get(f["key"])
            if b and near(b):
                return ("field", r)
        for r in range(self.tot_table.rowCount()):
            b = self.boxes.get(self.tot_key(r))
            if b and near(b):
                return ("total", r)
        for k, t in enumerate(self.xtables):
            if t.get("box") and inside(t["box"]) and k < len(self.xwidgets):
                g = t.get("_grid") or {}
                r = next((i for i, (a, b) in enumerate(g.get("rows", [])) if a <= fy <= b), -1)
                c = next((i for i, (a, b) in enumerate(g.get("cols") or []) if a <= fx <= b), 0)
                return ("xcell", k, r, c) if r >= 0 else ("xtable", k)
        g = self.grid or {}
        if self.kind() == "invoice" and g and inside(g["box"]):
            c = next((i for i in range(len(self.columns)) if (self.col_x(i) or [9, 9])[0] <= fx <= (self.col_x(i) or [9, 9])[1]), -1)
            r = next((i for i, (a, b) in enumerate(g.get("rows", [])) if a <= fy <= b), -1)
            if r >= 0:
                return ("cell", r, max(c, 0))
            if c >= 0:
                return ("col", c)
        return None

    # totals: one row per total in the "3. Les totaux" list, their place on the page is found with the informations
    def fill_totals(self, m, inv):
        t = self.tot_table
        t.blockSignals(True)
        tots = al.view_model(m)["totals"]
        self.tot_keys = [x["key"] for x in tots]
        t.setRowCount(len(tots))
        for r, x in enumerate(tots):
            t.setItem(r, 0, QTableWidgetItem(x["name"]))
            t.setItem(r, 1, QTableWidgetItem(str(inv["totals"].get(x["key"]) or "—")))
        t.resizeColumnToContents(0)
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + 36 * max(1, len(tots)) + 6)
        t.blockSignals(False)

    def tot_key(self, r):
        keys = getattr(self, "tot_keys", [])
        return "tot." + keys[r] if 0 <= r < len(keys) else ""

    def hl_total(self, r):
        box = self.boxes.get(self.tot_key(r))
        if box:
            self.cut_view.highlight(box)

    # the other tables: rows and columns from their ruled lines
    def xgrid(self, t, n_rows):
        try:
            if not (self.prop and t.get("box")):
                return None
            return al.box_grid(Image.open(self.prop["page_path"]).convert("RGB"), t["box"], len(t["columns"]), n_rows)
        except Exception:  # noqa: BLE001
            fa.log.exception("xgrid")
            return None

    def xcell_box(self, k, r, c):
        t = self.xtables[k] if 0 <= k < len(self.xtables) else None
        if not t or not t.get("box"):
            return None
        g = t.get("_grid") or {}
        box = t["box"]
        y = g["rows"][r] if 0 <= r < len(g.get("rows", [])) else (box[1], box[3])
        x = g["cols"][c] if g.get("cols") and 0 <= c < len(g["cols"]) else (box[0], box[2])
        return [x[0], y[0], x[1], y[1]]

    def hl_xcell(self, k, r, c):
        if r >= 0:
            self.cut_view.highlight(self.xcell_box(k, r, c))

    def track(self, t, box_of):
        """Mouse over a row of a list on the right: the same thing is framed on the page (and brought into view)."""
        t.setMouseTracking(True)

        def entered(r, c):
            try:
                box = box_of(r, c)
            except Exception:  # noqa: BLE001
                box = None
            self.cut_view.show_hover(box)
            if box:
                self.cut_view.bring(box)

        t.cellEntered.connect(entered)

    def reveal(self, t, r, c):
        """Bring row r of table t into view: inside the table, then the whole right panel scrolled to it."""
        it = t.item(r, c) or t.item(r, 0)
        if not it:
            return
        t.scrollToItem(it)
        rect = t.visualItemRect(it)
        p = t.viewport().mapTo(self.right_scroll.widget(), rect.center())
        self.right_scroll.ensureVisible(p.x(), p.y(), 60, max(90, rect.height() * 3))

    def page_hovered(self, fx, fy):
        hit = self.find_at(fx, fy)
        if not hit:
            self.cut_view.show_hover(None)
            QToolTip.hideText()
            return
        c = 1
        if hit[0] == "field":
            f = self.fields[hit[1]]
            self.cut_view.show_hover(self.boxes[f["key"]])
            tip = f"{f['name']} : {f.get('value') or '—'}"
            t, r = self.fld_table, hit[1]
            if t.isRowHidden(r):  # behind « Voir les autres informations »: open the list
                self.fold_fields = False
                self.apply_fold()
        elif hit[0] == "total":
            t, r = self.tot_table, hit[1]
            self.cut_view.show_hover(self.boxes.get(self.tot_key(r)))
            tip = f"{t.item(r, 0).text()} : {t.item(r, 1).text()}"
        elif hit[0] in ("xcell", "xtable"):
            k = hit[1]
            x, t = self.xtables[k], self.xwidgets[k]
            if hit[0] == "xcell" and hit[2] < t.rowCount():
                r, c = hit[2], min(hit[3], max(t.columnCount() - 1, 0))
                self.cut_view.show_hover(self.xcell_box(k, r, c))
                it = t.item(r, c)
                col = x["columns"][c]["name"] if c < len(x["columns"]) else ""
                tip = f"{x['title']} — {col} : {it.text() if it else ''}"
            else:
                r, c = 0, 0
                self.cut_view.show_hover(x["box"])
                tip = f"Tableau : {x['title']}"
        elif hit[0] == "cell":
            self.cut_view.show_hover(self.cell_box(hit[1], hit[2]))
            it = self.prev_table.item(hit[1], hit[2])
            tip = f"{self.columns[hit[2]]['name']} : {it.text() if it else ''}"
            t, r, c = self.prev_table, hit[1], hit[2]
        else:  # a column title: the column in the articles list
            g, x = self.grid, self.col_x(hit[1])
            self.cut_view.show_hover([x[0], g["box"][1], x[1], g["box"][3]])
            tip = f"Colonne : {self.columns[hit[1]]['name']}"
            t, r, c = self.prev_table, 0, hit[1]
        QToolTip.showText(QCursor.pos(), tip, self.cut_view)
        if t.rowCount() == 0:
            return
        t.blockSignals(True)  # show the row in the list without zooming the page
        if hit[0] == "col":
            t.selectColumn(c)
        elif t is self.prev_table or t in self.xwidgets:
            t.setCurrentCell(r, c)
        else:
            t.selectRow(r)
        self.reveal(t, r, c)
        t.blockSignals(False)

    # ---------------- choose an area on the page: an information or a column the reading did not find
    def pick_on_page(self):
        if not self.prop:
            return
        if self.view_page:  # the boxes are drawn on page 1
            self.show_view_page(0)
        self.cut_view.fit()
        self.cut_view.start_select()
        self.lay_note.setText("✚  Dessinez un cadre sur la page avec la souris : autour d'une information (son libellé et sa "
                              "valeur), ou autour d'une colonne du tableau (avec son titre).  Molette : zoom.  "
                              "Clic droit maintenu : déplacer la page.")

    def area_selected(self, box):
        cy = (box[1] + box[3]) / 2
        cuts = self.cut_view.cuts() if self.cut_view.handles else self.prop.get("cuts")
        mode = "column" if (self.kind() == "invoice" and cuts and cuts[0] <= cy <= cuts[1]) else "field"
        self.set_busy(True, "Lecture de la zone…")
        self.lay_note.setText("Lecture de la zone choisie…")
        self.ask_area.emit(self.prop["page_path"], {"box": box, "grid": self.grid} if mode == "column" else box, mode)

    def on_area_read(self, d):
        self.set_busy(False, "")
        if "error" in d or not self.prop or d.get("page_path") != self.prop["page_path"]:
            self.lay_note.setText(f"⚠  La zone n'a pas pu être lue : {d.get('error', '')}")
            return
        if d["mode"] == "field":
            # the label and the value apart ('MF : X — Tél : Y' = 2 informations; 'FACTURE N° 123', 'Le 01/02' too)
            pairs = invoice.label_pairs(d["text"].strip())
            used = {x["key"] for x in self.fields}
            added, known = [], []
            have = {invoice._fold(x.get("value") or ""): x["name"] for x in self.fields if x.get("value")}
            for lab, value in pairs:
                fv = invoice._fold(value)
                twin = next((k for k in have if fv and al_same_value(k, fv)), None)
                if twin:  # already found by the reading ('20/11/2026' in 'Le 20/11/2026'): no double
                    known.append(f"{have[twin]} (« {value.strip()[:30]} »)")
                    continue
                f = al.make_field(lab or "Nouvelle information", value.strip(), used, self.kind())
                f.update(box=d["box"], label="zone choisie sur la page", box_label=lab or "")
                self.boxes[f["key"]] = d["box"]
                self.fields.append(f)
                added.append(f)
            if not added:
                self.lay_note.setText("ℹ  Déjà trouvé par la lecture : " + ", ".join(known) + ". Rien n'a été ajouté.")
                return
            self.fill_fields()
            self.refresh_preview()
            r = len(self.fields) - 1
            self.fld_table.setCurrentCell(r, 1)
            named = all(f.get("box_label") for f in added)
            if not named:
                self.fld_table.editItem(self.fld_table.item(r, 1))
            what = " · ".join(f"{f['name']} = « {str(f['value'])[:30]} »" for f in added)
            self.lay_note.setText(f"✔  {'Informations ajoutées' if len(added) > 1 else 'Information ajoutée'} depuis la page : "
                                  f"{what}. Lue{'s' if len(added) > 1 else ''} au même endroit sur les autres "
                                  f"{self.words().many}, sans le libellé." + ("" if named else " Donnez-lui un nom.")
                                  + (f"  Déjà trouvé : {', '.join(known)}." if known else ""))
        else:
            col = d["column"]
            title, values = col["title"], col["values"]
            used = {c["key"] for c in self.columns}
            k = al.col_key(title)
            if not k or k in used:
                k = al.slug(title)[:24] or "col"
                base, i = k, 2
                while k in used:
                    k, i = f"{base}_{i}", i + 1
            self.columns.append({"key": k, "name": title, "title": title, "box": col["box"], "values": values})
            self.changed_structure(len(self.columns) - 1)
            self.cut_view.highlight([col["box"][0], (self.grid or {}).get("box", d["box"])[1], col["box"][1],
                                     (self.grid or {}).get("box", d["box"])[3]])
            r = len(self.columns) - 1
            if not col.get("title_found"):
                self.col_table.editItem(self.col_table.item(r, 1))
            self.lay_note.setText(f"✔  Colonne « {title} » ajoutée depuis la page : le titre est lu dans la ligne des titres, "
                                  f"{len(values)} valeurs dans les lignes des articles. Elle sera lue au même endroit sur les "
                                  f"autres {self.words().many}." + ("" if col.get("title_found") else " Donnez-lui un nom."))



    def page_clicked(self, fx, fy):
        hit = self.find_at(fx, fy)
        if not hit:
            return
        if hit[0] == "field":
            self.fld_table.setCurrentCell(hit[1], 1)
            self.reveal(self.fld_table, hit[1], 1)
            self.hl_field(hit[1])  # zoom even when the mouse over it had already chosen this row
        elif hit[0] == "total":
            self.tot_table.setCurrentCell(hit[1], 1)
            self.reveal(self.tot_table, hit[1], 1)
            self.hl_total(hit[1])
        elif hit[0] == "xcell" and hit[2] < self.xwidgets[hit[1]].rowCount():
            t = self.xwidgets[hit[1]]
            c = min(hit[3], max(t.columnCount() - 1, 0))
            t.setCurrentCell(hit[2], c)
            self.reveal(t, hit[2], c)
            self.hl_xcell(hit[1], hit[2], c)
        elif hit[0] in ("xcell", "xtable"):
            self.cut_view.highlight(self.xtables[hit[1]]["box"])
        elif hit[0] == "cell":
            self.prev_table.setCurrentCell(hit[1], hit[2])
            self.reveal(self.prev_table, hit[1], hit[2])
            self.hl_cell(hit[1], hit[2])
        else:
            self.hl_col(hit[1])
            self.prev_table.selectColumn(hit[1])

    # ---------------- go
    def confirm(self):
        if not self.prop:
            return
        if self.kind() == "invoice" and self.cut_view.handles:
            self.prop["cuts"] = self.cut_view.cuts()
        if not self.title_edit.text().strip():
            self.title_edit.setText(Path(self.first_job()[0]).stem)
        model = self.current_model()
        model["pages"] = self.doc_pages
        if self.doc_pages > 1:
            try:
                model["page_sigs"] = [[round(float(v), 4) for v in fa.page_order.page_sig(*x)]
                                      for x in fa.pages_of(self.first_job())]
            except Exception:
                model.pop("page_sigs", None)
        model["boxes"] = self.boxes
        model["_page_path"] = self.prop["page_path"]  # the worker gives the places it found later for this page
        model["grid_cols"] = (self.grid or {}).get("cols")
        for f in model["header"]:  # printed without a label: read at its place, like a box drawn by the user
            b = self.boxes.get(f["key"]) if f.get("no_label") and not f.get("box") else None
            if b and (b[2] - b[0]) < 0.9 and (b[3] - b[1]) < 0.08:  # a real place, not « the whole zone »
                w = b[2] - b[0]
                f.update(box=[max(0.0, b[0] - 0.01), max(0.0, b[1] - 0.003), min(1.0, b[2] + max(0.02, 0.25 * w)),
                              min(1.0, b[3] + 0.003)], box_label="", label="zone repérée sur la page",
                         box_lines=1)
                # one line on the first page: one line read (a small line just under a title is not part of it)
        d = al.save_model(model, Image.open(self.prop["page_path"]).convert("RGB"), RAPID_DIR if self.rapid else AUTO_DIR)
        invoice._ALIGN.pop(str(d), None)  # the example may have changed
        model["_dir"] = d
        self.read_model, self.model = model, al.view_model(model)
        reread_first = (any(f.get("value") is None for f in self.fields if not f.get("hidden"))
                        or len(fa.pages_of(self.first_job())) > 1)  # page 1 only was read: read the whole invoice
        path, page = self.first_job()[:2]
        if not reread_first:
            first = al.finish(al.parse_with(model, self.prop["raw"], self.fields), model)
            first.update(view=self.prop["page_path"], file=path, page=page + 1, seconds=self.prop["seconds"])
            if not os.environ.get("SCAN_SHOT"):
                self.lic.consume(len(fa.pages_of(self.first_job())))  # the trial counts pages (2026-11-22)
        self.offset = 0 if reread_first else 1
        self.results = ([] if reread_first else [first]) + [None] * (len(self.jobs) - self.offset)
        if self.offset and len(self.jobs) == 1:
            self.fill_review()
            self.go(4)
            return
        self.done_list.clear()
        self.bar.setRange(0, len(self.jobs))
        self.bar.setFormat("%v / %m")
        self.bar.setValue(self.offset)
        if self.offset:
            self.add_done(first)
        self.stop_btn.setEnabled(True)
        self.go(3)
        self.started = time.perf_counter() - (self.prop["seconds"] if self.offset else 0)
        self.worker.stop = False
        self.reading = True
        self.ask_run.emit(list(self.jobs[self.offset:]), model)
        self.ask_order()

    @staticmethod
    def doc_name(inv):
        h = inv.get("header", {})
        if h.get("numero"):
            return f"N° {h['numero']}"
        first = next((v for v in h.values() if v), "")
        return first[:28] or Path(inv.get("file", "?")).name

    def add_done(self, inv):
        self.bar.setValue(sum(1 for r in self.results if r))
        n = len(inv["flags"])
        txt = f"✔   {self.doc_name(inv)} — tout est cohérent" if not n else f"⚠   {self.doc_name(inv)} — {n} valeur{'s' if n > 1 else ''} à vérifier"
        it = QListWidgetItem(f"{txt}   ({Path(inv['file']).name}, {inv['seconds']:.0f} s)")
        it.setForeground(QColor("#1f7a3e") if not n else QColor("#8a5a00"))
        self.done_list.addItem(it)
        self.done_list.scrollToBottom()

    # ---------------- 4. the others (worker indexes start after the first document when it was reused)
    def on_page_started(self, i):
        super().on_page_started(i + self.offset)

    def on_progress(self, i, inv):
        if self.take_skipped(i + self.offset, inv):  # an empty page or another document: put aside, reported at the end
            return
        inv = al.finish(inv, self.read_model)
        if inv.get("align", {}).get("method") == "none":
            inv["flags"]["header._doc"] = ("Cette facture ne ressemble pas à la première : vérifiez-la." if self.words().fem
                                           else "Ce formulaire ne ressemble pas au premier : vérifiez-le.")
        n = int(inv.get("n_pages", 1))
        if self.doc_pages > 1 and n != self.doc_pages and "error" not in inv:
            inv["flags"]["header._pages"] = (f"{self.words().up(self.words().ce)} a {n} page{'s' if n > 1 else ''} au lieu de {self.doc_pages} : "
                                             "vérifiez qu'il ne manque pas une page.")
        self.page_flag(self.jobs[i + self.offset], inv)
        self.results[i + self.offset] = inv
        self.add_done(inv)
        self.refresh_license()

    # ---------------- 5. review: a form has no articles and no totals; names instead of "N° ?"
    def show_invoice(self, row):
        super().show_invoice(row)
        self.tabs.setTabVisible(1, bool(self.model.get("columns")))
        self.tabs.setTabVisible(2, bool(self.model.get("totals")))
        self.show_tables()

    def show_tables(self):
        """Review: one tab per other table of the model, editable (cell ids tables.<key>.<row>.<column>)."""
        inv = self.cur()
        tabs = [t for t in self.model.get("tables", []) if not t.get("hidden")]
        if [t["key"] for t in tabs] != list(self.xtabs):
            for w in self.xtabs.values():
                i = self.tabs.indexOf(w)
                if i >= 0:
                    self.tabs.removeTab(i)
            self.xtabs = {}
            for t in tabs:
                w = self.make_table([])
                self.xtabs[t["key"]] = w
                self.tabs.addTab(w, t["title"])
        if not inv:
            return
        self.loading = True
        fl = inv.get("flags", {})
        for t in tabs:
            w, rows = self.xtabs[t["key"]], inv.get("tables", {}).get(t["key"], [])
            cols = [c for c in t["columns"] if not c.get("hidden")]
            w.setColumnCount(len(cols))
            w.setHorizontalHeaderLabels([c["name"] for c in cols])
            w.setRowCount(len(rows))
            for r, ln in enumerate(rows):
                for c, col in enumerate(cols):
                    cid = f"tables.{t['key']}.{r}.{col['key']}"
                    self.put(w, r, c, ln.get(col["key"], ""), cid, flags=fl)
            w.resizeColumnsToContents()
            self.tabs.setTabText(self.tabs.indexOf(w), f"{t['title']} ({len(rows)})")
        self.loading = False

    def cell_edited(self, it):
        cid = it.data(Qt.UserRole) if it else None
        if self.loading or not cid or not cid.startswith("tables."):
            return super().cell_edited(it)
        _, key, r, col = cid.split(".", 3)
        inv = self.cur()
        inv.setdefault("tables", {}).setdefault(key, [])[int(r)][col] = it.text().strip()

    def show_reason(self):
        super().show_reason()
        inv, m = self.cur(), self.read_model
        if not inv or not m or self.stack.currentIndex() != 4:
            return
        t = self.tabs.currentWidget()
        # owner 2026-11-22: a click in « Détail TVA » (an other table) framed the cell of « Articles » on the page:
        # every tab but Informations / Totaux was taken for the articles tab
        if t not in (self.t_head, self.t_tot) and t not in self.xtabs.values():
            t = self.t_lines
        it = t.currentItem()
        cid = it.data(Qt.UserRole) if it else None
        pm = self.view.item.pixmap()
        if not cid or pm.isNull():
            highlight(self.view, None, 1, 1)
            return
        part, *rest = cid.split(".")
        box = None
        starts = inv.get("page_starts")
        if part == "header":
            box = (m.get("boxes") or {}).get(rest[0])
            if box and starts and len(starts) > 1:  # the pages are one under the other: page 1 is the top part
                k = starts[1]
                box = [box[0], box[1] * k, box[2], box[3] * k]
        elif part == "tables":  # an other table (Détail TVA, emballages…): its place on the page, the clicked row inside
            tb = next((x for x in m.get("tables", []) if x["key"] == rest[0]), None)
            rows = inv.get("tables", {}).get(rest[0], [])
            if tb and tb.get("box") and not (starts and len(starts) > 1):
                x1, y1, x2, y2 = tb["box"]
                n = len(rows)
                g = tb.get("_grid") or {}
                r = min(int(rest[1]), n - 1) if n and len(rest) > 1 else -1
                if r >= 0 and len(g.get("rows", [])) > r:  # the grid found on the first document: the exact cell
                    ckeys = [c["key"] for c in tb["columns"]]
                    ci = ckeys.index(rest[2]) if len(rest) > 2 and rest[2] in ckeys else -1
                    cx = g["cols"][ci] if 0 <= ci < len(g.get("cols", [])) else (x1, x2)
                    box = [cx[0], g["rows"][r][0], cx[1], g["rows"][r][1]]
                elif r >= 0:  # no grid: a title row + n rows of the same height, the row clicked
                    h = (y2 - y1) / (n + 1)
                    box = [x1, y1 + h * (r + 1), x2, y1 + h * (r + 2)]
                else:
                    box = [x1, y1, x2, y2]
        elif part == "lines" and starts and len(starts) > 1:
            box = None  # articles of several pages: no single table to point at
        elif part == "lines" and m.get("columns"):
            path = inv.get("view")
            if path not in self.view_grids:  # this invoice's own table (its row count differs from the first one)
                img = Image.open(path).convert("RGB")
                cuts = al.detect_cuts(img) or m.get("cuts")
                npos = sum(1 for c in m["columns"] if not c.get("box"))
                self.view_grids[path] = al.table_grid(img, cuts, npos, len(inv["lines"])) if cuts else None
            g = self.view_grids[path]
            if g:
                col = next((c for c in m["columns"] if c["key"] == rest[1]), None)
                pos = [c for c in m["columns"] if not c.get("box")]
                r = int(rest[0])
                y1, y2 = g["rows"][r] if r < len(g["rows"]) else (g["box"][1], g["box"][3])
                if col and col.get("box"):
                    x1, x2 = col["box"]
                elif col in pos and g.get("cols") and pos.index(col) < len(g["cols"]):
                    x1, x2 = g["cols"][pos.index(col)]
                else:
                    x1, x2 = g["box"][0], g["box"][2]
                box = [x1, y1, x2, y2]
        highlight(self.view, box, pm.width(), pm.height())

    def refresh_list(self):
        super().refresh_list()
        self.keep_btn.setVisible(self.rapid and bool(self.read_model))
        for k, inv in enumerate(self.results):
            it = self.inv_list.item(k)
            n = len(inv["flags"])
            it.setText(f"{'✔' if not n else '⚠'}  {self.doc_name(inv)}\n     {Path(inv['file']).name}"
                       + (f" · {inv['n_pages']} pages" if inv.get("n_pages", 1) > 1 else "")
                       + (f"\n     {n} à vérifier" if n else ""))
        tot, bad, w = len(self.results), sum(1 for i in self.results if i["flags"]), self.words()
        self.summary.setText(f"{w.n(tot)} {w.adj('lu', k=tot)}   ·   ✔ {tot - bad} {w.adj('cohérent', k=tot - bad)}"
                             + (f"   ·   ⚠ {bad} à vérifier" if bad else ""))

    def new_batch(self):
        if QMessageBox.question(self, "Nouvelle lecture", "Commencer une nouvelle lecture ? "
                                "Pensez à enregistrer le fichier avant.") == QMessageBox.Yes:
            self.clear_files()
            self.results = []
            self.go(self.START)

    # ---------------- 1. start: small boxes on the left (new model, quick use), the ready models next to them
    def page_start(self):
        w, v, _ = self.page_frame("Que voulez-vous lire ?", "À gauche : créer un nouveau modèle, ou une lecture rapide pour "
                                  "quelques documents à lire une seule fois. À droite : vos modèles déjà prêts.")
        from PySide6.QtWidgets import QGridLayout

        row = QHBoxLayout()
        row.setSpacing(28)
        left = QVBoxLayout()
        left.setSpacing(18)
        left.addWidget(self.small_tile("+", "Nouveau modèle", "Un nouveau fournisseur ou un nouveau formulaire, "
                                       "gardé pour la prochaine fois.", "#17b8a8,stop:1 #1b5fd1", lambda: self.pick_start(None)))
        left.addWidget(self.small_tile("»", "Lecture rapide", "Quelques copies à lire une seule fois. "
                                       "Le modèle n'est pas gardé.", "#f6a821,stop:1 #e8681c",
                                       lambda: self.pick_start(None, rapid=True)))
        left.addStretch(1)
        row.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(12)
        # many models: a search box and the count above the list (owner 2026-11-19)
        self.models_bar = QWidget()
        bar = QHBoxLayout(self.models_bar)
        bar.setContentsMargins(0, 0, 8, 0)
        self.models_count = label("", "cardTitle")
        self.models_count.setStyleSheet("font-size:18px")
        bar.addWidget(self.models_count)
        bar.addStretch(1)
        self.model_search = QLineEdit()
        self.model_search.setPlaceholderText("🔍  Chercher un modèle (nom, fournisseur, information…)")
        self.model_search.setClearButtonEnabled(True)
        self.model_search.setMinimumWidth(420)
        self.model_search.setStyleSheet("QLineEdit{padding:9px 14px;border:2px solid #c9d7e6;border-radius:20px;"
                                        "background:white;font-size:15px} QLineEdit:focus{border-color:#1b5fd1}")
        self.model_search.textChanged.connect(lambda _t: self.place_cards())
        bar.addWidget(self.model_search)
        right.addWidget(self.models_bar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        # a scroll bar the user sees: wide, blue, rounded
        scroll.setStyleSheet(
            "QScrollBar:vertical{background:#e6eef7;width:16px;margin:2px;border-radius:7px}"
            "QScrollBar::handle:vertical{background:#1b5fd1;min-height:60px;border-radius:6px}"
            "QScrollBar::handle:vertical:hover{background:#174fb0}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:none}")
        holder = QWidget()
        self.start_grid = QGridLayout(holder)
        self.start_grid.setSpacing(18)
        self.start_grid.setContentsMargins(0, 0, 10, 0)
        scroll.setWidget(holder)
        self.start_scroll = scroll
        self._cards, self._cols = [], 0
        self._start_resize = _OnResize(self.relayout_cards)
        scroll.viewport().installEventFilter(self._start_resize)
        right.addWidget(scroll, 1)
        row.addLayout(right, 1)
        v.addLayout(row, 1)
        return w

    def fill_start(self):
        self.rapid = False
        self.keep_btn.hide()
        g = self.start_grid
        while g.count():
            it = g.takeAt(0)
            wd = it.widget()
            if wd:
                wd.hide()
                wd.setParent(None)
                wd.deleteLater()
        for r in range(g.rowCount()):
            g.setRowStretch(r, 0)
        for c, _ in self._cards + ([(self._none, '')] if getattr(self, '_none', None) else []):  # cards hidden by a search
            c.hide()
            c.setParent(None)
            c.deleteLater()
        self._cards, self._none = [], None
        models = sorted(invoice.load_models(AUTO_DIR) if AUTO_DIR.exists() else [],
                        key=lambda m: -(m["_dir"] / "model.json").stat().st_mtime)
        self.models_bar.setVisible(bool(models))
        if not models:
            hint = label("Aucun modèle prêt pour l'instant.<br>Créez-en un avec <b>+ Nouveau modèle</b> : "
                         "il apparaîtra ici, prêt à l'emploi.", "note", wrap=True, align=Qt.AlignCenter)
            hint.setTextFormat(Qt.RichText)
            hint.setStyleSheet("border:2px dashed #c9d7e6;border-radius:18px;padding:40px;font-size:17px")
            g.addWidget(hint, 0, 0, 1, 2)
            g.setRowStretch(1, 1)
            return
        for m in models:
            words = [m.get("title", ""), "formulaire fiche" if m.get("kind") == "form" else "facture"]
            words += [f.get("name", "") for f in m.get("header", [])] + [c.get("name", "") for c in m.get("columns") or []]
            self._cards.append((self.model_card(m), _fold(" ".join(words))))
        self._none = label("", "note", wrap=True, align=Qt.AlignCenter)
        self._none.setStyleSheet("border:2px dashed #c9d7e6;border-radius:18px;padding:30px;font-size:16px")
        self._cols = 0
        self.place_cards()

    def card_columns(self):
        return 3 if self.start_scroll.viewport().width() >= 1080 else 2

    def relayout_cards(self):
        if self._cards and self.card_columns() != self._cols:
            self.place_cards(keep_scroll=True)

    def place_cards(self, keep_scroll=False):
        """Show the cards that match the search, in 2 or 3 columns (3 on a wide window)."""
        if not self._cards:
            return
        g = self.start_grid
        while g.count():
            g.takeAt(0)
        for r in range(g.rowCount()):
            g.setRowStretch(r, 0)
        for c in range(4):
            g.setColumnStretch(c, 0)
        words = _fold(self.model_search.text()).split()
        shown = [c for c, text in self._cards if all(wd in text for wd in words)]
        for c, _ in self._cards:
            c.setVisible(c in shown)
        cols = self._cols = self.card_columns()
        for i, c in enumerate(shown):
            g.addWidget(c, i // cols, i % cols)
        for c in range(cols):
            g.setColumnStretch(c, 1)
        n, total = len(shown), len(self._cards)
        if not shown:
            self._none.setText(f"Aucun modèle ne correspond à « {self.model_search.text().strip()} ».")
            g.addWidget(self._none, 0, 0, 1, cols)
            self._none.show()
        else:
            self._none.hide()
        g.setRowStretch((max(n, 1) + cols - 1) // cols + 1, 1)
        self.models_count.setText(f"{total} modèle{'s' if total > 1 else ''}" if n == total
                                  else f"{n} sur {total} modèles")
        if not keep_scroll:
            self.start_scroll.verticalScrollBar().setValue(0)

    def small_tile(self, icon, title, text, grad, on_click):
        card = fa.Card()
        card.setFixedWidth(270)
        card.setCursor(Qt.PointingHandCursor)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(18, 18, 18, 18)
        cv.setSpacing(8)
        top = QHBoxLayout()
        ic = label(icon, align=Qt.AlignCenter)
        ic.setFixedSize(52, 52)
        ic.setStyleSheet(f"background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {grad});color:white;"
                         "border-radius:26px;font-size:30px;font-weight:700")
        top.addWidget(ic)
        t = label(title, "cardTitle")
        t.setStyleSheet("font-size:20px")
        top.addWidget(t, 1)
        cv.addLayout(top)
        cv.addWidget(label(text, "cardText", wrap=True))
        b = QPushButton("Commencer  →")
        b.setStyleSheet("padding:8px 14px")
        b.clicked.connect(on_click)
        cv.addWidget(b)
        card.clicked.connect(on_click)
        card.setStyleSheet("#card{border:2px dashed #9fbbe0;background:#f8fbff} #card:hover{border-color:#1b5fd1}")
        return card

    def model_card(self, m):
        """A compact card (about 9 fit on the screen): picture, name, kind and date, the first informations, buttons."""
        card = fa.Card()
        card.setFixedHeight(196)
        card.setMinimumWidth(330)
        card.setCursor(Qt.PointingHandCursor)
        card.setToolTip("Cliquez pour utiliser ce modèle")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)
        h = QHBoxLayout()
        h.setSpacing(14)
        img = QLabel()
        img.setPixmap(QPixmap(str(m["_dir"] / m["example"])).scaled(80, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        img.setStyleSheet("border:1px solid #dbe5f0;border-radius:4px;background:white")
        img.setFixedWidth(84)
        h.addWidget(img, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        t = label(m["title"], "cardTitle")
        t.setStyleSheet("font-size:17px")
        t.setToolTip(m["title"])
        col.addWidget(t)
        kind = "Formulaire" if m.get("kind") == "form" else "Facture"
        when = time.strftime("%d/%m/%Y", time.localtime((m["_dir"] / "model.json").stat().st_mtime))
        np_ = int(m.get("pages", 1) or 1)
        meta = label(f"{kind}  ·  {np_} page{'s' if np_ > 1 else ''}  ·  {when}", "cardText")
        meta.setStyleSheet("font-size:13px;color:#5b6b7b")
        col.addWidget(meta)
        names = [f["name"] for f in m["header"]] + [c["name"] for c in (m.get("columns") or []) if not c.get("hidden")]
        infos = label(", ".join(names[:5]) + ("…" if len(names) > 5 else ""), "cardText", wrap=True)
        infos.setStyleSheet("font-size:13px")
        infos.setMaximumHeight(40)
        infos.setToolTip("\n".join(names))
        col.addWidget(infos)
        col.addStretch(1)
        h.addLayout(col, 1)
        outer.addLayout(h, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        use = QPushButton("Utiliser ce modèle  →", objectName="primary")
        use.setStyleSheet("padding:6px 10px;font-size:15px")
        use.clicked.connect(lambda _=False, mm=m: self.pick_start(mm))
        row.addWidget(use, 1)
        edit = QPushButton("Modifier")
        edit.setToolTip(f"Lire {fa.Words(m.get('kind', 'invoice')).premier} et revoir les informations et les colonnes de ce modèle")
        edit.clicked.connect(lambda _=False, mm=m: self.pick_start(mm, edit=True))
        rm = QPushButton("")  # the Windows bin symbol, in red
        rm.setToolTip("Supprimer ce modèle")
        rm.setFixedWidth(46)
        rm.clicked.connect(lambda _=False, mm=m: self.delete_model(mm))
        edit.setStyleSheet("padding:6px 10px;font-size:14px")
        rm.setStyleSheet("QPushButton{padding:6px 8px;font-family:'Segoe MDL2 Assets';font-size:16px;color:#c0392b}"
                         "QPushButton:hover{background:#fdecea;border-color:#c0392b}")
        row.addWidget(edit)
        row.addWidget(rm)
        outer.addLayout(row)
        card.clicked.connect(lambda mm=m: self.pick_start(mm))
        return card

    def delete_model(self, m):
        if QMessageBox.question(self, "Supprimer", f"Supprimer le modèle « {m['title']} » ?") == QMessageBox.Yes:
            import shutil

            shutil.rmtree(m["_dir"], ignore_errors=True)
            invoice._ALIGN.pop(str(m["_dir"]), None)
            self.fill_start()

    def reset_session(self):
        """Every choice on the start page begins clean (owner 2026-11-21): no file, folder, first reading, field, column
        or result of the last time is shown or reused."""
        import shutil

        self.clear_files()
        self.results = []
        self.prop, self.fields, self.columns, self.totals, self.read_model, self.offset = None, [], [], [], None, 1
        self.xtables, self.xtabs, self.boxes, self.grid, self.grid_key = [], {}, {}, None, None
        self.ready_model, self.first_doc, self.order_problems, self.job_rank = None, None, {}, {}
        self.model = {"id": "auto"}
        wk = self.worker
        wk.last_page = wk.second_page = wk.models_root = None
        wk.located_boxes = None
        wk.held, wk.force = set(), False
        for t in (self.fld_table, self.col_table, self.prev_table):
            t.setRowCount(0)
        self.cut_view.load(None, [])
        self.page_nav.hide()
        for x in ("prev_info", "lay_note", "title_edit"):
            if getattr(self, x, None) is not None:
                getattr(self, x).setText("")
        self.done_list.clear()
        if RAPID_DIR.exists():  # a quick reading of before is gone for good
            for d in RAPID_DIR.iterdir():
                invoice._ALIGN.pop(str(d), None)
            shutil.rmtree(RAPID_DIR, ignore_errors=True)
        for k in [k for k in invoice._ALIGN if not Path(k).exists()]:  # deleted models: their page is forgotten too
            invoice._ALIGN.pop(k, None)
        self.doc_pages = 1

    def pick_start(self, m, edit=False, rapid=False):
        rapid = rapid and m is None
        if m is None:
            d = fa.PageCountDialog(self, 1, self.want_kind or "invoice", ask_kind=True, rapid=rapid)
            n = d.ask()
            if n is None:
                return
            kind = d.kind_value()
        else:
            n = int(m.get("pages", 1) or 1)
            kind = m.get("kind", "invoice")
        self.reset_session()
        self.rapid, self.want_kind = rapid, kind
        if edit and m is not None:
            self.worker.models_root = [m]  # « Revoir » : the first page is read with this model, no other one
        if n != self.doc_pages:
            self.set_doc_pages(n)
        self.show_pages_note()
        self.pages_btn.setVisible((m is None and not rapid) or edit)  # a ready model keeps its number of pages
        self.ready_model = None if (m is None or edit) else m
        w = fa.Words(self.want_kind)
        if self.rapid:
            self.files_title.setText(f"<b>⚡ Lecture rapide : {w.un} seul{'e' if w.fem else ''}.</b> Ajoutez ses pages "
                                     "(photos, scans ou PDF), quel que soit leur nombre : elles sont lues ensemble comme "
                                     f"{w.un} seul{'e' if w.fem else ''}. Rien n'est gardé comme modèle.")
        elif m is None:
            self.files_title.setText(f"Nouveau modèle de {w.many}. Ajoutez des {w.many} <b>du même genre</b> (photos, scans ou "
                                     f"PDF) : FormScan lit {w.premier}, vous vérifiez, puis il lit les autres.")
        elif edit:
            self.files_title.setText(f"Modèle <b>{m['title']}</b> à revoir. Ajoutez les {w.many} : FormScan lit {w.premier} "
                                     "avec ce modèle, vous vérifiez, puis il lit les autres.")
        else:
            self.files_title.setText(f"Modèle <b>{m['title']}</b>. Ajoutez les {w.many} (photos, scans ou PDF) : "
                                     f"FormScan les lit tou{'tes' if w.fem else 's'} avec ce modèle.")
        self.go(1)

    # ---------------- quick reading: ONE document, every page added belongs to it (owner 2026-11-21)
    def rapid_pages(self, pages):
        pages = list(dict.fromkeys(tuple(x) for x in pages))
        self.first_doc = None
        if len(pages) <= 1:
            self.doc_pages, self.pool, self.jobs = 1, [], pages
        else:
            self.doc_pages, self.pool, self.jobs = len(pages), pages, [fa.job_of(pages)]
        self.fill_file_list()
        self.show_pages_note()

    def add_paths(self, paths):
        if not self.rapid:
            return super().add_paths(paths)
        pages = self.all_pages()
        for p in paths:
            p = Path(p)
            if p.suffix.lower() in fa.EXTS and p.exists():
                pages += [(str(p), k) for k in range(self.file_count(p))]
        self.rapid_pages(pages)

    def remove_selected(self):
        if not self.rapid or self.doc_pages == 1:
            return super().remove_selected()
        if self.file_list.selectedItems():  # the one document (all its pages) is taken away
            self.rapid_pages([])

    def show_pages_note(self):
        super().show_pages_note()
        if self.rapid:
            w = self.words()
            n = len(fa.pages_of(self.jobs[0])) if self.jobs else 0
            self.pages_note.setVisible(True)
            self.pages_note.setToolTip("")
            self.pages_note.setText(f"<b>⚡ Lecture rapide = {w.un} seul{'e' if w.fem else ''}.</b>  "
                                    + (f"Ses {n} pages sont lues ensemble, dans l'ordre des noms." if n > 1 else
                                       "Toutes les pages ajoutées (images ou PDF) sont lues ensemble, dans l'ordre des noms."))

    def files_go(self):
        if not self.jobs:
            return
        if not self.ready_model:
            self.start()  # a new kind (or a model to revise): the first document, then the check screen
            return
        if not self.fit_batch():
            self.refresh_license()
            return
        self.refresh_license()
        if not self.ensure_engine():
            return
        m = self.ready_model
        (m["_dir"] / "model.json").touch()  # most recently used first on the start page
        self.read_model, self.model = m, al.view_model(m)
        self.offset = 0
        self.results = [None] * len(self.jobs)
        self.done_list.clear()
        self.bar.setRange(0, len(self.jobs))
        self.bar.setValue(0)
        self.bar.setFormat("%v / %m")
        self.stop_btn.setEnabled(True)
        self.go(3)
        self.started = time.perf_counter()
        if not self.ready:
            self.read_now.setText("Démarrage du modèle IA…")
            self.pending_start = True  # the base window starts the reading when the engine is ready
            return
        self.worker.stop = False
        self.reading = True
        self.ask_run.emit(list(self.jobs), m)

    def keep_model(self):
        """Quick use, but the user changed his mind: copy the model into the saved ones."""
        import shutil
        from PySide6.QtWidgets import QInputDialog

        m = self.read_model
        if not m or not self.rapid:
            return
        name, ok = QInputDialog.getText(self, "Garder ce modèle", "Nom du modèle :", text=m.get("title") or "")
        if not ok:
            return
        src = Path(m["_dir"])
        dst = AUTO_DIR / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, dirs_exist_ok=True)
        if name.strip():
            import json

            j = dst / "model.json"
            data = json.loads(j.read_text(encoding="utf-8"))
            data["title"] = name.strip()
            j.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        self.rapid = False
        self.keep_btn.hide()
        QMessageBox.information(self, "Modèle gardé", "Ce modèle est enregistré : il apparaîtra sur la page d'accueil.")

    # ---------------- save: the format is chosen here
    def update_save_label(self):
        self.save_btn.setText("Enregistrer le résultat  →")

    def save(self):
        from PySide6.QtWidgets import QDialog

        d = QDialog(self)
        d.setWindowTitle("Enregistrer")
        d.setMinimumWidth(860)
        v = QVBoxLayout(d)
        v.setContentsMargins(30, 26, 30, 24)
        v.setSpacing(14)
        v.addWidget(label("Sous quelle forme voulez-vous le résultat ?", "h1"))
        n = len(self.results)
        ww = self.words()
        v.addWidget(label(f"{ww.n(n)} {ww.adj('lu', k=n)}. Les valeurs à vérifier restent "
                          "marquées en jaune dans le fichier.", "h2", wrap=True))
        if n > 1:  # several documents: all in one file (same table) or one file each
            from PySide6.QtWidgets import QRadioButton
            v.addWidget(label(f"Vous avez {ww.n(n)} : comment les enregistrer ?", "h2", wrap=True))
            one = QRadioButton(f"Tout dans un seul fichier  (tous dans le même tableau)")
            sheets = QRadioButton(f"Excel : une feuille pour chaque document  (un classeur, {n} feuilles + le résumé)")
            each = QRadioButton(f"Un fichier pour chaque document  ({n} fichiers dans un dossier)")
            for b in (one, sheets, each):
                b.setStyleSheet("font-size:17px;padding:4px")
                v.addWidget(b)
            cur = getattr(self, "split", False)
            (each if cur is True else sheets if cur == "sheets" else one).setChecked(True)
            one.toggled.connect(lambda on: on and setattr(self, "split", False))
            sheets.toggled.connect(lambda on: on and setattr(self, "split", "sheets"))
            each.toggled.connect(lambda on: on and setattr(self, "split", True))
            v.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(18)
        info = {"excel": ("Excel", "#1f8f4e", "X", f"Un tableau : une ligne par {ww.one}" +
                          (", et une feuille avec tous les articles." if self.model.get("columns") else ".") +
                          " À copier, trier, calculer."),
                "word": ("Word", "#2b5cb8", "W", f"Un fichier modifiable : une page par {ww.one}."),
                "pdf": ("PDF", "#c8382c", "PDF", f"Un rapport prêt à imprimer ou à envoyer, une page par {ww.one}.")}
        choice = {}
        for key, (name, color, letter, text) in info.items():
            card = fa.Card()
            card.select(key == self.fmt)
            cv = QVBoxLayout(card)
            cv.setContentsMargins(20, 22, 20, 22)
            ic = label(letter, align=Qt.AlignCenter)
            ic.setFixedSize(78, 78)
            ic.setStyleSheet(f"background:{color};color:white;border-radius:20px;font-size:{30 if len(letter) == 1 else 22}px;font-weight:800")
            cv.addWidget(ic, 0, Qt.AlignHCenter)
            cv.addWidget(label(name, "cardTitle", align=Qt.AlignCenter))
            cv.addWidget(label(text, "cardText", wrap=True, align=Qt.AlignCenter))
            cv.addStretch(1)
            b = QPushButton(f"Enregistrer en {name}", objectName="primary")
            b.clicked.connect(lambda _=False, k=key: (choice.update(k=k), d.accept()))
            cv.addWidget(b)
            card.clicked.connect(lambda k=key: (choice.update(k=k), d.accept()))
            card.setMinimumHeight(290)
            row.addWidget(card)
        v.addLayout(row)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(d.reject)
        bl = QHBoxLayout()
        bl.addStretch(1)
        bl.addWidget(cancel)
        v.addLayout(bl)
        if d.exec() and choice.get("k"):
            self.fmt = choice["k"]
            super().save()


def main():
    fa.Window = Window
    fa.main()


if __name__ == "__main__":
    main()
