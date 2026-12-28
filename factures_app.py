"""FormScan — invoices window. 1 choose the layout, 2 add images / PDFs / a folder, 3 choose Excel, Word or PDF,
4 read on the CPU (no Internet), 5 check the yellow values and save.

Layouts: <form dir>/modeles/*/model.json (+ exemple.png). Form dir = SCAN_FORM_DIR, else ./form next to this file.
"""
import logging
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QImageReader, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QDialog, QRadioButton, QSpinBox, QFileDialog, QFrame, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget,
)

import export
import invoice
import license as licensing
import page_order

HERE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent  # packaged: next to the exe
RES = Path(getattr(sys, "_MEIPASS", HERE))  # bundled files (logo) inside the program
VERSION = "1.00"
SUPPORT_PHONE = "+216 24 652 131"  # owner 2026-11-19: on the "Contactez-nous" button and every licence message
SUPPORT_WA = "21624652131"  # the same number for https://wa.me/
DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FormScan"
EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".pdf"}
TMP = Path(tempfile.mkdtemp(prefix="formscan_"))
WINDOW_FILE = DATA / "fenetre.json"  # the window size / full screen the user left (owner 2026-11-21)
log = logging.getLogger("formscan")

QSS = """
* { font-family: 'Segoe UI'; font-size: 17px; color: #10243a; }
QMainWindow, #root, QDialog, QMessageBox { background: #f3f7fc; }
QMessageBox QLabel { font-size: 16px; }
QLineEdit, QPlainTextEdit { color: #10243a; selection-background-color: #1b5fd1; }
#topbar { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #13b3a6, stop:1 #1b5fd1); }
#topbar QLabel { color: white; }
#brand { font-size: 28px; font-weight: 800; }
#client { font-size: 16px; color: #e3f6ff; }
#pill { background: rgba(255,255,255,.18); border: 1px solid rgba(255,255,255,.35); border-radius: 17px;
        padding: 6px 16px; color: white; font-size: 15px; }
#pill:hover { background: rgba(255,255,255,.28); }
#steps QLabel { font-size: 15px; color: #8aa0b8; padding: 6px 4px; }
#steps QLabel[on="true"] { color: #1b5fd1; font-weight: 700; }
#h1 { font-size: 34px; font-weight: 800; color: #0b3d5c; }
#h2 { font-size: 19px; color: #5b6f86; }
#card { background: white; border: 2px solid #dbe5f0; border-radius: 22px; }
#card:hover { border-color: #4f9bff; background: #fbfdff; }
#card[sel="true"] { border: 3px solid #1b5fd1; background: #f2f7ff; }
#cardTitle { font-size: 23px; font-weight: 800; color: #0b3d5c; }
#cardText { font-size: 16px; color: #5b6f86; }
QPushButton { background: white; border: 2px solid #c9d7e6; border-radius: 14px; padding: 12px 24px; font-weight: 600; }
QPushButton:hover { border-color: #1b5fd1; color: #1b5fd1; }
QPushButton:disabled { color: #a8b6c5; border-color: #e1e8f0; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #17b8a8, stop:1 #1b5fd1); color: white;
                      border: none; font-size: 20px; font-weight: 700; padding: 15px 34px; }
QPushButton#primary:hover { background: #1b5fd1; }
QPushButton#primary:disabled { background: #b9c7d6; color: #eef3f8; }
QPushButton#big { font-size: 20px; padding: 22px 30px; border-radius: 18px; }
#drop { border: 3px dashed #9fbbe0; border-radius: 22px; background: #f8fbff; color: #5b6f86; font-size: 19px; }
#drop[hot="true"] { border-color: #1b5fd1; background: #eaf2ff; }
QListWidget { background: white; border: 2px solid #dbe5f0; border-radius: 16px; padding: 8px; }
QListWidget::item { border-radius: 10px; padding: 6px; }
QListWidget::item:selected { background: #e5efff; color: #0b3d5c; }
QProgressBar { border: none; background: #dde7f2; border-radius: 14px; height: 28px; text-align: center;
               font-weight: 700; color: #0b3d5c; }
QProgressBar::chunk { border-radius: 14px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #17b8a8, stop:1 #1b5fd1); }
QTableWidget { background: white; border: 2px solid #dbe5f0; border-radius: 12px; gridline-color: #e3e9f0; font-size: 17px; }
QHeaderView::section { background: #eaf1fb; color: #2c4a6b; font-weight: 700; padding: 8px; border: none;
                       border-right: 1px solid #d9e3ef; font-size: 15px; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e6edf6; padding: 10px 22px; border-radius: 12px; margin-right: 6px; font-weight: 600; }
QTabBar::tab:selected { background: #1b5fd1; color: white; }
#summary { font-size: 20px; font-weight: 700; color: #0b3d5c; }
#note { color: #5b6f86; font-size: 15px; }
#warn { background: #fff4d6; border: 1px solid #f5c95b; border-radius: 12px; padding: 10px 14px; color: #6b4a00; }
QToolTip { background: #ffffff; color: #10243a; border: 1px solid #c9d7e6; border-radius: 6px; padding: 6px 10px; font-size: 15px; }
QGraphicsView { background: #dfe7f1; border: none; border-radius: 12px; }
"""
YELLOW = QColor("#fff2b3")


def label(text, name=None, wrap=False, align=None):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    if align is not None:
        w.setAlignment(align)
    return w


def pil_to_pixmap(img, max_side=None):
    img = img.convert("RGB")
    if max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side))
    q = QImage(img.tobytes(), img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(q.copy())


_PDF_OPEN = {}  # path -> (file time, QPdfDocument): a PDF of 1000 pages is opened once for its 1000 thumbnails


def open_pdf(path):
    """The PDF document, kept open (window thread only; at most 4 files)."""
    from PySide6.QtPdf import QPdfDocument

    key = str(path)
    try:
        stamp = os.path.getmtime(key)
    except OSError:
        stamp = 0
    hit = _PDF_OPEN.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    if len(_PDF_OPEN) >= 4:
        _, old = _PDF_OPEN.pop(next(iter(_PDF_OPEN)))
        old.close()
    d = QPdfDocument()
    d.load(key)
    _PDF_OPEN[key] = (stamp, d)
    return d


def documents_dir() -> Path:
    """The user's real Documents folder, also when the company moved it to OneDrive or a server."""
    try:
        from PySide6.QtCore import QStandardPaths

        d = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        if d and Path(d).is_dir():
            return Path(d)
    except Exception:
        pass
    d = Path.home() / "Documents"
    return d if d.is_dir() else Path.home()


CANNOT_WRITE = ("FormScan ne peut pas écrire ici. Deux raisons possibles :\n\n"
                "•  le fichier est ouvert dans Excel, Word ou un lecteur PDF : fermez-le, puis réessayez ;\n"
                "•  Windows ou votre entreprise protège ce dossier (protection contre les rançongiciels, dossier réseau "
                "en lecture seule) : choisissez un autre dossier, par exemple le Bureau ou une clé USB.")


def engine_error(e) -> str:
    """The AI engine did not start: in words a user (or his IT person) understands."""
    code = getattr(e, "winerror", None)
    if code in (1260, 4551, 5) or "1260" in str(e) or "4551" in str(e):
        return ("Le moteur IA de FormScan est bloqué par une règle de sécurité de votre entreprise (ou par l'antivirus). "
                "Demandez à l'informaticien d'autoriser le dossier de FormScan (ou de lancer une fois, en administrateur, "
                "depuis C:\\Program Files\\FormScan : FormScan_F.exe --unpack-here).")
    if code == 225 or "virus" in str(e).lower():
        return ("L'antivirus a bloqué le moteur IA de FormScan (fausse alerte). Ajoutez le dossier de FormScan aux "
                "exceptions de l'antivirus, ou demandez à l'informaticien.")
    return f"Le modèle IA n'a pas démarré : {e}"


def thumb(path, page=0, side=160) -> QPixmap:
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        d = open_pdf(p)
        s = d.pagePointSize(page)
        k = side / max(s.width(), s.height(), 1)
        img = d.render(page, QSize(max(1, int(s.width() * k)), max(1, int(s.height() * k))))
        return QPixmap.fromImage(img)
    r = QImageReader(str(p))
    r.setAutoTransform(True)
    size = r.size()
    if size.isValid():
        k = side / max(size.width(), size.height())
        r.setScaledSize(QSize(max(1, int(size.width() * k)), max(1, int(size.height() * k))))
    return QPixmap.fromImage(r.read())


def pdf_count(path) -> int:
    from PySide6.QtPdf import QPdfDocument

    d = QPdfDocument()
    d.load(str(path))
    n = d.pageCount()
    d.close()
    return max(0, n)


def natural_key(p):
    """facture2 before facture10 (Windows order), so the pages of an invoice stay together."""
    import re

    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(p))]


def pages_of(job) -> list:
    """A job is (path, page) for a one-page document, or (path, page, ((path, page), ...)) for more pages."""
    return [(job[0], job[1])] + [tuple(x) for x in job[2]] if len(job) > 2 else [(job[0], job[1])]


def job_of(pages) -> tuple:
    pages = [tuple(x) for x in pages]
    return pages[0] if len(pages) == 1 else (pages[0][0], pages[0][1], tuple(pages[1:]))


def group_pages(pages, n, count) -> list:
    """Cut the list of pages (path, page index) into invoices of n pages.
    - a PDF of n pages or more holds its own invoices: pages 1..n = one invoice, n+1..2n the next one...
    - images (and PDFs of fewer than n pages) follow each other in the list order: n of them = one invoice.
    count(path) = number of pages of the file. An invoice with fewer than n pages is kept (the user is asked)."""
    if n <= 1:
        return [[x] for x in pages]
    runs = []
    for x in pages:
        if runs and runs[-1][0] == x[0]:
            runs[-1][1].append(x)
        else:
            runs.append((x[0], [x]))
    docs, stream = [], []
    for path, xs in runs:
        if str(path).lower().endswith(".pdf") and count(path) >= n:
            if stream:  # images before this PDF that did not make a whole invoice
                docs.append(stream)
                stream = []
            docs += [xs[i:i + n] for i in range(0, len(xs), n)]
        else:
            for x in xs:
                stream.append(x)
                if len(stream) == n:
                    docs.append(stream)
                    stream = []
    if stream:
        docs.append(stream)
    return docs


def page_label(pages):
    """'1' / '4-6' (pages of one PDF) / '3 fichiers' for the result files."""
    if len(pages) == 1:
        return pages[0][1] + 1
    if len({x[0] for x in pages}) == 1:
        ks = [x[1] + 1 for x in pages]
        return f"{ks[0]}-{ks[-1]}" if ks == list(range(ks[0], ks[-1] + 1)) else ", ".join(map(str, ks))
    return f"{len(pages)} fichiers"


def short_pages(pages, most=4):
    """'a.pdf p.1-3' or 'scan1.jpg, scan2.jpg, scan3.jpg'."""
    if len({x[0] for x in pages}) == 1 and str(pages[0][0]).lower().endswith(".pdf"):
        return f"{Path(pages[0][0]).name} p.{page_label(pages)}"
    names = [Path(x[0]).name + (f" p.{x[1] + 1}" if str(x[0]).lower().endswith(".pdf") else "") for x in pages]
    return ", ".join(names[:most]) + ("…" if len(names) > most else "")


class Words:
    """What the app calls what it reads: "facture" (invoice model) or "formulaire" (form model), with the right
    French agreement. kind None (not chosen yet): "facture ou formulaire"."""
    ALL = {
        "invoice": dict(one="facture", many="factures", fem=True, un="une facture", le="la facture", ce="cette facture",
                        premier="la première facture", de_premier="de la première facture", du="de la facture",
                        a_le="à la facture", toutes="toutes les factures"),
        "form": dict(one="formulaire", many="formulaires", fem=False, un="un formulaire", le="le formulaire",
                     ce="ce formulaire", premier="le premier formulaire", de_premier="du premier formulaire",
                     du="du formulaire", a_le="au formulaire", toutes="tous les formulaires"),
        None: dict(one="facture ou formulaire", many="factures ou formulaires", fem=False,
                   un="une facture ou un formulaire", le="la facture ou le formulaire", ce="cette facture ou ce formulaire",
                   premier="la première facture ou le premier formulaire",
                   de_premier="de la première facture ou du premier formulaire", du="de la facture ou du formulaire",
                   a_le="à la facture ou au formulaire", toutes="toutes les factures ou tous les formulaires"),
    }

    def __init__(self, kind):
        self.kind = kind if kind in ("invoice", "form") else None
        self.__dict__.update(self.ALL[self.kind])
        self.cap = self.one[:1].upper() + self.one[1:]
        self.caps = self.many[:1].upper() + self.many[1:]
        self.e = "e" if self.fem else ""

    @staticmethod
    def up(t):
        return t[:1].upper() + t[1:]

    def n(self, k):
        """'1 facture' / '3 formulaires'."""
        return f"{k} {self.one if k <= 1 else self.many}"

    def adj(self, masc, fem=None, k=1):
        """An adjective that agrees: adj('prêt', k=3) -> 'prêtes' (factures) / 'prêts' (formulaires)."""
        return ((fem or masc + "e") if self.fem else masc) + ("s" if k > 1 else "")

    def first(self, k):
        """'la première' / 'le premier' / 'les 8 premières' / 'les 8 premiers'."""
        if k == 1:
            return "la première" if self.fem else "le premier"
        return f"les {k} premi{'ères' if self.fem else 'ers'}"

    def say(self, text):
        """The licence messages count "factures": the same words for forms."""
        if self.kind == "invoice" or not text:
            return text
        import re

        form = self.kind == "form"
        table = {"Toutes les factures de la licence sont utilisées": ("Tous les formulaires de la licence sont utilisés" if form else
                                                                       "Toutes les factures et tous les formulaires de la licence sont utilisés"),
                 "factures restantes": f"{self.many} restants", "facture restante": f"{self.one} restant",
                 "factures gratuites": f"{self.many} gratuits", "facture gratuite": f"{self.one} gratuit",
                 "factures": self.many, "facture": self.one}
        pat = "|".join(re.escape(k) if " " in k else rf"\b{k}\b" for k in table)
        return re.sub(pat, lambda m: table[m.group(0)], text)


def pages_rules(n, w=None) -> str:
    """How the files must be organised for documents of n pages (shown before the user picks the files)."""
    w = w or Words("invoice")
    stem = "formulaire" if w.kind == "form" else "facture"
    return (f"<b>{w.up(w.un)} = {n} pages.</b> Avant de choisir les fichiers :<br>"
            f"• <b>Photos ou scans (images)</b> : FormScan les prend dans l'ordre des noms, {n} par {n}. Les pages de "
            f"chaque {w.one} doivent se suivre, dans le bon ordre (page 1, page 2…), puis {w.le} suivant{w.e}. "
            f"Exemple : {stem}01_p1.jpg, {stem}01_p2.jpg… puis {stem}02_p1.jpg…<br>"
            f"• <b>Un PDF avec {w.toutes}</b> : les pages 1 à {n} = {w.one} 1, les {n} suivantes = {w.one} 2, "
            f"et ainsi de suite.<br>"
            f"• <b>Un PDF par {w.one}</b> : les {n} pages de chaque PDF = {w.un}.<br>"
            f"FormScan vérifie l'ordre des pages avant de lire : une page qui manque ou une image mal placée vous est "
            f"signalée, et la lecture des autres {w.many} continue pendant ce temps.")


class PageCountDialog(QDialog):
    """New model: one page, or how many pages per invoice. Explains how to organise the files before OK."""

    def __init__(self, parent=None, n=1, kind="invoice", ask_kind=False, rapid=False):
        super().__init__(parent)
        self.rapid = rapid  # quick reading: ONE document, whatever its length -> no page question (owner 2026-11-21)
        self.setWindowTitle("Lecture rapide" if rapid else "Nouveau modèle" if ask_kind else "Pages")
        self.setMinimumWidth(980 if ask_kind else 760)
        # owner 2026-11-22: switching the type left ghost buttons at the bottom, and « Plusieurs pages » made the window
        # taller than the screen (OK under the taskbar). Now the questions scroll if needed, the buttons stay at the
        # bottom, and the window is never shrunk while open (a shrink is what left the old pixels).
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.body = QWidget(objectName="pcBody")
        self.body.setStyleSheet("#pcBody{background:transparent}")
        v = QVBoxLayout(self.body)
        v.setContentsMargins(30, 26, 30, 8)
        v.setSpacing(12)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.body)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        self.scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(self.scroll, 1)
        self.inv = QRadioButton("Des factures (avec un tableau d'articles)")
        self.frm = QRadioButton("Des formulaires ou des fiches (sans tableau)")
        kg = QButtonGroup(self)
        kg.addButton(self.inv)
        kg.addButton(self.frm)
        (self.frm if kind == "form" else self.inv).setChecked(True)
        self.cards = {}
        if ask_kind:
            v.addWidget(label("Que voulez-vous lire ?", "h1"))
            v.addWidget(label("Regardez la page : y a-t-il un <b>tableau de lignes</b> (articles, quantités, prix) "
                              "ou seulement des <b>cases à remplir</b> ?", "h2", wrap=True))
            row = QHBoxLayout()
            row.setSpacing(18)
            for key, radio, img, text in (
                    ("invoice", self.inv, "exemple_facture.png",
                     "La page a un <b>tableau</b> : une ligne par article, avec quantité, prix et montant, "
                     "puis les totaux.<br><i>Exemples : factures, bons de livraison, devis.</i>"),
                    ("form", self.frm, "exemple_formulaire.png",
                     "La page a des <b>cases ou des lignes à remplir</b> : Nom, Date, Adresse… une valeur par case, "
                     "tapée ou écrite à la main.<br><i>Exemples : fiches, demandes, attestations, bons de sortie.</i>")):
                card = Card()
                cv = QVBoxLayout(card)
                cv.setContentsMargins(16, 14, 16, 16)
                cv.setSpacing(8)
                radio.setStyleSheet("font-size:19px;font-weight:700;color:#0b3d5c")
                cv.addWidget(radio)
                pic = QLabel()
                pm = QPixmap(str(RES / "assets" / img))
                if not pm.isNull():
                    scr = QApplication.primaryScreen()
                    small = scr is not None and scr.availableGeometry().height() < 950  # 1366x768 laptops
                    pic.setPixmap(pm.scaledToWidth(270 if small else 420, Qt.SmoothTransformation))
                pic.setStyleSheet("border:1px solid #dbe5f0;border-radius:6px;background:white")
                cv.addWidget(pic, 0, Qt.AlignHCenter)
                cv.addWidget(label(text, "cardText", wrap=True))
                card.clicked.connect(lambda r=radio: r.setChecked(True))
                card.setCursor(Qt.PointingHandCursor)
                self.cards[key] = card
                row.addWidget(card)
            v.addLayout(row)
            v.addWidget(label("Une fiche avec des <b>lignes pour écrire</b> n'est pas un tableau : choisissez "
                              "« Formulaire ». Pas sûr ? Prenez le plus proche : le type se change aussi à l'écran "
                              "de vérification.", "note", wrap=True))
            v.addSpacing(6)
        kg.buttonToggled.connect(lambda *_: self.refresh())
        self.question = label("", "h1", wrap=True)
        v.addWidget(self.question)
        self.one = QRadioButton("Une seule page")
        self.many = QRadioButton("Plusieurs pages :")
        grp = QButtonGroup(self)
        grp.addButton(self.one)
        grp.addButton(self.many)
        v.addWidget(self.one)
        row = QHBoxLayout()
        row.addWidget(self.many)
        self.count = QSpinBox()
        self.count.setRange(2, 30)
        self.count.setValue(max(2, n))
        self.count.setSuffix(" pages")
        self.count.setMinimumWidth(130)
        row.addWidget(self.count)
        row.addStretch(1)
        v.addLayout(row)
        self.rules = label("", "warn", wrap=True)
        self.rules.setTextFormat(Qt.RichText)
        v.addWidget(self.rules)
        self.rapid_note = label("", "note", wrap=True)
        v.addWidget(self.rapid_note)
        if rapid:
            for x in (self.question, self.one, self.many, self.count, self.rules):
                x.hide()
        else:
            self.rapid_note.hide()
        v.addStretch(1)
        self.btn_row = QWidget()
        b = QHBoxLayout(self.btn_row)
        b.setContentsMargins(30, 10, 30, 22)
        b.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("OK", objectName="primary")
        ok.clicked.connect(self.accept)
        b.addWidget(cancel)
        b.addWidget(ok)
        outer.addWidget(self.btn_row)
        (self.many if n > 1 else self.one).setChecked(True)
        grp.buttonToggled.connect(lambda *_: self.refresh())
        self.count.valueChanged.connect(lambda *_: self.refresh())
        self.refresh()

    def kind_value(self):
        return "form" if self.frm.isChecked() else "invoice"

    def refresh(self):
        for k, c in self.cards.items():
            c.select(k == self.kind_value())
        w = Words(self.kind_value())
        self.question.setText(f"Combien de pages a chaque {w.one} ?")
        self.rapid_note.setText(f"⚡ <b>Lecture rapide : {w.un} seul{w.e}</b>, quelle que soit sa longueur. "
                                "Ajoutez toutes ses pages (images ou PDF) : elles sont lues ensemble, dans l'ordre des noms. "
                                "Rien n'est gardé comme modèle.")
        self.count.setEnabled(self.many.isChecked())
        self.rules.setVisible(self.many.isChecked() and not self.rapid)
        self.rules.setText(pages_rules(self.count.value(), w))
        self.fit_screen()

    def fit_screen(self):
        """As tall as the questions need, never taller than the screen (they scroll then), never shrunk while open."""
        self.body.adjustSize()
        scr = (self.screen() if self.isVisible() else None) or QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else None
        need = self.body.sizeHint().height() + self.btn_row.sizeHint().height() + 2
        cap = (avail.height() - 50) if avail is not None else need  # 50: the title bar of the window
        h = min(need, cap)
        w = max(self.minimumWidth(), self.body.sizeHint().width() + 24)
        if not self.isVisible():
            self.resize(w, h)
            return
        if h > self.height():  # more to show (the page rules): grow, and stay inside the screen
            self.resize(self.width(), h)
            if avail is not None and self.frameGeometry().bottom() > avail.bottom():
                self.move(self.x(), max(avail.top(), avail.bottom() - self.frameGeometry().height()))

    def value(self):
        return 1 if self.rapid else self.count.value() if self.many.isChecked() else 1

    def ask(self):
        return self.value() if self.exec() else None


class PagesDialog(QDialog):
    """The pages FormScan takes for the first invoice: the user checks them, removes, adds or moves a page."""

    def __init__(self, parent, chosen, pool, n, count, w=None):
        super().__init__(parent)
        w = w or (parent.words() if hasattr(parent, "words") else Words("invoice"))
        self.n, self.count = n, count
        self.chosen = [tuple(x) for x in chosen]
        self.pool = [tuple(x) for x in pool]
        self.added = []  # pages of files added from this window
        self.setWindowTitle(f"Les pages {w.de_premier}")
        self.resize(1100, 820)
        v = QVBoxLayout(self)
        v.setContentsMargins(26, 22, 26, 20)
        v.setSpacing(10)
        v.addWidget(label(f"Les pages {w.de_premier}", "h1"))
        v.addWidget(label(f"Vous avez dit : {w.un} = {n} pages. Voici les pages que FormScan va lire pour {w.premier}. "
                          "C'est bien ça ? Retirez une page en trop, ajoutez une page qui manque, ou changez "
                          "l'ordre. Une page retirée ne sera pas lue.", "h2", wrap=True))
        self.top = self.strip()
        v.addWidget(self.top, 1)
        r = QHBoxLayout()
        for text, fn in (("←  Avant", lambda: self.move(-1)), ("Après  →", lambda: self.move(1)),
                         (f"Retirer {w.du}", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r.addWidget(b)
        r.addStretch(1)
        self.state = label("", "summary")
        r.addWidget(self.state)
        v.addLayout(r)
        v.addWidget(label("<b>Les autres pages ajoutées</b> : double-cliquez une page (ou « Ajouter ») pour la mettre dans "
                          f"{w.premier}.", wrap=True))
        self.bottom = self.strip()
        self.bottom.itemDoubleClicked.connect(lambda _: self.add())
        v.addWidget(self.bottom, 1)
        r = QHBoxLayout()
        add = QPushButton(f"↑  Ajouter {w.a_le}")
        add.clicked.connect(self.add)
        more = QPushButton("Ajouter un fichier…")
        more.clicked.connect(self.add_file)
        r.addWidget(add)
        r.addWidget(more)
        r.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("C'est bon", objectName="primary")
        self.ok.clicked.connect(self.accept)
        r.addWidget(cancel)
        r.addWidget(self.ok)
        v.addLayout(r)
        self.fill()

    @staticmethod
    def strip():
        w = QListWidget()
        w.setViewMode(QListWidget.IconMode)
        w.setFlow(QListWidget.LeftToRight)
        w.setWrapping(False)
        w.setIconSize(QSize(150, 200))
        w.setGridSize(QSize(185, 262))
        w.setMovement(QListWidget.Static)
        w.setWordWrap(True)
        w.setMinimumHeight(290)
        return w

    def item(self, x, title):
        it = QListWidgetItem(QIcon(thumb(x[0], x[1], 200)), f"{title}\n{Path(x[0]).name}"
                             + (f" p.{x[1] + 1}" if str(x[0]).lower().endswith(".pdf") else ""))
        it.setToolTip(str(x[0]))
        return it

    def fill(self, sel_top=None):
        self.top.clear()
        for i, x in enumerate(self.chosen):
            self.top.addItem(self.item(x, f"Page {i + 1}"))
        self.bottom.clear()
        self.others = [x for x in self.pool if x not in self.chosen][:80]
        for x in self.others:
            self.bottom.addItem(self.item(x, ""))
        if sel_top is not None and 0 <= sel_top < self.top.count():
            self.top.setCurrentRow(sel_top)
        k = len(self.chosen)
        good = k == self.n
        self.state.setText(f"{k} page{'s' if k > 1 else ''} choisie{'s' if k > 1 else ''}"
                           + ("  ✔" if good else f"  ·  vous avez dit {self.n}"))
        self.state.setStyleSheet("color:#1f7a3e" if good else "color:#b05a00")
        self.ok.setEnabled(k > 0)

    def move(self, d):
        i = self.top.currentRow()
        if 0 <= i < len(self.chosen) and 0 <= i + d < len(self.chosen):
            self.chosen[i], self.chosen[i + d] = self.chosen[i + d], self.chosen[i]
            self.fill(i + d)

    def remove(self):
        i = self.top.currentRow()
        if 0 <= i < len(self.chosen):
            self.chosen.pop(i)
            self.fill(min(i, len(self.chosen) - 1))

    def add(self):
        i = self.bottom.currentRow()
        if 0 <= i < len(self.others):
            self.chosen.append(self.others[i])
            self.fill(len(self.chosen) - 1)

    def add_file(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Ajouter une page", "", "Images et PDF (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.pdf)")
        for f in sorted(fs, key=natural_key):
            for k in range(self.count(f)):
                x = (str(Path(f)), k)
                if x not in self.pool:
                    self.pool.append(x)
                    self.added.append(x)
                if x not in self.chosen:
                    self.chosen.append(x)
        self.fill(len(self.chosen) - 1)


class Card(QFrame):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        self.clicked.emit()

    def select(self, on):
        self.setProperty("sel", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class ImageView(QGraphicsView):
    """Page viewer: fits the width, mouse wheel zooms."""

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem()
        self.scene().addItem(self.item)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)  # click held + move: the page follows the mouse

    def show_image(self, path):
        pm = QPixmap(str(path)) if path else QPixmap()
        self.item.setPixmap(pm)
        self.scene().setSceneRect(self.item.boundingRect())
        self.zoomed = False
        self.fit()

    def fit(self):
        pm = self.item.pixmap()
        if pm.isNull() or self.viewport().width() < 50:
            return
        self.resetTransform()
        k = (self.viewport().width() - 10) / pm.width()
        self.scale(k, k)
        self.centerOn(pm.width() / 2, 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not getattr(self, "zoomed", False):
            self.fit()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.fit)

    def wheelEvent(self, e):
        pm = self.item.pixmap()
        zoom_view(self, 1.15 if e.angleDelta().y() > 0 else 1 / 1.15, pm.width() if not pm.isNull() else 1,
                  e.position().toPoint())


def zoom_view(view, k, page_w, at=None):
    """Zoom a page view by k toward the mouse point `at` (view pixels): the spot of the page under the mouse stays
    under it (owner 2026-11-22: it went to the middle). Done by hand, not with Qt's AnchorUnderMouse, which only works
    while Windows says the mouse is over the window. Between half the whole page and 8 times it."""
    r = view.sceneRect()  # the « whole page » size: the smaller of fit-the-width and fit-the-height
    fit = max(1e-6, min((view.viewport().width() - 10) / max(1, page_w),
                        (view.viewport().height() - 10) / max(1.0, r.height() * page_w / max(1.0, r.width()))))
    cur = view.transform().m11() or 1.0
    new = min(max(cur * k, fit * 0.5), fit * 8)
    if abs(new - cur) < 1e-9:
        return
    view.zoomed = True
    view.setTransformationAnchor(QGraphicsView.NoAnchor)
    spot = view.mapToScene(at) if at is not None else None
    view.scale(new / cur, new / cur)
    if spot is not None:  # bring that spot of the page back under the mouse
        d = view.mapFromScene(spot) - at
        view.horizontalScrollBar().setValue(view.horizontalScrollBar().value() + d.x())
        view.verticalScrollBar().setValue(view.verticalScrollBar().value() + d.y())


# ------------------------------------------------------------------ background work
BLANK_INK = 0.5     # % of the page covered by ink: under it, an empty page (white, or scanned empty: grey, dust)
FOREIGN_SIM = 0.25  # layout likeness with the model's example: under it, another document (measured 2026-11-19:
#                     the same supplier >= 0.57 even photos and scans, another company 0.01, an empty page 0)
SKIP_WHY = {"vide": "page vide", "autre": "ne ressemble pas au modèle (un autre document ?)"}


def page_ink(img) -> float:
    """How much of the page is written on, in % (borders and dust left out)."""
    import cv2
    import numpy as np

    g = img.convert("L")
    g.thumbnail((520, 520))
    g = np.asarray(g)
    h, w = g.shape
    g = np.ascontiguousarray(g[int(h * .05):int(h * .95), int(w * .05):int(w * .95)])
    g = cv2.medianBlur(g, 3)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 21, 25)
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    return float(bw.mean() / 255 * 100)


def model_sig(model):
    """The layout of the model's example page (None: no example, then only empty pages are put aside)."""
    try:
        from PIL import Image

        return page_order.signature(Image.open(Path(model["_dir"]) / model["example"]))
    except Exception:
        return None


def screen_page(img, ref) -> str:
    """'' = a page to read; 'vide' = empty; 'autre' = not this model (another company, another document)."""
    if page_ink(img) < BLANK_INK:
        return "vide"
    if ref is not None and page_order.sim(page_order.signature(img), ref) < FOREIGN_SIM:
        return "autre"
    return ""


def turned_right(img, ref):
    """A page put in the scanner the wrong way (turned 90°, 180°, 270°) that matches the model once turned back:
    that turned page, else None."""
    if ref is None:
        return None
    try:  # a sheet put crooked (owner 2026-11-21: up to 30° right or left): first made level
        import auto_layout
        img = auto_layout.deskew(img)
        if page_order.sim(page_order.signature(img), ref) >= FOREIGN_SIM:
            return img
    except Exception:  # noqa: BLE001
        pass
    best, best_sim = None, FOREIGN_SIM
    for angle in (90, 270, 180):
        t = img.rotate(angle, expand=True)
        s = page_order.sim(page_order.signature(t), ref)
        if s > best_sim + 0.01:  # the first best one (90° / 270° before 180°)
            best, best_sim = t, s
    return best


class Worker(QObject):
    loaded = Signal(float)
    failed = Signal(str)
    unloaded = Signal()
    progress = Signal(int, dict)       # index, invoice
    page_started = Signal(int)
    finished = Signal(str)             # "", "stopped", "license"
    waiting = Signal()                 # the next documents wait for the user's answer about their pages

    def __init__(self, lic):
        super().__init__()
        self.reader = None
        self.plan = None               # which model, on the graphics card or the processor (hardware.choose)
        self.lic = lic
        self.stop = False
        self.held = set()              # documents with a page problem: read only once the user answered
        self.force = False             # "Lire quand même": read the pages put aside, no page check
        self.gate = threading.Event()
        self.gate.set()

    def wait_answer(self, job):
        """A document whose pages are not in order: wait for the user's answer (fix / stop). Every other document
        was put before it in the list, so nothing else is waiting."""
        if job in self.held and not self.gate.is_set():
            self.waiting.emit()
            while not self.gate.wait(0.5):
                if self.stop:
                    return

    def load(self, plan=None):
        try:
            import hardware

            # the PC decides: a good graphics card -> the model runs on it (about 10 times faster), else the
            # processor (80 % of its threads); a small PC -> the light model. A graphics card that fails -> processor.
            self.plan = plan or hardware.choose()  # the window checked the free memory and may hand a lighter plan
            log.info("moteur : %s (%s)", self.plan["label"], self.plan["why"])
            self.reader, self.plan = hardware.start_reader(self.plan, log=log.warning)
            self.loaded.emit(self.reader.load_seconds)
        except Exception as e:
            self.failed.emit(engine_error(e))

    def unload(self):
        """Idle: stop the engine and give its memory back to the PC (it starts again for the next reading)."""
        r, self.reader = self.reader, None
        if r:
            try:
                r.close()
                r.proc.wait(10)
            except Exception:
                pass
        self.unloaded.emit()

    def run(self, jobs: list, model: dict):
        self.stop = False
        force, self.force = self.force, False
        lb = getattr(self, "located_boxes", None)  # the places found on the 1st page after the user confirmed
        if lb and not model.get("boxes") and lb[0] == model.get("_page_path"):
            model["boxes"] = lb[1]
        ref = None if force else model_sig(model)
        for i, job in enumerate(jobs):
            pages = pages_of(job)
            path, page = pages[0]
            self.wait_answer(job)
            if self.stop:
                self.finished.emit("stopped")
                return
            if not self.lic.status()["can_read"]:
                self.finished.emit("license")
                return
            t = time.perf_counter()
            imgs = None
            if len(pages) == 1 and not force:  # an empty page or another document: not read, not counted, reported
                try:
                    imgs = [invoice.open_page(path, page)]
                    why = screen_page(imgs[0], ref)
                    if why == "autre":  # turned the wrong way in the scanner: read it turned back
                        t2 = turned_right(imgs[0], ref)
                        if t2 is not None:
                            imgs, why = [t2], ""
                except Exception as e:
                    log.warning("page check: %s", e)
                    why = ""
                if why:
                    log.info("page mise de côté : %s p.%s (%s)", Path(path).name, page + 1, why)
                    self.progress.emit(i, {"skipped": why, "_job": job, "header": {}, "lines": [], "totals": {},
                                           "flags": {}, "view": "", "seconds": time.perf_counter() - t,
                                           "file": str(path), "page": page_label(pages)})
                    continue
            self.page_started.emit(i)
            try:
                imgs = imgs or [invoice.open_page(pp, kk) for pp, kk in pages]
                inv = invoice.read_document(self.reader, imgs, model)  # one invoice, whatever its number of pages
                pimg = inv.pop("page_image")
                out = TMP / f"page_{i:04d}.jpg"
                pimg.save(out, quality=88)
                inv["view"] = str(out)
                self.lic.consume(len(imgs))  # the trial counts PAGES (owner 2026-11-22); a paid licence: unlimited
            except Exception as e:  # one bad file must not stop the batch
                inv = {"header": {}, "lines": [], "totals": {}, "flags": {"header.numero": f"Lecture impossible : {e}"},
                       "view": "", "seconds": time.perf_counter() - t, "error": str(e)}
            inv.update(file=str(path), page=page_label(pages))
            if len(pages) > 1:
                inv.update(n_pages=len(pages), files=[str(x[0]) for x in pages])
            self.progress.emit(i, inv)
        self.finished.emit("")



WA_GREEN = "#25D366"


def whatsapp_pixmap(size=28) -> QPixmap:
    """A round green WhatsApp-style badge with a white phone (drawn: no image file, no Internet)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QBrush, QPainterPath, QPen

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor(WA_GREEN)))
    p.drawEllipse(QRectF(size * 0.04, size * 0.02, size * 0.92, size * 0.92))
    tail = QPainterPath()  # the speech-bubble tail, bottom left
    tail.moveTo(size * 0.10, size * 0.98)
    tail.lineTo(size * 0.20, size * 0.66)
    tail.lineTo(size * 0.40, size * 0.84)
    p.drawPath(tail)
    p.setPen(QPen(QColor("white"), max(1.5, size * 0.07)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(size * 0.17, size * 0.15, size * 0.66, size * 0.66))
    f = QFont("Segoe MDL2 Assets")
    f.setPixelSize(int(size * 0.40))
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(QRectF(0, -size * 0.04, size, size), Qt.AlignCenter, "")  # the phone glyph of Windows 10/11
    p.end()
    return pm


def open_whatsapp(device=""):
    """WhatsApp (app or web) on our number, with the message ready: the PC code is in it."""
    from urllib.parse import quote

    text = "Bonjour, je souhaite une licence FormScan." + (f" Code de mon PC : {device}" if device else "")
    QDesktopServices.openUrl(QUrl(f"https://wa.me/{SUPPORT_WA}?text={quote(text)}"))


def wa_button(text, device="") -> QPushButton:
    b = QPushButton(f"  {text}")
    b.setIcon(QIcon(whatsapp_pixmap(30)))
    b.setIconSize(QSize(30, 30))
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(f"QPushButton{{background:{WA_GREEN};color:white;font-weight:700;border:none;border-radius:12px;"
                    "padding:10px 18px}} QPushButton:hover{background:#1ebe5b}")
    b.clicked.connect(lambda: open_whatsapp(device))
    return b


def contact_box(device="", title="Besoin d'un code ou d'aide ? Contactez-nous") -> QFrame:
    """Our phone number (copy) and the WhatsApp button: in the licence window, the lock window, Contactez-nous."""
    box = QFrame()
    box.setStyleSheet("QFrame{background:#eafaf0;border:1px solid #9fe0b6;border-radius:14px} QLabel{background:transparent;border:none}")
    v = QVBoxLayout(box)
    v.setContentsMargins(18, 14, 18, 14)
    v.setSpacing(8)
    v.addWidget(label(f"<b>{title}</b>", wrap=True))
    row = QHBoxLayout()
    ic = QLabel()
    ic.setPixmap(whatsapp_pixmap(40))
    row.addWidget(ic)
    num = label(SUPPORT_PHONE)
    num.setStyleSheet("font-size:26px;font-weight:800;color:#0b3d5c;letter-spacing:1px")
    num.setTextInteractionFlags(Qt.TextSelectableByMouse)
    row.addWidget(num)
    copy = QPushButton("Copier le numéro")
    copy.setStyleSheet("padding:6px 12px")
    copy.clicked.connect(lambda: (QApplication.clipboard().setText(SUPPORT_PHONE), copy.setText("Copié ✔")))
    row.addWidget(copy)
    row.addStretch(1)
    row.addWidget(wa_button("Écrire sur WhatsApp", device))
    v.addLayout(row)
    v.addWidget(label("Par appel ou sur WhatsApp. Envoyez-nous le code de votre PC : nous vous répondons avec votre code "
                      "de licence.", "note", wrap=True))
    return box


class ContactDialog(QDialog):
    """The « Contactez-nous » button of the top bar: our number, copy, WhatsApp."""

    def __init__(self, parent, device=""):
        super().__init__(parent)
        self.setWindowTitle("Contactez-nous")
        self.setMinimumWidth(720)
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 22)
        v.setSpacing(14)
        v.addWidget(label("Contactez-nous", "h1"))
        v.addWidget(label("Une question, une licence à acheter ou à renouveler, un document mal lu ? "
                          "Appelez-nous ou écrivez-nous sur WhatsApp.", "h2", wrap=True))
        v.addWidget(contact_box(device, "Notre numéro (appel et WhatsApp)"))  # the PC code line removed (owner 2026-11-19)
        b = QHBoxLayout()
        b.addWidget(label(f"FormScan {VERSION}", "note"))
        b.addStretch(1)
        close = QPushButton("Fermer")
        close.clicked.connect(self.reject)
        b.addWidget(close)
        v.addLayout(b)


class LicenseDialog(QDialog):
    """Licence window: state, the PC code to send, the key to paste, our number.
    locked=True: the licence or the trial is over: FormScan cannot be used until a key is pasted (Quitter closes it)."""

    def __init__(self, lic, parent=None, locked=False):
        super().__init__(parent)
        self.lic = lic
        self.locked = locked
        self.setWindowTitle("FormScan — accès bloqué" if locked else "Licence FormScan")
        self.setMinimumWidth(760 if locked else 700)
        s = lic.status()
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 24)
        v.setSpacing(12)
        self.w = parent.words() if hasattr(parent, "words") else Words("invoice")
        if locked:
            why = (f"Votre licence a pris fin le {s['expires']:%d/%m/%Y}" if s.get("reason") == "expired" and s.get("expires")
                   else "L'essai gratuit est terminé" if s.get("reason") == "trial_over"
                   else "L'horloge du PC a été reculée : corrigez la date" if s.get("reason") == "clock"
                   else "Votre licence est terminée (la date du PC a été changée)" if s.get("reason") == "days"
                   else "Votre licence ne permet plus de lire")
            head = QFrame()
            head.setStyleSheet("QFrame{background:#fdecec;border:2px solid #f2a7a7;border-radius:16px} QLabel{background:transparent;border:none}")
            hv = QVBoxLayout(head)
            hv.setContentsMargins(20, 16, 20, 16)
            t = label(f"🔒  {why}", wrap=True)
            t.setStyleSheet("font-size:24px;font-weight:800;color:#a3171f")
            hv.addWidget(t)
            hv.addWidget(label("Vous ne pouvez plus utiliser FormScan pour le moment. Pour continuer, entrez un code de "
                               f"licence. Pour l'obtenir, envoyez-nous le code de ce PC au <b>{SUPPORT_PHONE}</b> "
                               "(WhatsApp ou appel).", wrap=True))
            v.addWidget(head)
        else:
            v.addWidget(label("Licence", "h1"))
            st = label(self.w.say(s["message"]), None if s["can_read"] else "warn", wrap=True)
            if s["can_read"]:
                st.setStyleSheet("background:#e3f6e8;border:1px solid #8fd3a5;border-radius:12px;padding:10px 14px;color:#1f5f33")
            v.addWidget(st)
        v.addSpacing(6)
        v.addWidget(label("<b>1.</b>  Envoyez-nous le code de ce PC :", wrap=True))
        row = QHBoxLayout()
        code = QLineEdit(s["device"])
        code.setReadOnly(True)
        code.setStyleSheet("font:bold 22px Consolas;padding:8px;border:2px solid #c9d7e6;border-radius:10px;background:white")
        copy = QPushButton("Copier")
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(s["device"]), copy.setText("Copié ✔")))
        row.addWidget(code, 1)
        row.addWidget(copy)
        v.addLayout(row)
        v.addWidget(contact_box(s["device"], "Envoyez-le par WhatsApp ou appelez-nous"))
        v.addWidget(label("<b>2.</b>  Collez ici le code de licence reçu :", wrap=True))
        self.key = QPlainTextEdit()
        self.key.setFixedHeight(96)
        self.key.setStyleSheet("font:15px Consolas;border:2px solid #c9d7e6;border-radius:10px;background:white;padding:6px")
        v.addWidget(self.key)
        self.result = label("", wrap=True)
        v.addWidget(self.result)
        b = QHBoxLayout()
        b.addWidget(label(f"FormScan {VERSION}", "note"))
        b.addStretch(1)
        close = QPushButton("Quitter FormScan" if locked else "Fermer")
        close.clicked.connect(self.reject)
        ok = QPushButton("Activer", objectName="primary")
        ok.clicked.connect(self.activate)
        b.addWidget(close)
        b.addWidget(ok)
        v.addLayout(b)

    def activate(self):
        good, msg = self.lic.activate(self.key.toPlainText().strip())
        self.result.setText(("✔  " if good else "⚠  ") + self.w.say(msg))
        self.result.setStyleSheet("color:#1f7a3e;font-weight:700" if good else "color:#b00020;font-weight:700")
        if good:
            QTimer.singleShot(900, self.accept)


class MemoryDialog(QDialog):
    """Not enough free memory for the engine: which open programs to close, then Réessayer / lighter model / anyway."""

    def __init__(self, parent, plan, need, free, programs, light):
        super().__init__(parent)
        self.setWindowTitle("Mémoire insuffisante")
        self.setMinimumWidth(720)
        self.choice = "cancel"
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 22)
        v.setSpacing(12)
        v.addWidget(label("Libérez de la mémoire pour lire", "h1", wrap=True))
        v.addWidget(label(f"Le moteur de lecture a besoin d'environ <b>{need:.1f} Go</b> de mémoire libre. "
                          f"Il y a <b>{free:.1f} Go</b> libres en ce moment.", "h2", wrap=True))
        if programs:
            v.addWidget(label("Fermez les programmes dont vous n'avez pas besoin (enregistrez votre travail avant), "
                              "puis cliquez <b>Réessayer</b> :", wrap=True))
            box = QFrame()
            box.setStyleSheet("QFrame{background:white;border:1px solid #dbe5f0;border-radius:12px}"
                              "QLabel{border:none;background:transparent}")
            g = QGridLayout(box)
            g.setContentsMargins(18, 12, 18, 12)
            for i, (name, gb) in enumerate(programs):
                g.addWidget(label(f"<b>{name}</b>"), i, 0)
                g.addWidget(label(f"{gb:.1f} Go", align=Qt.AlignRight), i, 1)
            v.addWidget(box)
        else:
            v.addWidget(label("Aucun gros programme ouvert : ce PC a peu de mémoire pour ce modèle.", "note", wrap=True))
        v.addWidget(label("FormScan ne ferme aucun programme lui-même.", "note"))
        row = QHBoxLayout()
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        row.addStretch(1)
        anyway = QPushButton("Lire quand même")
        anyway.setToolTip("Le PC peut devenir très lent pendant la lecture")
        anyway.clicked.connect(lambda: self.done_with("force"))
        row.addWidget(anyway)
        if light:
            lb = QPushButton("Modèle plus léger")  # no size shown (owner 2026-11-22)
            lb.setToolTip("Moins de mémoire, un peu moins précis")
            lb.clicked.connect(lambda: self.done_with("light"))
            row.addWidget(lb)
        retry = QPushButton("Réessayer", objectName="primary")
        retry.clicked.connect(lambda: self.done_with("retry"))
        row.addWidget(retry)
        v.addLayout(row)

    def done_with(self, c):
        self.choice = c
        self.accept()


IDLE_S = int(os.environ.get("SCAN_IDLE_S", 180))  # no reading for 3 min: the engine stops and frees its memory


# ------------------------------------------------------------------ window
class Window(QMainWindow):
    ask_load = Signal(object)
    ask_unload = Signal()
    KEEP_ENGINE = {3}  # screens where the engine is in use (reading): never put to sleep there
    ask_run = Signal(list, dict)

    def __init__(self):
        super().__init__()
        self.lic = licensing.License()
        c = self.lic.customer
        try:  # "FormScan F" (LFM, French) or "FormScan A" (Qwen 4B, Arabic and others): the user knows which one he has
            import hardware
            self.setWindowTitle(("FormScan " + hardware.edition()).strip())
        except Exception:
            self.setWindowTitle("FormScan")
        self.resize(1380, 900)
        self.setMinimumSize(1000, 640)
        self.reading = False
        form_dir = Path(os.environ.get("SCAN_FORM_DIR", HERE / "form"))
        self.models = invoice.load_models(form_dir / "modeles")
        self.model = None
        self.jobs = []          # [(path, page index)] or, invoices of several pages, [(path, page, more pages)]
        self.doc_pages = 1      # pages of one invoice (the model says it)
        self.pool = []          # every page added, in order (invoices of several pages are cut from it)
        self.first_doc = None   # the pages the user checked for the first invoice
        self._npages = {}
        self.order_problems = {}  # {job: "what is wrong with its pages"} found before reading
        self.order_answer = None  # None (not answered) | "fix" | "timeout" | "stop"
        self.order_box = None
        self.job_rank = {}
        self.fmt = "excel"
        self.results = []
        self.ready = False
        self.loading = False
        self.started = 0.0

        self.thread = QThread(self)
        self.worker = Worker(self.lic)
        self.worker.moveToThread(self.thread)
        self.ask_load.connect(self.worker.load)
        self.ask_unload.connect(self.worker.unload)
        self.worker.unloaded.connect(self.on_unloaded)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.sleep_engine)
        self.ask_run.connect(self.worker.run)
        self.worker.loaded.connect(self.on_loaded)
        self.worker.failed.connect(self.on_failed)
        self.worker.page_started.connect(self.on_page_started)
        self.worker.progress.connect(self.on_progress)
        self.worker.waiting.connect(self.on_waiting)
        self.worker.finished.connect(self.on_finished)
        self.thread.start()
        if not os.environ.get("SCAN_SHOT"):
            QTimer.singleShot(0, lambda: self.ensure_engine(interactive=False))

        root = QWidget(objectName="root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self.topbar(c))
        v.addWidget(self.stepbar())
        self.stack = QStackedWidget()
        for page in (self.page_models(), self.page_files(), self.page_format(), self.page_reading(), self.page_review()):
            self.stack.addWidget(page)
        v.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.go(0)
        self.refresh_license()

    # ---------------- what the app reads: factures or formulaires
    def doc_kind(self):
        return "form" if (self.model or {}).get("kind") == "form" else "invoice"

    def words(self):
        return Words(self.doc_kind())

    def refresh_words(self):
        """Every text that names what is read: facture(s) or formulaire(s)."""
        w = self.words()
        if getattr(self, "files_h1", None):
            self.files_h1.setText(f"Ajoutez les {w.many} à lire")
        if len(getattr(self, "step_labels", [])) > 1:
            self.step_labels[1].setText(f"2  {w.caps}")
        if getattr(self, "review_note", None):
            self.review_note.setText(f"Cliquez {w.un.split(' ou ')[0]}, corrigez les cases jaunes si besoin, puis enregistrez.")
        if getattr(self, "run_btn", None):
            self.update_count()
            self.refresh_license()

    # ---------------- chrome
    def topbar(self, c):
        bar = QFrame(objectName="topbar")
        bar.setFixedHeight(84)
        h = QHBoxLayout(bar)
        h.setContentsMargins(28, 10, 28, 10)
        logo = QLabel()
        lp = RES / "logo.png"
        if lp.exists():
            logo.setPixmap(QPixmap(str(lp)).scaled(54, 54, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.setWindowIcon(app_icon())
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label("FormScan", "brand"))
        col.addWidget(label("Lecture de factures  ·  100 % sur ce PC, sans Internet", "client"))
        h.addLayout(col)
        h.addStretch(1)
        self.ai_pill = QPushButton("Préparation du moteur…", objectName="pill")
        self.ai_pill.setEnabled(False)
        self.lic_pill = QPushButton("", objectName="pill")
        self.lic_pill.setCursor(Qt.PointingHandCursor)
        self.lic_pill.clicked.connect(self.show_license)
        self.contact_btn = QPushButton("  Contactez-nous", objectName="pill")  # owner 2026-11-19: always there, top right
        self.contact_btn.setIcon(QIcon(whatsapp_pixmap(24)))
        self.contact_btn.setIconSize(QSize(24, 24))
        self.contact_btn.setCursor(Qt.PointingHandCursor)
        self.contact_btn.setToolTip(f"Appel ou WhatsApp : {SUPPORT_PHONE}")
        self.contact_btn.clicked.connect(self.show_contact)
        h.addWidget(self.ai_pill)
        self.ai_pill.hide()  # owner 2026-11-19: the engine pill (« Moteur en attente »…) is not shown any more
        h.addSpacing(10)
        h.addWidget(self.lic_pill)
        h.addSpacing(10)
        h.addWidget(self.contact_btn)
        return bar

    # ---------------- the window: the size the user chose is kept, full screen on F11 (owner 2026-11-21; the
    # « Plein écran » button was removed the same day at the owner's request: F11 / Esc only)
    def toggle_full(self):
        if self.isFullScreen():
            self.showMaximized() if getattr(self, "_was_max", False) else self.showNormal()
        else:
            self._was_max = self.isMaximized()
            self.showFullScreen()
        self.save_window()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F11 or (e.key() == Qt.Key_Escape and self.isFullScreen()):
            self.toggle_full()
            return
        super().keyPressEvent(e)

    def save_window(self):
        if os.environ.get("SCAN_SHOT"):
            return
        try:
            mode = "full" if self.isFullScreen() else "max" if self.isMaximized() else "normal"
            if mode == "full" and getattr(self, "_was_max", False):
                mode = "full_max"
            WINDOW_FILE.write_text(json.dumps({"geometry": bytes(self.saveGeometry().toBase64()).decode("ascii"),
                                               "mode": mode}), encoding="utf-8")
        except Exception:  # noqa: BLE001 (a read-only profile: the size is simply not kept)
            log.warning("window size not saved", exc_info=True)

    def show_saved(self) -> bool:
        """Show the window as the user left it last time (size, place, maximised or full screen). False: nothing kept."""
        if os.environ.get("SCAN_SHOT"):
            return False
        try:
            d = json.loads(WINDOW_FILE.read_text(encoding="utf-8"))
            if not self.restoreGeometry(QByteArray.fromBase64(d["geometry"].encode("ascii"))):
                return False
        except Exception:  # noqa: BLE001
            return False
        mode = d.get("mode", "normal")
        self._was_max = mode in ("max", "full_max")
        if mode.startswith("full"):
            self.showFullScreen()
        elif mode == "max":
            self.showMaximized()
        else:
            self.show()
        return True

    def show_contact(self):
        ContactDialog(self, self.lic.status()["device"]).exec()

    def touch_license(self):
        """Save the date seen and count the days of use (licence.touch), with the time FormScan ran since last time."""
        now = time.monotonic()
        last, self._touched = getattr(self, "_touched", None), now
        try:
            self.lic.touch(0.0 if last is None else now - last)
        except Exception as e:  # never stop the app for this
            log.warning("licence touch: %s", e)
        self.refresh_license()

    def lock_if_needed(self):
        """The trial or the licence is over: FormScan is open but cannot be used. The lock window stays until a good key
        is pasted; « Quitter FormScan » (or the X) closes the program. Owner 2026-11-19."""
        if self.reading or getattr(self, "_locking", False) or self.lic.status()["can_read"]:
            return
        self._locking = True
        try:
            while not self.lic.status()["can_read"]:
                d = LicenseDialog(self.lic, self, locked=True)
                if not d.exec() and not self.lic.status()["can_read"]:
                    log.info("licence terminée : FormScan fermé depuis la fenêtre de blocage")
                    self.close()
                    QApplication.quit()
                    return
        finally:
            self._locking = False
        self.refresh_license()

    def stepbar(self):
        w = QFrame(objectName="steps")
        w.setStyleSheet("#steps{background:white;border-bottom:1px solid #dfe7f0}")
        h = QHBoxLayout(w)
        h.setContentsMargins(28, 4, 28, 4)
        self.step_labels = []
        for i, name in enumerate(["Modèle", "Factures", "Format", "Lecture", "Vérification"]):
            if i:
                h.addWidget(label("›"))
            lb = label(f"{i + 1}  {name}")
            self.step_labels.append(lb)
            h.addWidget(lb)
        h.addStretch(1)
        return w

    def go(self, i):
        self.stack.setCurrentIndex(i)
        self.touch_idle()
        self.refresh_words()
        for k, lb in enumerate(self.step_labels):
            lb.setProperty("on", "true" if k == i else "false")
            lb.style().unpolish(lb)
            lb.style().polish(lb)

    def page_frame(self, title, sub):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(48, 30, 48, 28)
        v.setSpacing(10)
        v.addWidget(label(title, "h1"))
        s = label(sub, "h2", wrap=True)
        v.addWidget(s)
        v.addSpacing(12)
        return w, v, s

    # ---------------- 1. layout
    def page_models(self):
        w, v, _ = self.page_frame("Quel modèle de facture ?", "Cliquez sur le modèle qui ressemble à vos factures.")
        row = QHBoxLayout()
        row.setSpacing(28)
        if not self.models:
            v.addWidget(label("Aucun modèle trouvé dans le dossier « modeles ».", "warn"))
        for m in self.models:
            card = Card()
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            cv = QHBoxLayout(card)
            cv.setContentsMargins(22, 22, 22, 22)
            cv.setSpacing(22)
            img = QLabel()
            img.setPixmap(QPixmap(str(m["_dir"] / m["example"])).scaled(250, 354, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            img.setStyleSheet("border:1px solid #dbe5f0;border-radius:6px;background:white")
            cv.addWidget(img, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.addWidget(label(m["title"], "cardTitle", wrap=True))
            col.addWidget(label(m["subtitle"], "cardText", wrap=True))
            col.addSpacing(10)
            what = ", ".join(f["name"] for f in m["header"][:5]) + "…"
            col.addWidget(label(f"<b>En-tête :</b> {what}", "cardText", wrap=True))
            col.addWidget(label(f"<b>Articles :</b> {', '.join(c['name'] for c in m['columns'])}", "cardText", wrap=True))
            col.addWidget(label(f"<b>Totaux :</b> {', '.join(t['name'] for t in m['totals'])}", "cardText", wrap=True))
            col.addStretch(1)
            b = QPushButton("Choisir ce modèle  →", objectName="primary")
            b.clicked.connect(lambda _=False, mm=m: self.pick_model(mm))
            col.addWidget(b)
            cv.addLayout(col, 1)
            card.clicked.connect(lambda mm=m: self.pick_model(mm))
            row.addWidget(card)
        v.addLayout(row, 1)
        return w

    def pick_model(self, m):
        self.model = m
        if int(m.get("pages", 1) or 1) != self.doc_pages:
            self.set_doc_pages(m.get("pages", 1))
        self.files_title.setText(f"Modèle choisi : <b>{m['title']}</b>. Ajoutez les factures (photos, scans ou PDF).")
        self.go(1)

    # ---------------- 2. files
    def page_files(self):
        w, v, self.files_title = self.page_frame("Ajoutez les factures à lire", "")
        self.files_h1 = w.findChild(QLabel, "h1")
        self.files_title.setTextFormat(Qt.RichText)
        prow = QHBoxLayout()
        self.pages_note = label("", "warn", wrap=True)
        self.pages_note.setTextFormat(Qt.RichText)
        prow.addWidget(self.pages_note, 1)
        self.pages_btn = QPushButton("Changer le nombre de pages")
        self.pages_btn.clicked.connect(self.change_pages)
        prow.addWidget(self.pages_btn, 0, Qt.AlignTop)
        v.addLayout(prow)
        self.pages_note.hide()
        self.pages_btn.hide()
        top = QHBoxLayout()
        top.setSpacing(18)
        b1 = QPushButton("  Choisir un dossier", objectName="big")
        b1.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon))
        b1.setIconSize(QSize(30, 30))
        b1.clicked.connect(self.add_folder)
        b2 = QPushButton("  Choisir des images ou des PDF", objectName="big")
        b2.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_FileIcon))
        b2.setIconSize(QSize(30, 30))
        b2.clicked.connect(self.add_files)
        top.addWidget(b1)
        top.addWidget(b2)
        self.drop = label("ou glissez les fichiers ici", "drop", align=Qt.AlignCenter)
        self.drop.setMinimumHeight(86)
        top.addWidget(self.drop, 1)
        v.addLayout(top)
        self.file_list = QListWidget()
        self.file_list.setViewMode(QListWidget.IconMode)
        self.file_list.setIconSize(QSize(130, 170))
        self.file_list.setGridSize(QSize(170, 230))
        self.file_list.setResizeMode(QListWidget.Adjust)
        self.file_list.setMovement(QListWidget.Static)
        self.file_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.file_list.setWordWrap(True)
        v.addWidget(self.file_list, 1)
        bottom = QHBoxLayout()
        back = QPushButton("←  Retour")
        back.clicked.connect(lambda: self.go(0))
        rm = QPushButton("Retirer la sélection")
        rm.clicked.connect(self.remove_selected)
        clear = QPushButton("Tout effacer")
        clear.clicked.connect(self.clear_files)
        self.count_label = label("Aucune page", "summary")
        self.files_next = QPushButton("Suivant  →", objectName="primary")
        self.files_next.setEnabled(False)
        self.files_next.clicked.connect(lambda: self.go(2))
        for x in (back, rm, clear):
            bottom.addWidget(x)
        bottom.addStretch(1)
        bottom.addWidget(self.count_label)
        bottom.addSpacing(16)
        bottom.addWidget(self.files_next)
        v.addLayout(bottom)
        w.setAcceptDrops(True)
        w.dragEnterEvent = self.drag_enter
        w.dragLeaveEvent = lambda e: self.set_hot(False)
        w.dropEvent = self.drop_event
        return w

    def set_hot(self, on):
        self.drop.setProperty("hot", "true" if on else "false")
        self.drop.style().unpolish(self.drop)
        self.drop.style().polish(self.drop)

    def drag_enter(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.set_hot(True)

    def drop_event(self, e):
        self.set_hot(False)
        paths = []
        for u in e.mimeData().urls():
            p = Path(u.toLocalFile())
            paths += sorted((x for x in p.rglob("*") if x.suffix.lower() in EXTS), key=natural_key) if p.is_dir() else [p]
        self.add_paths(paths)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier des factures")
        if d:
            self.add_paths(sorted((x for x in Path(d).rglob("*") if x.suffix.lower() in EXTS), key=natural_key))

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Factures", "", "Images et PDF (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.pdf)")
        self.add_paths(sorted((Path(f) for f in fs), key=natural_key))

    # ---------------- invoices of several pages
    def file_count(self, path) -> int:
        path = str(path)
        if path not in self._npages:
            self._npages[path] = pdf_count(path) if path.lower().endswith(".pdf") else 1
        return self._npages[path]

    def all_pages(self):
        return list(self.pool) if self.doc_pages > 1 else [x for j in self.jobs for x in pages_of(j)]

    def set_doc_pages(self, n):
        """Change the pages per invoice: the pages already added are cut again."""
        n = max(1, int(n or 1))
        pages = self.all_pages()
        self.doc_pages, self.first_doc = n, None
        if n == 1:
            self.pool, self.jobs = [], pages
        else:
            self.pool = pages
            self.jobs = [job_of(d) for d in group_pages(pages, n, self.file_count)]
        self.fill_file_list()
        self.show_pages_note()

    def regroup(self):
        first = [tuple(x) for x in self.first_doc] if self.first_doc else []
        rest = [x for x in self.pool if x not in first]
        docs = ([first] if first else []) + group_pages(rest, self.doc_pages, self.file_count)
        self.jobs = [job_of(d) for d in docs]
        self.fill_file_list()

    def show_pages_note(self):
        multi = self.doc_pages > 1
        self.pages_note.setVisible(multi)
        n, w = self.doc_pages, self.words()
        self.pages_note.setText(f"<b>{w.up(w.un)} = {n} pages.</b>  Images : dans l'ordre des noms, {n} par {n}, les pages "
                                f"de chaque {w.one} à la suite.  PDF : {n} pages par {w.one} (un PDF par {w.one}, ou "
                                f"{w.toutes} dans un seul PDF)." if multi else "")
        self.pages_note.setToolTip(pages_rules(n, w) if multi else "")

    def change_pages(self):
        n = PageCountDialog(self, self.doc_pages, self.doc_kind()).ask()
        if n is not None and n != self.doc_pages:
            self.set_doc_pages(n)

    def lazy_thumb(self, it, path, page):
        """The list shows at once (a blank page icon); the real thumbnails come by small batches, so a PDF of
        1000 pages never freezes the window."""
        if not hasattr(self, "_blank"):  # (fill_file_list may have emptied _thumbs first)
            self._thumbs = getattr(self, "_thumbs", [])
            pm = QPixmap(120, 170)
            pm.fill(QColor("#ffffff"))
            pt = QPainter(pm)
            pt.setPen(QColor("#dbe5f0"))
            pt.drawRect(0, 0, 119, 169)
            pt.end()
            self._blank = QIcon(pm)
        it.setIcon(self._blank)
        self._thumbs.append((it, path, page))
        if len(self._thumbs) == 1:
            QTimer.singleShot(0, self._next_thumbs)

    def _next_thumbs(self):
        batch, self._thumbs = self._thumbs[:20], self._thumbs[20:]
        for it, path, page in batch:
            try:
                if it.listWidget() is not None:
                    it.setIcon(QIcon(thumb(path, page, 170)))
            except (RuntimeError, Exception):  # the item was removed meanwhile, or a page cannot be drawn
                pass
        if self._thumbs:
            QTimer.singleShot(0, self._next_thumbs)

    def fill_file_list(self):
        self.file_list.clear()
        self._thumbs = []
        for i, job in enumerate(self.jobs):
            pages = pages_of(job)
            p, k = pages[0]
            if self.doc_pages == 1:
                multi_pdf = p.lower().endswith(".pdf") and self.file_count(p) > 1
                it = QListWidgetItem(Path(p).name + (f"\npage {k + 1}" if multi_pdf else ""))
                it.setData(Qt.UserRole, (p, k))
            else:
                ok = len(pages) == self.doc_pages
                it = QListWidgetItem(("" if ok else "⚠ ") + f"{self.words().cap} {i + 1} · {len(pages)} page"
                                     + ("s" if len(pages) > 1 else "") + f"\n{short_pages(pages, 2)}")
                it.setData(Qt.UserRole, i)
                if not ok:
                    it.setForeground(QColor("#b05a00"))
            it.setToolTip("\n".join(short_pages([x]) for x in pages))
            self.file_list.addItem(it)
            self.lazy_thumb(it, p, k)
        self.update_count()

    def add_paths(self, paths):
        if self.doc_pages > 1:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                known = set(self.pool)
                for p in paths:
                    if Path(p).suffix.lower() not in EXTS or not Path(p).exists():
                        continue
                    for k in range(self.file_count(p)):
                        if (str(p), k) not in known:
                            self.pool.append((str(p), k))
                            known.add((str(p), k))
                self.regroup()
            finally:
                QApplication.restoreOverrideCursor()
            return
        known = set(self.jobs)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for p in paths:
                if p.suffix.lower() not in EXTS or not p.exists():
                    continue
                pages = range(pdf_count(p)) if p.suffix.lower() == ".pdf" else [0]
                for k in pages:
                    if (str(p), k) in known:
                        continue
                    self.jobs.append((str(p), k))
                    name = p.name + (f"\npage {k + 1}" if p.suffix.lower() == ".pdf" and len(pages) > 1 else "")
                    it = QListWidgetItem(name)
                    it.setData(Qt.UserRole, (str(p), k))
                    it.setToolTip(str(p))
                    self.file_list.addItem(it)
                    self.lazy_thumb(it, str(p), k)
        finally:
            QApplication.restoreOverrideCursor()
        self.update_count()

    def remove_selected(self):
        if self.doc_pages > 1:
            gone = set()
            for it in self.file_list.selectedItems():
                gone |= set(pages_of(self.jobs[it.data(Qt.UserRole)]))
            if self.first_doc and set(map(tuple, self.first_doc)) <= gone:
                self.first_doc = None
            self.pool = [x for x in self.pool if x not in gone]
            self.regroup()
            return
        for it in self.file_list.selectedItems():
            self.jobs.remove(tuple(it.data(Qt.UserRole)))
            self.file_list.takeItem(self.file_list.row(it))
        self.update_count()

    def clear_files(self):
        self.jobs.clear()
        self.pool.clear()
        self.first_doc = None
        self.file_list.clear()
        self.update_count()

    def update_count(self):
        n, w = len(self.jobs), self.words()
        empty = f"Aucun{w.e} {w.one}" if w.kind else "Aucun fichier"
        self.count_label.setText(empty if not n else f"{w.n(n)} {w.adj('prêt', k=n)}")
        if n and self.doc_pages > 1:
            bad = sum(1 for j in self.jobs if len(pages_of(j)) != self.doc_pages)
            self.count_label.setText(f"{w.n(n)} de {self.doc_pages} pages"
                                     + (f"  ·  ⚠ {bad} {w.adj('incomplet', 'incomplète', bad)}" if bad else ""))
        self.files_next.setEnabled(n > 0)
        self.run_btn.setText(f"Lancer la lecture  ({w.n(n)})")

    # ---------------- 3. format
    def page_format(self):
        w, v, _ = self.page_frame("Quel fichier voulez-vous à la fin ?",
                                  "Vous pourrez encore changer de format après la vérification.")
        row = QHBoxLayout()
        row.setSpacing(26)
        self.fmt_cards = {}
        info = {"excel": ("Excel", "#1f8f4e", "X", "Un tableau : une ligne par facture, et une feuille avec tous les articles. "
                          "Les valeurs à vérifier sont en jaune."),
                "word": ("Word", "#2b5cb8", "W", "Un fichier modifiable : une page par facture, avec ses articles et ses totaux."),
                "pdf": ("PDF", "#c8382c", "PDF", "Un rapport prêt à imprimer ou à envoyer, une page par facture.")}
        for key, (name, color, letter, text) in info.items():
            card = Card()
            cv = QVBoxLayout(card)
            cv.setContentsMargins(26, 30, 26, 30)
            cv.setSpacing(14)
            ic = label(letter, align=Qt.AlignCenter)
            ic.setFixedSize(92, 92)
            ic.setStyleSheet(f"background:{color};color:white;border-radius:22px;font-size:{34 if len(letter) == 1 else 26}px;font-weight:800")
            cv.addWidget(ic, 0, Qt.AlignHCenter)
            cv.addWidget(label(name, "cardTitle", align=Qt.AlignCenter))
            cv.addWidget(label(text, "cardText", wrap=True, align=Qt.AlignCenter))
            cv.addStretch(1)
            card.clicked.connect(lambda k=key: self.pick_fmt(k))
            card.setFixedHeight(300)
            self.fmt_cards[key] = card
            row.addWidget(card)
        v.addLayout(row)
        v.addStretch(1)
        self.speed_note = label("", "note", wrap=True)
        v.addWidget(self.speed_note)
        bottom = QHBoxLayout()
        back = QPushButton("←  Retour")
        back.clicked.connect(lambda: self.go(1))
        bottom.addWidget(back)
        bottom.addStretch(1)
        self.run_btn = QPushButton("Lancer la lecture", objectName="primary")
        self.run_btn.clicked.connect(self.start)
        bottom.addWidget(self.run_btn)
        v.addLayout(bottom)
        self.pick_fmt("excel")
        return w

    def pick_fmt(self, k):
        self.fmt = k
        for key, c in self.fmt_cards.items():
            c.select(key == k)
        if hasattr(self, "save_btn"):
            self.update_save_label()

    # ---------------- 4. reading
    def page_reading(self):
        w, v, self.read_sub = self.page_frame("Lecture en cours…", "Tout se passe sur ce PC, sans Internet.")
        row = QHBoxLayout()
        row.setSpacing(30)
        self.read_thumb = QLabel()
        self.read_thumb.setFixedSize(260, 368)
        self.read_thumb.setAlignment(Qt.AlignCenter)
        self.read_thumb.setStyleSheet("background:white;border:2px solid #dbe5f0;border-radius:14px")
        row.addWidget(self.read_thumb, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(14)
        self.read_now = label("", "summary")
        col.addWidget(self.read_now)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(30)
        col.addWidget(self.bar)
        self.read_eta = label("", "h2")
        col.addWidget(self.read_eta)
        self.done_list = QListWidget()
        col.addWidget(self.done_list, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        self.stop_btn = QPushButton("Arrêter après cette page")
        self.stop_btn.clicked.connect(self.stop_reading)
        h.addWidget(self.stop_btn)
        col.addLayout(h)
        row.addLayout(col, 1)
        v.addLayout(row, 1)
        return w

    def start(self):
        if not self.jobs or not self.model:
            return
        if not self.fit_batch():
            self.refresh_license()
            return
        self.refresh_license()
        if not self.ensure_engine():
            return
        self.results = [None] * len(self.jobs)
        self.done_list.clear()
        self.bar.setRange(0, len(self.jobs))
        self.bar.setValue(0)
        self.bar.setFormat("%v / %m")
        self.stop_btn.setEnabled(True)
        self.go(3)
        self.ask_order()
        self.started = time.perf_counter()
        if not self.ready:
            self.read_now.setText("Démarrage du modèle IA…")
            self.read_eta.setText("La première fois, cela prend quelques secondes.")
            self.pending_start = True
            return
        self.worker.stop = False
        self.reading = True
        self.ask_run.emit(list(self.jobs), self.model)

    def stop_reading(self):
        self.worker.stop = True
        self.stop_btn.setEnabled(False)
        self.stop_btn.setText(f"Arrêt après {self.words().ce}…")

    def on_page_started(self, i):
        pages = pages_of(self.jobs[i])
        path, page = pages[0]
        self.read_thumb.setPixmap(thumb(path, page, 360).scaled(250, 356, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        w = self.words()
        if self.stop_btn.isEnabled():
            self.stop_btn.setText(f"Arrêter après {w.ce}")
        self.read_now.setText(f"{w.cap} {i + 1} sur {len(self.jobs)}  ·  {Path(path).name}"
                              + (f"  ({len(pages)} pages)" if len(pages) > 1 else ""))
        done = sum(1 for r in self.results if r)
        if done:
            per = (time.perf_counter() - self.started) / done
            left = per * (len(self.jobs) - done)
            self.read_eta.setText(f"Environ {self.fmt_time(left)} restantes  ·  {per:.0f} s par {w.one}")
        else:
            self.read_eta.setText("Calcul du temps restant…")

    @staticmethod
    def fmt_time(s):
        return f"{s / 60:.0f} min" if s >= 90 else f"{s:.0f} s"

    def take_skipped(self, k, inv) -> bool:
        """A page put aside by the page check: in the list (grey), not in the results."""
        if not inv.get("skipped"):
            return False
        self.results[k] = inv
        self.bar.setValue(sum(1 for r in self.results if r))
        it = QListWidgetItem(f"⏭   Page {inv['page']} mise de côté : {SKIP_WHY[inv['skipped']]}   ({Path(inv['file']).name})")
        it.setForeground(QColor("#6b7785"))
        self.done_list.addItem(it)
        self.done_list.scrollToBottom()
        return True

    def show_skipped(self):
        """End of the reading: which pages were put aside, why, and what was done (not read, not in the file)."""
        sk = getattr(self, "skipped", [])
        if hasattr(self, "skip_btn"):
            self.skip_btn.setVisible(bool(sk))
            self.skip_btn.setText(f"⏭  {len(sk)} page{'s' if len(sk) > 1 else ''} mise{'s' if len(sk) > 1 else ''} de côté : "
                                  + ", ".join(str(x["page"]) for x in sk[:12]) + ("…" if len(sk) > 12 else "") + "   (voir)")
        if not sk:
            return
        d = QDialog(self)
        d.setWindowTitle("Pages mises de côté")
        d.setMinimumWidth(720)
        v = QVBoxLayout(d)
        v.setContentsMargins(28, 24, 28, 20)
        v.setSpacing(12)
        n = len(sk)
        v.addWidget(label(f"{n} page{'s' if n > 1 else ''} mise{'s' if n > 1 else ''} de côté", "h1"))
        v.addWidget(label(("Ces pages ne ressemblent pas à des documents de ce modèle. " if n > 1 else
                           "Cette page ne ressemble pas à un document de ce modèle. ") +
                          "FormScan ne les a pas lues : elles ne sont pas dans le résultat (Excel, Word, PDF) et ne "
                          "sont pas comptées.", "h2", wrap=True))
        lst = QListWidget()
        lst.setStyleSheet("QListWidget{font-size:16px;border:2px solid #f5d899;border-radius:12px;background:#fffaf0}"
                          "QListWidget::item{padding:6px}")
        for x in sk:
            lst.addItem(f"Page {x['page']}  ({Path(x['file']).name})  :  {SKIP_WHY[x['skipped']]}")
        lst.setMinimumHeight(min(320, 44 + 34 * n))
        v.addWidget(lst)
        v.addWidget(label("Si une de ces pages est bien un document à lire, cliquez « Lire quand même ces pages ».",
                          "note", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        again = QPushButton("Lire quand même ces pages")
        ok = QPushButton("OK, les laisser de côté", objectName="primary")
        again.clicked.connect(lambda: (d.done(2)))
        ok.clicked.connect(d.accept)
        row.addWidget(again)
        row.addWidget(ok)
        v.addLayout(row)
        if d.exec() == 2:
            self.read_skipped()

    def read_skipped(self):
        """Read the pages put aside, without the page check; their results join the others."""
        sk = list(getattr(self, "skipped", []))
        if not sk or self.reading or not self.ensure_engine():
            return
        self._extra = {"jobs": self.jobs, "results": [r for r in self.results if r and not r.get("skipped")]}
        self.jobs = [x["_job"] for x in sk]
        self.results = [None] * len(self.jobs)
        self.offset = 0
        self.skipped = []
        self.done_list.clear()
        self.bar.setRange(0, len(self.jobs))
        self.bar.setValue(0)
        self.bar.setFormat("%v / %m")
        self.stop_btn.setEnabled(True)
        self.go(3)
        self.started = time.perf_counter()
        self.worker.stop = False
        self.worker.force = True
        self.reading = True
        self.ask_run.emit(list(self.jobs), getattr(self, "read_model", None) or self.model)

    def on_progress(self, i, inv):
        if self.take_skipped(i, inv):
            return
        self.page_flag(self.jobs[i], inv)
        self.results[i] = inv
        self.bar.setValue(sum(1 for r in self.results if r))
        n = len(inv["flags"])
        num_ = inv["header"].get("numero") or "?"
        txt = f"✔   N° {num_} — tout est cohérent" if not n else f"⚠   N° {num_} — {n} valeur{'s' if n > 1 else ''} à vérifier"
        it = QListWidgetItem(f"{txt}   ({Path(inv['file']).name}, {inv['seconds']:.0f} s)")
        it.setForeground(QColor("#1f7a3e") if not n else QColor("#8a5a00"))
        self.done_list.addItem(it)
        self.done_list.scrollToBottom()
        self.refresh_license()

    def on_finished(self, why):
        self.reading = False
        self.touch_idle()
        self.stop_btn.setText("Arrêter après cette page")
        self.close_order_box()
        if self.job_rank and len(self.results) == len(self.jobs):  # the documents with a problem were read last
            pairs = sorted(zip(self.jobs, self.results), key=lambda p: self.job_rank.get(p[0], 1e9))
            self.jobs, self.results = [p[0] for p in pairs], [p[1] for p in pairs]
        report = self.order_report()
        got = [r for r in self.results if r]
        extra, self._extra = getattr(self, "_extra", None), None
        self.skipped = [r for r in got if r.get("skipped")]  # empty pages, other documents: reported, not saved
        got = [r for r in got if not r.get("skipped")]
        if extra:  # the pages read anyway join the results already there
            self.jobs = extra["jobs"]
            got = extra["results"] + got
        if why == "license":
            w = self.words()
            QMessageBox.information(self, "Licence", "Les pages gratuites de l'essai sont épuisées.\n"
                                    f"{w.n(len(got))} {w.adj('lu', k=len(got))}. Entrez un code de licence pour lire la suite.\n\n"
                                    f"Pour obtenir votre code : {SUPPORT_PHONE} (WhatsApp ou appel).")
            QTimer.singleShot(0, self.lock_if_needed)  # after the results are shown: what was read is kept
        self.results = got
        if got:
            self.fill_review()
            self.go(4)
        else:
            self.go(2)
        if report:
            self.show_order_report(report)
        QTimer.singleShot(250, self.show_skipped)

    # ---------------- 5. review
    def page_review(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 18, 28, 18)
        v.setSpacing(12)
        top = QHBoxLayout()
        self.summary = label("", "summary")
        top.addWidget(self.summary)
        self.skip_btn = QPushButton("")  # the pages put aside by the page check: shown again on a click
        self.skip_btn.setStyleSheet("QPushButton{background:#fff4d6;border:1px solid #f5c95b;border-radius:12px;"
                                    "padding:6px 14px;color:#7a5200;font-weight:600}")
        self.skip_btn.clicked.connect(self.show_skipped)
        self.skip_btn.hide()
        top.addWidget(self.skip_btn)
        top.addStretch(1)
        self.review_note = label("Cliquez une facture, corrigez les cases jaunes si besoin, puis enregistrez.", "note")
        top.addWidget(self.review_note)
        v.addLayout(top)
        split = QSplitter()
        self.inv_list = QListWidget()
        self.inv_list.setMinimumWidth(230)
        self.inv_list.currentRowChanged.connect(self.show_invoice)
        split.addWidget(self.inv_list)
        self.view = ImageView()
        split.addWidget(self.view)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        self.reason = label("", "warn", wrap=True)
        rv.addWidget(self.reason)
        self.tabs = QTabWidget()
        self.t_head = self.make_table(["Champ", "Valeur"])
        self.t_lines = self.make_table([])
        self.t_lines.setStyleSheet("QTableWidget{font-size:15px} QHeaderView::section{font-size:14px;padding:6px}")
        self.t_tot = self.make_table(["Total", "Valeur"])
        self.tabs.addTab(self.t_head, "Informations")
        lw = QWidget()
        lv = QVBoxLayout(lw)
        lv.setContentsMargins(0, 8, 0, 0)
        lv.addWidget(self.t_lines, 1)
        lb = QHBoxLayout()
        add = QPushButton("+ Ajouter une ligne")
        add.clicked.connect(self.add_line)
        rem = QPushButton("− Supprimer la ligne")
        rem.clicked.connect(self.del_line)
        lb.addWidget(add)
        lb.addWidget(rem)
        lb.addStretch(1)
        lv.addLayout(lb)
        self.tabs.addTab(lw, "Articles")
        self.tabs.addTab(self.t_tot, "Totaux")
        rv.addWidget(self.tabs, 1)
        split.addWidget(right)
        split.setStretchFactor(1, 2)
        split.setStretchFactor(2, 3)
        split.setSizes([250, 470, 760])
        v.addWidget(split, 1)
        bottom = QHBoxLayout()
        again = QPushButton("↺  Nouvelle lecture")
        again.clicked.connect(self.new_batch)
        bottom.addWidget(again)
        bottom.addStretch(1)
        self.fmt_buttons = {}
        for k, n in (("excel", "Excel"), ("word", "Word"), ("pdf", "PDF")):
            b = QPushButton(n)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, kk=k: self.pick_fmt(kk))
            self.fmt_buttons[k] = b
            bottom.addWidget(b)
        bottom.addSpacing(14)
        self.save_btn = QPushButton("", objectName="primary")
        self.save_btn.clicked.connect(self.save)
        bottom.addWidget(self.save_btn)
        v.addLayout(bottom)
        self.loading = False
        return w

    def make_table(self, headers):
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(40)
        t.horizontalHeader().setStretchLastSection(True)
        t.setWordWrap(False)
        t.itemChanged.connect(self.cell_edited)
        t.currentCellChanged.connect(lambda *_: self.show_reason())
        return t

    def update_save_label(self):
        names = {"excel": "Excel", "word": "Word", "pdf": "PDF"}
        self.save_btn.setText(f"Enregistrer le fichier {names[self.fmt]}")
        for k, b in self.fmt_buttons.items():
            b.setChecked(k == self.fmt)
            b.setStyleSheet("background:#1b5fd1;color:white;border-color:#1b5fd1" if k == self.fmt else "")

    def fill_review(self):
        self.update_save_label()
        self.inv_list.clear()
        for inv in self.results:
            it = QListWidgetItem()
            self.inv_list.addItem(it)
        self.refresh_list()
        self.inv_list.setCurrentRow(0)

    def refresh_list(self):
        bad = 0
        for k, inv in enumerate(self.results):
            n = len(inv["flags"])
            bad += bool(n)
            it = self.inv_list.item(k)
            it.setText(f"{'✔' if not n else '⚠'}  N° {inv['header'].get('numero') or '?'}\n"
                       f"     {Path(inv['file']).name}" + (f"\n     {n} à vérifier" if n else ""))
            it.setForeground(QColor("#1f7a3e") if not n else QColor("#8a5a00"))
            it.setBackground(QColor("#ffffff") if not n else QColor("#fff8dc"))
        tot = len(self.results)
        w = self.words()
        txt = f"{w.n(tot)} {w.adj('lu', k=tot)}   ·   ✔ {tot - bad} {w.adj('cohérent', k=tot - bad)}"
        self.summary.setText(txt + (f"   ·   ⚠ {bad} à vérifier" if bad else ""))

    def cur(self):
        r = self.inv_list.currentRow()
        return self.results[r] if 0 <= r < len(self.results) else None

    def put(self, t, r, c, text, cid=None, editable=True, flags=None):
        it = QTableWidgetItem(str(text))
        it.setData(Qt.UserRole, cid)
        if not editable:
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setForeground(QColor("#2c4a6b"))
            f = it.font()
            f.setBold(True)
            it.setFont(f)
        if cid and flags and cid in flags:
            it.setBackground(YELLOW)
            it.setToolTip(flags[cid])
        t.setItem(r, c, it)

    def show_invoice(self, row):
        inv = self.cur()
        if not inv:
            return
        self.loading = True
        m, fl = self.model, inv["flags"]
        self.view.show_image(inv.get("view"))
        self.t_head.setRowCount(len(m["header"]))
        for r, f in enumerate(m["header"]):
            self.put(self.t_head, r, 0, f["name"], editable=False)
            self.put(self.t_head, r, 1, inv["header"].get(f["key"], ""), f"header.{f['key']}", flags=fl)
        cols = m["columns"]
        self.t_lines.setColumnCount(len(cols))
        self.t_lines.setHorizontalHeaderLabels([c["name"] for c in cols])
        self.t_lines.setRowCount(len(inv["lines"]))
        for r, ln in enumerate(inv["lines"]):
            for c, col in enumerate(cols):
                self.put(self.t_lines, r, c, ln.get(col["key"], ""), f"lines.{r}.{col['key']}", flags=fl)
        hh = self.t_lines.horizontalHeader()
        hh.setStretchLastSection(False)
        self.t_lines.resizeColumnsToContents()
        for c, col in enumerate(cols):
            hh.setSectionResizeMode(c, QHeaderView.Interactive)
            self.t_lines.setColumnWidth(c, self.t_lines.columnWidth(c) + 18)
        self.t_head.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.t_tot.setRowCount(len(m["totals"]))
        for r, t in enumerate(m["totals"]):
            self.put(self.t_tot, r, 0, t["name"], editable=False)
            self.put(self.t_tot, r, 1, inv["totals"].get(t["key"], ""), f"totals.{t['key']}", flags=fl)
        self.t_tot.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        for i, part in enumerate(("header", "lines", "totals")):
            n = sum(1 for k in fl if k.startswith(part))
            base = ["Informations", "Articles", "Totaux"][i]
            self.tabs.setTabText(i, f"{base}  ⚠ {n}" if n else base)
        self.loading = False
        self.show_reason()

    def show_reason(self):
        inv = self.cur()
        if not inv:
            return
        t = self.tabs.currentWidget()
        if t not in (self.t_head, self.t_tot) and t not in getattr(self, "xtabs", {}).values():  # other tables: their own
            t = self.t_lines
        it = t.currentItem()
        cid = it.data(Qt.UserRole) if it else None
        fl = inv["flags"]
        if cid and cid in fl:
            self.reason.setText(f"⚠  {fl[cid]}")
        elif fl:
            self.reason.setText(f"⚠  {len(fl)} case(s) en jaune : comparez-les avec {self.words().le} à gauche. "
                                "Cliquez une case jaune pour voir pourquoi.")
        else:
            self.reason.setText(f"✔  Tous les calculs de {self.words().ce} sont justes.")
        self.reason.setStyleSheet("" if fl else "background:#e3f6e8;border:1px solid #8fd3a5;color:#1f5f33")

    def cell_edited(self, it):
        if self.loading or not it.data(Qt.UserRole):
            return
        inv = self.cur()
        part, *rest = it.data(Qt.UserRole).split(".")
        if part == "lines":
            inv["lines"][int(rest[0])][rest[1]] = it.text().strip()
            inv["lines"][int(rest[0])].pop("_bad", None)
        else:
            inv[part][rest[0]] = it.text().strip()
            (inv.get("_stamped") or {}).pop(f"{part}.{rest[0]}", None)  # seen and written by the user
        inv["flags"] = invoice.check(inv, self.model)
        self.refresh_list()
        keep = (self.tabs.currentIndex(), it.row(), it.column())
        self.show_invoice(self.inv_list.currentRow())
        self.tabs.setCurrentIndex(keep[0])

    def add_line(self):
        inv = self.cur()
        if inv:
            inv["lines"].append({c["key"]: "" for c in self.model["columns"]})
            inv["flags"] = invoice.check(inv, self.model)
            self.show_invoice(self.inv_list.currentRow())
            self.tabs.setCurrentIndex(1)
            self.refresh_list()

    def del_line(self):
        inv, r = self.cur(), self.t_lines.currentRow()
        if inv and 0 <= r < len(inv["lines"]):
            inv["lines"].pop(r)
            inv["flags"] = invoice.check(inv, self.model)
            self.show_invoice(self.inv_list.currentRow())
            self.tabs.setCurrentIndex(1)
            self.refresh_list()

    def save(self):
        split = getattr(self, "split", False)
        if split is True and len(self.results) > 1:
            return self.save_each()
        fn, ext, filt = export.SAVERS[self.fmt]
        if split == "sheets" and self.fmt == "excel" and len(self.results) > 1:
            fn = export.to_excel_sheets  # one workbook: the summary, then one sheet per document
        default = str(documents_dir() / f"factures_{self.model['id']}_{time.strftime('%Y-%m-%d_%H%M')}{ext}")
        p, _ = QFileDialog.getSaveFileName(self, "Enregistrer", default, filt)
        if not p:
            return
        if not p.lower().endswith(ext):
            p += ext
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            fn(self.results, self.model, p)
        except PermissionError:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Enregistrement impossible", CANNOT_WRITE)
            return
        finally:
            if QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
        box = QMessageBox(self)
        box.setWindowTitle("Enregistré")
        box.setText(f"Le fichier est prêt :\n{p}")
        open_b = box.addButton("Ouvrir le fichier", QMessageBox.AcceptRole)
        dir_b = box.addButton("Ouvrir le dossier", QMessageBox.ActionRole)
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_b:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        elif box.clickedButton() is dir_b:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).parent)))

    def save_each(self):
        """One file per document, all in a new folder chosen by the user."""
        start = str(documents_dir())
        d = QFileDialog.getExistingDirectory(self, "Dossier où enregistrer les fichiers", start)
        if not d:
            return
        folder = Path(d) / f"{self.model['id']}_{time.strftime('%Y-%m-%d_%H%M')}"
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            paths = export.save_each(self.results, self.model, self.fmt, folder)
        except PermissionError:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Enregistrement impossible", CANNOT_WRITE)
            return
        finally:
            if QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
        box = QMessageBox(self)
        box.setWindowTitle("Enregistré")
        box.setText(f"{len(paths)} fichiers sont prêts, un par document, dans le dossier :\n{folder}")
        dir_b = box.addButton("Ouvrir le dossier", QMessageBox.AcceptRole)
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is dir_b:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def new_batch(self):
        if QMessageBox.question(self, "Nouvelle lecture", "Commencer une nouvelle lecture ? "
                                "Pensez à enregistrer le fichier avant.") == QMessageBox.Yes:
            self.clear_files()
            self.results = []
            self.go(0)

    # ---------------- model and license
    def on_loaded(self, secs):
        self.ready = True
        self.loading = False
        self.touch_idle()
        plan = self.worker.plan or {}
        self.ai_pill.setText("●  Prêt à lire" + ("  ·  carte graphique" if plan.get("gpu") else ""))
        self.ai_pill.setToolTip(f"Moteur de lecture : {plan.get('label', '')}\nPourquoi : {plan.get('why', '')}" if plan else "")
        if getattr(self, "pending_start", False):
            self.pending_start = False
            self.started = time.perf_counter()
            self.reading = True
            self.ask_run.emit(list(self.jobs), self.model)

    def on_failed(self, msg):
        self.loading = False
        self.ai_pill.setText("⚠  Moteur arrêté")
        log.error(msg)
        QMessageBox.critical(self, "FormScan", "Le moteur de lecture n'a pas pu démarrer.\n\n"
                             f"{msg}\n\nFermez FormScan et rouvrez-le. Si le problème continue, contactez le support "
                             f"et envoyez le fichier :\n{DATA / 'moteur.log'}")

    # ---------------- the engine: free-memory check before it starts, sleep when idle
    def ensure_engine(self, interactive=True) -> bool:
        """Start the engine if it is not running. Not enough free memory: interactive -> say which programs to close
        (Réessayer / lighter model / anyway / cancel), else (at launch) wait for the first reading. False: cancelled."""
        if self.ready or self.loading:
            return True
        import hardware

        plan = hardware.choose()
        while True:
            need, free = hardware.engine_gb(plan), hardware.free_gb()
            if free >= need:
                break
            log.info("mémoire : %.1f Go libres, %.1f Go demandés (%s)", free, need, plan["variant"])
            if not interactive:
                self.ai_pill.setText("○  Moteur en attente")
                self.ai_pill.setToolTip(f"Pas assez de mémoire libre pour le démarrer maintenant ({free:.1f} Go libres, "
                                        f"{need:.1f} Go demandés). Il démarrera au lancement de la lecture.")
                return False
            light = hardware.lighter(plan, free)
            d = MemoryDialog(self, plan, need, free, hardware.big_programs(), light)
            d.exec()
            if d.choice == "retry":
                continue
            if d.choice == "light" and light:
                plan = light
                continue
            if d.choice == "force":
                break
            return False
        self.loading = True
        self.ai_pill.setText("Démarrage du moteur…")
        self.ai_pill.setToolTip("")
        self.ask_load.emit(plan)
        return True

    def touch_idle(self):
        if not os.environ.get("SCAN_SHOT") or os.environ.get("SCAN_IDLE_S"):
            self.idle.start(IDLE_S * 1000)

    def sleep_engine(self):
        if not self.ready or self.reading or self.loading:
            return
        if self.stack.currentIndex() in self.KEEP_ENGINE:
            self.touch_idle()
            return
        log.info("moteur en veille (mémoire libérée)")
        self.ready = False
        self.ask_unload.emit()

    def on_unloaded(self):
        self.ai_pill.setText("○  En veille · mémoire libérée")
        self.ai_pill.setToolTip("Le moteur est arrêté pour laisser la mémoire aux autres programmes.\n"
                                "Il redémarre tout seul à la prochaine lecture (quelques secondes).")

    def refresh_license(self):
        s = self.lic.status()
        short = {"trial_over": "Essai terminé", "expired": "Licence terminée", "clock": "Date du PC à corriger",
                 "days": "Licence terminée"}
        self.lic_pill.setText(self.words().say(s["message"]) if s["can_read"]
                              else "⚠  " + short.get(s.get("reason"), "Licence à activer"))  # a short pill: the full text is in the window
        self.lic_pill.setToolTip(self.words().say(s["message"]))
        self.speed_note.setText(f"Comptez environ une minute par {self.words().one} : le modèle lit tout sur le processeur de ce PC, "
                                "sans Internet. Vous pouvez laisser la lecture tourner et revenir plus tard.")
        return s

    def show_license(self):
        if not self.lic.status()["can_read"] and not os.environ.get("SCAN_SHOT"):
            return self.lock_if_needed()  # over: the lock window, not a window one can just close
        LicenseDialog(self.lic, self).exec()
        self.refresh_license()

    # ---------------- how many invoices may still be read
    def ask_batch(self, chk) -> str:
        """The folder holds more invoices than the licence has left: keep | code | cancel."""
        box = QMessageBox(self)
        w = self.words()
        box.setWindowTitle(f"Pas assez de {w.many} {w.adj('restant', k=2)}")
        box.setIcon(QMessageBox.Warning)
        box.setText(w.say(chk["message"]))
        keep = box.addButton(f"Garder {w.first(chk['left'])}", QMessageBox.AcceptRole) if chk["left"] else None
        code = box.addButton("Ajouter une recharge", QMessageBox.ActionRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec()
        b = box.clickedButton()
        return "keep" if keep is not None and b is keep else "code" if b is code else "cancel"

    def ask_trial(self, chk) -> str:
        """Free trial and the list has more pages than what is left: say so, OK reads only what fits. keep | code |
        cancel. Owner 2026-11-22: every page read counts 1 (a PDF of 10 invoices = 10 pages)."""
        left, n, w = chk["left"], chk["n"], self.words()
        kept, cut = self.plan_keep(left)
        box = QMessageBox(self)
        box.setWindowTitle("Essai gratuit")
        box.setIcon(QMessageBox.Information)
        head = (f"Essai gratuit : il vous reste {left} page{'s' if left > 1 else ''} "
                f"gratuite{'s' if left > 1 else ''} (chaque page lue compte 1).\n\n"
                f"Votre choix fait {n} pages.")
        if cut:
            what = f"FormScan va lire seulement les {left} première{'s' if left > 1 else ''} page{'s' if left > 1 else ''}."
        elif kept:
            k = len(kept)
            pg = sum(len(pages_of(j)) for j in kept)
            what = f"FormScan va lire seulement {w.first(k)} {w.many if k > 1 else w.one} ({pg} page{'s' if pg > 1 else ''})."
        else:
            what = f"Il ne reste pas assez de pages gratuites pour lire {w.un} de {self.doc_pages} pages."
        box.setText(f"{head} {what}\n\n"
                    f"Pour lire tout le dossier, entrez un code de licence : {SUPPORT_PHONE} (WhatsApp ou appel).")
        ok = box.addButton("OK", QMessageBox.AcceptRole) if kept else None
        code = box.addButton("Entrer un code", QMessageBox.ActionRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.setDefaultButton(ok or code)
        box.exec()
        b = box.clickedButton()
        return "keep" if ok is not None and b is ok else "code" if b is code else "cancel"

    def job_pages(self) -> int:
        """Pages of the documents in the list (what the free trial counts)."""
        return sum(len(pages_of(j)) for j in self.jobs)

    def plan_keep(self, k: int):
        """(documents kept, cut) for k free pages: the first documents that fit whole. Lecture rapide (one document of
        many pages) keeps its first k pages (cut=True). An invoice of several pages is never cut in two."""
        kept, n = [], 0
        for j in self.jobs:
            p = len(pages_of(j))
            if n + p > k:
                break
            kept.append(j)
            n += p
        if not kept and self.jobs and k > 0 and getattr(self, "rapid", False):
            return [job_of(pages_of(self.jobs[0])[:k])], True
        return kept, False

    def keep_pages(self, k: int):
        """Keep what fits in k free pages (plan_keep)."""
        kept, cut = self.plan_keep(k)
        if cut:
            pages = pages_of(kept[0])
            if hasattr(self, "rapid_pages"):
                self.rapid_pages(pages)
            else:
                self.jobs, self.pool = kept, pages
                self.fill_file_list()
            return
        self.keep_first(len(kept))

    def ask_short_docs(self, bad) -> str:
        """Some documents do not have the number of pages of the model: read | drop | cancel."""
        w = self.words()
        lines = []
        for i in bad[:8]:
            k = len(pages_of(self.jobs[i]))
            lines.append(f"• {w.cap} {i + 1} : {k} page{'s' if k > 1 else ''} ({short_pages(pages_of(self.jobs[i]), 3)})")
        more = f"\n… et {len(bad) - 8} autre(s)" if len(bad) > 8 else ""
        box = QMessageBox(self)
        box.setWindowTitle("Pages manquantes")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"{w.up(w.un)} de ce modèle a {self.doc_pages} pages, mais "
                    + (f"{len(bad)} {w.many} n'ont" if len(bad) > 1 else f"{w.un} n'a")
                    + f" pas {self.doc_pages} pages :\n\n" + "\n".join(lines) + more
                    + "\n\nCela arrive quand une page manque ou qu'une image n'est pas à sa place : vérifiez l'ordre des fichiers.")
        read = box.addButton("Lire quand même", QMessageBox.AcceptRole)
        drop = box.addButton(f"Retirer {('ces ' + w.many) if len(bad) > 1 else w.ce}", QMessageBox.DestructiveRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec()
        b = box.clickedButton()
        return "read" if b is read else "drop" if b is drop else "cancel"

    def page_templates(self):
        """Signatures of the model's pages: saved with the model, else the first document the user checked,
        else the model's example (page 1 only). [] when nothing is known."""
        m = self.model or {}
        if m.get("page_sigs"):
            import numpy as np

            return [np.asarray(s, np.float32) for s in m["page_sigs"]]
        if self.first_doc:
            return [page_order.page_sig(*x) for x in self.first_doc]
        if m.get("_dir") and m.get("example") and Path(m["_dir"], m["example"]).exists():
            return [page_order.page_sig(Path(m["_dir"], m["example"]))]
        return []

    def fit_pages(self) -> bool:
        """Documents of several pages: cut the pages into documents with every clue (file names, the look of each
        page: a page 1 starts a document). The documents whose pages are not right are read LAST and wait for the
        user's answer (ask_order); the reading of the others does not wait."""
        self.order_problems, self.order_answer, self.job_rank = {}, None, {}
        self.worker.held, _ = set(), self.worker.gate.set()
        if self.doc_pages <= 1:
            return True
        first = [tuple(x) for x in self.first_doc] if self.first_doc else []
        rest = [x for x in self.pool if x not in first]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            templates, sigs = self.page_templates(), {}
            if templates:
                for k, x in enumerate(rest):
                    try:
                        sigs[x] = page_order.page_sig(*x)
                    except Exception:  # an unreadable file: no clue from its look
                        sigs = {}
                        break
                    if k % 25 == 0:
                        QApplication.processEvents()
            docs, probs = page_order.plan(rest, self.doc_pages, self.file_count, sigs or None, templates or None)
        finally:
            QApplication.restoreOverrideCursor()
        off = 1 if first else 0
        self.jobs = ([job_of(first)] if first else []) + [job_of(d) for d in docs]
        self.order_problems = {self.jobs[i + off]: page_order.describe(docs[i], p, self.doc_pages) for i, p in probs.items()}
        if self.order_problems:
            self.job_rank = {j: k for k, j in enumerate(self.jobs)}
            bad = [j for j in self.jobs if j in self.order_problems]
            self.jobs = [j for j in self.jobs if j not in self.order_problems] + bad
            self.worker.held = set(bad)
            self.worker.gate.clear()
        self.fill_file_list()
        return bool(self.jobs)

    # ---------------- pages not in their place: ask, without stopping the reading
    def ask_order(self):
        """Say which documents have a page problem. The reading goes on with the others; these wait for
        "Corriger et continuer" or "Arrêter". No answer in 15 minutes: FormScan corrects and continues."""
        probs = [(j, t) for j, t in self.order_problems.items() if j in self.jobs]
        if not probs or self.order_answer or self.order_box is not None:
            return
        w = self.words()
        self.close_order_box()
        box = QDialog(self)
        box.setWindowTitle("Pages mal rangées")
        box.setMinimumWidth(720)
        v = QVBoxLayout(box)
        v.setContentsMargins(28, 24, 28, 22)
        v.setSpacing(12)
        k = len(probs)
        v.addWidget(label(f"{k} {w.one if k == 1 else w.many} {'a' if k == 1 else 'ont'} des pages mal rangées", "h1", wrap=True))
        lines = "".join(f"• {t}<br>" for _, t in probs[:10]) + (f"… et {k - 10} autre(s)<br>" if k > 10 else "")
        v.addWidget(label(f"{w.up(w.un)} de ce modèle a {self.doc_pages} pages. FormScan a vérifié l'ordre des pages :<br><br>"
                          f"{lines}<br>FormScan lit d'abord les autres {w.many}, la lecture ne s'arrête pas. "
                          f"Pour {'celle-ci' if k == 1 and w.fem else 'celui-ci' if k == 1 else 'celles-ci' if w.fem else 'ceux-ci'} :<br>"
                          f"• <b>Corriger et continuer</b> : FormScan lit les pages comme il les a regroupées (pages "
                          f"remises dans l'ordre, {w.one} incomplet{w.e} lu{w.e} quand même et marqué{w.e} en jaune).<br>"
                          f"• <b>Arrêter</b> : la lecture s'arrête, vous gardez ce qui est déjà lu, puis vous rangez les "
                          f"fichiers et vous relancez seulement {'celle-ci' if k == 1 and w.fem else 'celui-ci' if k == 1 else 'ces ' + w.many}.",
                          wrap=True))
        self.order_left = int(os.environ.get("SCAN_ORDER_WAIT", 15 * 60))
        self.order_count = label("", "note", wrap=True)
        v.addWidget(self.order_count)
        b = QHBoxLayout()
        b.addStretch(1)
        stop = QPushButton("Arrêter")
        stop.clicked.connect(lambda: self.answer_order("stop"))
        fix = QPushButton("Corriger et continuer", objectName="primary")
        fix.clicked.connect(lambda: self.answer_order("fix"))
        b.addWidget(stop)
        b.addWidget(fix)
        v.addLayout(b)
        box.rejected.connect(lambda: self.answer_order("fix"))  # closed with the X: same as no answer
        self.order_timer = QTimer(box)
        self.order_timer.timeout.connect(self.tick_order)
        self.order_timer.start(1000)
        self.order_box = box
        self.tick_order(first=True)
        box.setModal(False)
        box.show()
        box.raise_()

    def tick_order(self, first=False):
        if not first:
            self.order_left -= 1
        if self.order_left <= 0:
            self.answer_order("timeout")
            return
        m, s = divmod(self.order_left, 60)
        self.order_count.setText(f"Sans réponse dans {m:d} min {s:02d} s, FormScan corrige tout seul et continue. "
                                 "À la fin, il vous dira toutes les pages qui manquent ou qui étaient mal rangées.")

    def answer_order(self, how):
        if self.order_answer:
            return
        self.order_answer = how
        self.close_order_box()
        if how == "stop":
            if self.reading:
                self.worker.stop = True
                self.stop_btn.setEnabled(False)
                self.stop_btn.setText(f"Arrêt après {self.words().ce}…")
            else:  # not reading yet (automatic mode, first document): these documents will not be read
                self.jobs = [j for j in self.jobs if j not in self.order_problems]
                self.fill_file_list()
        self.worker.gate.set()

    def close_order_box(self):
        box, self.order_box = self.order_box, None
        if box is not None:
            self.order_timer.stop()
            try:
                box.rejected.disconnect()
            except (RuntimeError, TypeError):
                pass
            box.close()
            box.deleteLater()

    def on_waiting(self):
        """Every other document is read: only the ones with a page problem are left, they wait for the answer."""
        w = self.words()
        self.read_now.setText(f"En attente de votre réponse sur les pages mal rangées ({len(self.worker.held)} {w.one if len(self.worker.held) == 1 else w.many})")
        if self.order_box is not None:
            self.order_box.raise_()

    def page_flag(self, job, inv):
        if job in self.order_problems and "error" not in inv:
            inv.setdefault("flags", {})["header._pages"] = "Pages : " + self.order_problems[job].split(" : ", 1)[-1] + "."

    def order_report(self):
        """At the end: every document with a page problem, and what was done."""
        if not self.order_problems:
            return []
        read = {j for j, r in zip(self.jobs, self.results) if r}
        out = []
        for j, t in self.order_problems.items():
            how = ("lu" if j in read else "pas lu")
            if j in read:
                how = "corrigé et lu" if self.order_answer in ("fix", "timeout") else "lu"
            out.append(f"{t}  —  {how}")
        return out

    def show_order_report(self, report):
        w = self.words()
        why = {"timeout": "Vous n'avez pas répondu en 15 minutes : FormScan a corrigé tout seul.",
               "fix": "Vous avez choisi « Corriger et continuer ».",
               "stop": f"Vous avez arrêté : rangez ces fichiers puis relancez seulement {'ce' if w.kind == 'form' else 'ces'} {w.many}."}
        box = QMessageBox(self)
        box.setWindowTitle("Pages mal rangées")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"{len(report)} {w.one if len(report) == 1 else w.many} avec des pages qui manquent ou mal rangées :\n\n"
                    + "\n".join("• " + r for r in report[:15]) + (f"\n… et {len(report) - 15} autre(s)" if len(report) > 15 else "")
                    + "\n\n" + why.get(self.order_answer or "", "")
                    + f"\nCes {w.many} sont marqué{w.e}s en jaune dans la liste.")
        box.setDetailedText("\n".join(report))
        box.layout().setColumnMinimumWidth(2, 640)  # a wide message: the box must grow with its text (a QLabel min-width is ignored)
        box.setModal(False)
        box.show()
        self.order_report_box = box

    def keep_first(self, k: int):
        """Keep only the first k documents of the list."""
        if self.doc_pages > 1:
            self.jobs = self.jobs[:k]
            self.pool = [x for j in self.jobs for x in pages_of(j)]
            self.fill_file_list()
            return
        kept = set(self.jobs[:k])
        self.jobs = self.jobs[:k]
        for i in range(self.file_list.count() - 1, -1, -1):
            if tuple(self.file_list.item(i).data(Qt.UserRole)) not in kept:
                self.file_list.takeItem(i)
        self.update_count()

    def fit_batch(self) -> bool:
        """True when the reading may start: the licence covers every document of the list (or the user kept fewer)."""
        if not self.fit_pages():
            return False
        for _ in range(5):
            chk = self.lic.check_batch(self.job_pages())  # pages: the free trial counts every page (2026-11-22)
            if chk["ok"]:
                return True
            if not self.lic.status()["can_read"]:
                self.show_license()
                continue
            trial = self.lic.status()["mode"] == "trial"
            choice = self.ask_trial(chk) if trial else self.ask_batch(chk)
            if choice == "keep":
                self.keep_pages(chk["left"])
                return bool(self.jobs)
            if choice != "code":
                return False
            self.show_license()
        return False

    def closeEvent(self, e):
        if self.reading and QMessageBox.question(
                self, "Quitter", "Une lecture est en cours. Quitter quand même ? Les pages déjà lues seront perdues.") != QMessageBox.Yes:
            e.ignore()
            return
        self.save_window()
        self.worker.stop = True
        if self.worker.reader:
            self.worker.reader.close()
        self.thread.quit()
        self.thread.wait(2000)
        import shutil

        shutil.rmtree(TMP, ignore_errors=True)
        super().closeEvent(e)


def apply_theme(app):
    app.setStyle("Fusion")  # same look on Windows 10 and 11, light even when Windows is in dark mode
    pal = app.palette()
    for role, color in ((QPalette.Window, "#f3f7fc"), (QPalette.WindowText, "#10243a"), (QPalette.Base, "#ffffff"),
                        (QPalette.AlternateBase, "#f3f7fc"), (QPalette.Text, "#10243a"), (QPalette.Button, "#ffffff"),
                        (QPalette.ButtonText, "#10243a"), (QPalette.Highlight, "#1b5fd1"), (QPalette.HighlightedText, "#ffffff"),
                        (QPalette.ToolTipBase, "#ffffff"), (QPalette.ToolTipText, "#10243a"), (QPalette.PlaceholderText, "#8aa0b8")):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(QSS)


class OptimiseDialog(QDialog):
    """First open (owner 2026-11-22): « Optimisation » with a bar to 100 % and the time left, while optimise.py
    measures where the engine reads faster. The words graphics card / processor are never shown. A laptop on its
    battery is first asked to plug its charger (Windows slows a PC on battery: the measure would be wrong)."""

    def __init__(self, todo, parent=None, optimiser=None):
        super().__init__(parent)
        import optimise

        self.optimise = optimise
        self.todo = todo
        self.opt = optimiser
        self.setWindowTitle("FormScan")
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(720)
        v = QVBoxLayout(self)
        v.setContentsMargins(36, 30, 36, 28)
        v.setSpacing(14)
        self.title = label("Optimisation de FormScan", "h1", wrap=True)
        self.title.setStyleSheet("font-size:26px;font-weight:800;color:#0b3d5c")
        v.addWidget(self.title)
        self.stack = QStackedWidget()
        v.addWidget(self.stack)

        # page 0: plug the charger
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        l0.setContentsMargins(0, 0, 0, 0)
        l0.setSpacing(14)
        self.plug = label("🔌  <b>Branchez le chargeur de votre ordinateur portable</b><br><br>"
                          "Votre ordinateur fonctionne sur batterie. Sur batterie, Windows le ralentit et "
                          "l'optimisation serait moins juste.<br>Elle démarre toute seule dès que le chargeur est branché.",
                          wrap=True)
        self.plug.setObjectName("warn")
        l0.addWidget(self.plug)
        row = QHBoxLayout()
        row.addStretch(1)
        self.no_charger = QPushButton("Continuer sans chargeur")
        self.no_charger.clicked.connect(lambda: self.begin("batterie"))
        row.addWidget(self.no_charger)
        l0.addLayout(row)
        self.stack.addWidget(p0)

        # page 1: the bar
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(12)
        self.text = label("FormScan s'adapte à votre ordinateur pour lire vos documents le plus vite possible.", wrap=True)
        self.text.setStyleSheet("font-size:17px;color:#2c4a6b")
        l1.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFormat("%p %")
        self.bar.setMinimumHeight(34)
        l1.addWidget(self.bar)
        self.left = label("Fin estimée : calcul…", wrap=True)
        self.left.setStyleSheet("font-size:17px;font-weight:700;color:#0b3d5c")
        l1.addWidget(self.left)
        self.once = label("Cette étape se fait une seule fois, à la première ouverture de FormScan. "
                          "Merci de patienter et de ne pas fermer cette fenêtre.", "note", wrap=True)
        l1.addWidget(self.once)
        self.stack.addWidget(p1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.last_left = 0.0
        self.shown_left = None
        if optimise.on_battery():
            self.stack.setCurrentIndex(0)
            self.timer.start(1000)
        else:
            self.begin("secteur" if self._has_battery() else "")

    @staticmethod
    def _has_battery():
        try:
            import psutil

            return bool(psutil.sensors_battery())
        except Exception:
            return False

    def begin(self, power):
        self.todo["battery"] = power
        self.stack.setCurrentIndex(1)
        if self.opt is None:
            self.opt = self.optimise.Optimiser(self.todo)
        self.opt.todo["battery"] = power
        self.opt.start()
        self.timer.start(250)
        self.tick()

    def tick(self):
        if self.stack.currentIndex() == 0:  # waiting for the charger
            if not self.optimise.on_battery():
                self.begin("secteur")
            return
        pct, left = self.opt.progress()
        self.bar.setValue(int(pct))
        now = time.monotonic()
        if self.shown_left is None or now - self.last_left >= 1.0:  # the time left changes once a second, not jumpy
            import datetime

            self.last_left, self.shown_left = now, left
            end = (datetime.datetime.now() + datetime.timedelta(seconds=left)).strftime("%H:%M")
            self.left.setText(f"Fin estimée : {self.optimise.nice_left(left)} (vers {end})")
        if self.opt.done:
            self.timer.stop()
            self.bar.setValue(100)
            self.left.setText("✔  Optimisation terminée")
            self.once.setText("FormScan est prêt.")
            QTimer.singleShot(900, self.accept)

    def closeEvent(self, e):
        if self.opt is not None and not self.opt.done:  # closed: nothing saved, done again at the next open
            self.opt.stop = True
            if self.opt.thread:
                self.opt.thread.join(20)
        self.timer.stop()
        super().closeEvent(e)

    def reject(self):  # Esc or the window's X
        if self.opt is not None and not self.opt.done:
            self.opt.stop = True
            if self.opt.thread:
                self.opt.thread.join(20)
        self.timer.stop()
        super().reject()


def optimise_first_open():
    """First open on this PC: the engine speed test (optimise.py). Nothing to do -> returns at once, no window."""
    if os.environ.get("SCAN_SHOT") or os.environ.get("SCAN_NO_OPTIM"):
        return None
    try:
        import hardware
        import optimise

        todo = optimise.what_to_do()
        if todo is None:
            return None
        if not todo["cards"]:  # no graphics card able to run the model: the processor, nothing to measure
            optimise.save_cpu_only(todo)
            return "cpu"
        need = hardware.ENGINE_GB.get(todo["variant"], (4.1, 3.6))[0]
        if hardware.free_gb() < need:  # the test starts the engine: not now, at the next open
            log.info("optimisation remise : %.1f Go libres, %.1f Go demandés", hardware.free_gb(), need)
            return "later"
        d = OptimiseDialog(todo)
        d.exec()
        return "done" if d.opt and d.opt.result else "later"
    except Exception as e:  # never stops FormScan from opening
        log.warning("optimisation : %s", e)
        return "error"


def check_pc_or_quit():
    """At launch: a PC with less than 5.5 Go of memory installed cannot run the reading model (it takes about 4 Go).
    Say it plainly, show what the PC has, one button: Quitter. Returns only when the PC is good enough."""
    import hardware

    if hardware.enough_ram():
        return
    total = hardware.installed_gb()
    log.warning("PC trop petit : %.1f Go de RAM", total)
    d = QDialog()
    d.setWindowTitle("FormScan")
    d.setWindowIcon(app_icon())
    d.setMinimumWidth(760)
    v = QVBoxLayout(d)
    v.setContentsMargins(32, 28, 32, 24)
    v.setSpacing(14)
    v.addWidget(label("FormScan ne peut pas fonctionner sur ce PC", "h1", wrap=True))
    need = hardware.advised_ram_txt()
    v.addWidget(label(f"FormScan a besoin d'au moins <b>{need} de mémoire (RAM)</b> pour lire les documents. "
                      f"Ce PC a <b>{total:.1f} Go</b> : la lecture ne peut pas démarrer.<br><br>"
                      f"Utilisez un PC avec {need} de mémoire ou plus, ou ajoutez de la mémoire à ce PC.",
                      wrap=True))
    box = QFrame()
    box.setStyleSheet("QFrame{background:#f4f7fb;border:1px solid #c9d7e6;border-radius:12px}"
                      "QLabel{border:none;background:transparent}")
    grid = QGridLayout(box)
    grid.setContentsMargins(18, 14, 18, 14)
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(8)
    grid.addWidget(label("<b>Ce PC</b>", wrap=True), 0, 0, 1, 2)
    for i, (k, val) in enumerate(hardware.pc_specs(), 1):
        a = label(k)
        a.setStyleSheet("color:#4a5568;font-weight:600")
        b = label(val, wrap=True)
        if i == 1:  # the memory: what is missing
            b.setStyleSheet("color:#b00020;font-weight:700")
        b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        grid.addWidget(a, i, 0, Qt.AlignTop)
        grid.addWidget(b, i, 1)
    grid.setColumnStretch(1, 1)
    v.addWidget(box)
    row = QHBoxLayout()
    row.addStretch(1)
    quit_btn = QPushButton("Quitter", objectName="primary")
    quit_btn.clicked.connect(d.reject)
    row.addWidget(quit_btn)
    v.addLayout(row)
    d.exec()
    sys.exit(0)


def offer_shortcut(w):
    """First start of the packaged app: offer a desktop shortcut (asked once)."""
    (DATA / "raccourci.ok").write_text("1")
    if QMessageBox.question(w, "FormScan", "Créer un raccourci FormScan sur le Bureau ?") != QMessageBox.Yes:
        return
    make_shortcut()


def make_shortcut() -> Path | None:
    """FormScan.lnk on the Desktop (also a Desktop moved to OneDrive), made by Qt itself: no hidden PowerShell (an
    antivirus finds that suspicious, and companies often block PowerShell). The icon is the exe's own icon."""
    from PySide6.QtCore import QFile, QStandardPaths

    # the portable single exe (tools/portable) starts us with its own path: the shortcut points to that one file
    exe = os.environ.get("FORMSCAN_LAUNCHER") or sys.executable
    desk = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation) or str(Path.home() / "Desktop")
    lnk = Path(desk) / "FormScan.lnk"
    try:
        lnk.unlink(missing_ok=True)  # QFile.link does not replace an old one
        if QFile.link(exe, str(lnk)):
            return lnk
        log.warning("shortcut: not created in %s", desk)
    except Exception as e:
        log.warning("shortcut: %s", e)
    return None


def selftest(out: Path):
    """FormScan.exe --selftest <folder>: read every layout's example with the packaged engine, save the 3 formats,
    write selftest.json. Used to check a package on a clean PC. Counts no licence pages."""
    import json

    from engine import LlamaReader

    out.mkdir(parents=True, exist_ok=True)
    report = {"version": VERSION, "ok": False, "models": {}}
    try:
        models = invoice.load_models(Path(os.environ.get("SCAN_FORM_DIR", HERE / "form")) / "modeles")
        r = LlamaReader("qwen35")
        report["engine_load_s"] = round(r.load_seconds, 1)
        for m in models:
            inv = invoice.read_invoice(r, invoice.open_pages(m["_dir"] / m["example"])[0], m)
            inv.pop("page_image")
            inv.update(file=m["example"], page=1)
            for k, (fn, ext, _) in export.SAVERS.items():
                fn([inv], m, str(out / f"{m['id']}{ext}"))
            report["models"][m["id"]] = {"seconds": round(inv["seconds"], 1), "flags": inv["flags"],
                                         "header": inv["header"], "lines": len(inv["lines"]), "totals": inv["totals"]}
        r.close()
        report["ok"] = bool(models) and all(not v["flags"] for v in report["models"].values())
    except Exception as e:
        import traceback

        report["error"] = traceback.format_exc()
        log.error(report["error"])
    (out / "selftest.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if report["ok"] else 1


def set_taskbar_id():
    """Windows groups a window under the program that started it: python.exe shows the Python icon in the taskbar.
    Our own id makes Windows use the FormScan window icon."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FormScan.Lecture.1")
        except Exception:  # noqa: BLE001 (only the icon)
            pass


def app_icon() -> QIcon:
    for name in ("formscan.ico", "logo.png"):
        p = RES / name
        if p.exists():
            return QIcon(str(p))
    return QIcon()


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATA / "formscan.log", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    if sys.stdout is None:  # windowed exe: no console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication(sys.argv)  # noqa: F841 (Qt PDF writer needs it)
        sys.exit(selftest(Path(sys.argv[2])))
    set_taskbar_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("FormScan")
    app.setWindowIcon(app_icon())
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    QLocale.setDefault(QLocale(QLocale.French, QLocale.France))
    tr = QTranslator(app)  # French standard buttons (Oui / Non / Annuler) and file dialogs
    if tr.load("qtbase_fr", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    apply_theme(app)
    app.setStyleSheet(QSS)
    app.setFont(QFont("Segoe UI", 12))

    def crash(kind, value, tb):  # never a silent crash: log it and tell the user
        import traceback

        log.error("".join(traceback.format_exception(kind, value, tb)))
        QMessageBox.critical(None, "FormScan", f"Une erreur inattendue s'est produite :\n{value}\n\n"
                             f"Détails enregistrés dans :\n{DATA / 'formscan.log'}")
    sys.excepthook = crash
    log.info("start FormScan %s", VERSION)
    check_pc_or_quit()  # less than 5.5 Go of memory installed: say it, show the PC, Quitter
    optimise_first_open()  # first open on this PC: « Optimisation » (graphics card or processor, the faster one)
    w = Window()
    scr = app.primaryScreen().availableGeometry()
    if w.show_saved():  # the size, place and full screen the user left last time
        pass
    elif scr.height() < 950 or scr.width() < 1400:
        w.showMaximized()
    else:
        w.show()
    w.touch_license()  # the date is saved at every start (and every 10 min below), the days of use counted
    QTimer.singleShot(500, w.lock_if_needed)  # the trial or the licence is over: locked at once
    lock_timer = QTimer(w)  # ... or when it ends while FormScan stays open (the end date passes at midnight)
    lock_timer.timeout.connect(lambda: (w.touch_license(), w.lock_if_needed()))
    lock_timer.start(10 * 60 * 1000)
    if getattr(sys, "frozen", False) and not (DATA / "raccourci.ok").exists() and w.lic.status()["can_read"]:
        QTimer.singleShot(1200, lambda: offer_shortcut(w))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
