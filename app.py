"""Small test window: open a form photo, read it on the CPU, see the fields, save to Excel."""
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import license as licensing

HERE = Path(__file__).parent


class Worker(QObject):
    loaded = Signal(float)
    done = Signal(dict, float)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.reader = None

    def load(self):
        try:
            from engine import make_reader
            self.reader = make_reader()
            self.loaded.emit(self.reader.load_seconds)
        except Exception as e:  # shown in the window
            self.failed.emit(str(e))

    def read(self, path: str, mode: str, template: dict):
        try:
            img = Image.open(path)
            t = time.perf_counter()
            res = self.reader.read_fields(img, template) if mode == "fields" else self.reader.read_page(img, template)
            self.done.emit(res, time.perf_counter() - t)
        except Exception as e:
            self.failed.emit(str(e))


class ActivationDialog(QDialog):
    """Shown when the free pages or the license are over: the PC code to send us, and the key to paste."""

    def __init__(self, lic, parent=None):
        super().__init__(parent)
        self.lic = lic
        self.setWindowTitle("Licence")
        self.setMinimumWidth(560)
        s = lic.status()
        v = QVBoxLayout(self)
        msg = QLabel(s["message"])
        msg.setWordWrap(True)
        msg.setStyleSheet("font-weight:bold")
        v.addWidget(msg)
        v.addWidget(QLabel("1. Envoyez-nous le code de ce PC :"))
        row = QHBoxLayout()
        code = QLineEdit(s["device"])
        code.setReadOnly(True)
        code.setStyleSheet("font:bold 16px Consolas")
        copy = QPushButton("Copier")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(s["device"]))
        row.addWidget(code)
        row.addWidget(copy)
        v.addLayout(row)
        v.addWidget(QLabel("2. Collez ici le code de licence reçu :"))
        self.key = QPlainTextEdit()
        self.key.setFixedHeight(80)
        v.addWidget(self.key)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        v.addWidget(self.result)
        buttons = QHBoxLayout()
        ok = QPushButton("Activer")
        ok.clicked.connect(self.activate)
        close = QPushButton("Fermer")
        close.clicked.connect(self.reject)
        buttons.addWidget(ok)
        buttons.addWidget(close)
        v.addLayout(buttons)

    def activate(self):
        good, msg = self.lic.activate(self.key.toPlainText().strip())
        self.result.setText(msg)
        self.result.setStyleSheet("color:#0a7a0a" if good else "color:#b00020")
        if good:
            self.accept()


class Window(QMainWindow):
    ask_load = Signal()
    ask_read = Signal(str, str, dict)

    def __init__(self):
        super().__init__()
        self.lic = licensing.License()
        c = self.lic.customer
        self.setWindowTitle(f"{c.get('product', 'ScanForm')} — {c.get('name', '')} (local, sans Internet)")
        self.resize(1250, 820)
        # SCAN_FORM_DIR = a customer's form folder: template.json (+ blank.png to align photos on it)
        self.form_dir = Path(os.environ.get("SCAN_FORM_DIR", HERE / "form" if (HERE / "form").exists() else HERE))
        self.template = json.loads((self.form_dir / "template.json").read_text(encoding="utf-8"))
        self.template["_dir"] = self.form_dir
        if (self.form_dir / "blank.png").exists():
            self.template["blank"] = "blank.png"
        truth_file = self.form_dir / "truth.json"
        self.truth_all = json.loads(truth_file.read_text(encoding="utf-8")) if truth_file.exists() else {}
        self.truth = self.truth_all
        self.path = None
        self.result = {}

        self.preview = QLabel("Aucune photo")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumWidth(480)
        self.preview.setStyleSheet("background:#222;color:#aaa")

        self.open_btn = QPushButton("Ouvrir une photo…")
        self.mode = QComboBox()
        self.mode.addItem("Champ par champ (modèle)", "fields")
        self.mode.addItem("Page entière", "page")
        self.read_btn = QPushButton("Lire")
        self.save_btn = QPushButton("Enregistrer en Excel…")
        self.read_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.status = QLabel("Chargement du modèle…")
        self.lic_label = QLabel("")
        self.lic_btn = QPushButton("Licence…")
        self.lic_btn.clicked.connect(self.show_license)

        self.table = QTableWidget(len(self.template["fields"]), 3)
        self.table.setHorizontalHeaderLabels(["Champ", "Lu par le modèle (modifiable)", "Attendu"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 170)
        self.table.setColumnWidth(1, 330)
        for row, (key, f) in enumerate(self.template["fields"].items()):
            item = QTableWidgetItem(f["label"])
            item.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 0, item)
            self.table.setItem(row, 1, QTableWidgetItem(""))
            exp = QTableWidgetItem(self.truth.get(key, ""))
            exp.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 2, exp)

        bar = QHBoxLayout()
        for w in (self.open_btn, self.mode, self.read_btn, self.save_btn):
            bar.addWidget(w)
        lic_row = QHBoxLayout()
        lic_row.addWidget(self.lic_label, 1)
        lic_row.addWidget(self.lic_btn)
        right = QVBoxLayout()
        right.addLayout(bar)
        right.addWidget(self.table)
        right.addWidget(self.status)
        right.addLayout(lic_row)
        self.refresh_license()
        root = QHBoxLayout()
        root.addWidget(self.preview, 1)
        rw = QWidget()
        rw.setLayout(right)
        root.addWidget(rw, 1)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.ask_load.connect(self.worker.load)
        self.ask_read.connect(self.worker.read)
        self.worker.loaded.connect(self.on_loaded)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(lambda m: self.status.setText("Erreur : " + m))
        self.thread.start()
        self.ask_load.emit()

        self.open_btn.clicked.connect(self.open_photo)
        self.read_btn.clicked.connect(self.start_read)
        self.save_btn.clicked.connect(self.save_excel)
        start = self.form_dir / os.environ.get("SCAN_PHOTO", "form_photo.jpg")
        if start.exists():
            self.set_photo(str(start))

    def set_photo(self, path):
        self.path = path
        # a test folder may hold the answers of several photos: {"form_0.jpg": {...}, ...}
        per_photo = self.truth_all.get(Path(path).name)
        self.truth = per_photo if isinstance(per_photo, dict) else (
            {} if any(isinstance(v, dict) for v in self.truth_all.values()) else self.truth_all)
        for row, key in enumerate(self.template["fields"]):
            if self.table.item(row, 2):
                self.table.item(row, 2).setText(self.truth.get(key, ""))
        pm = QPixmap(path)
        self.preview.setPixmap(pm.scaled(560, 780, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def open_photo(self):
        p, _ = QFileDialog.getOpenFileName(self, "Photo du formulaire", str(HERE), "Images (*.jpg *.jpeg *.png)")
        if p:
            self.set_photo(p)

    def on_loaded(self, secs):
        self.status.setText(f"Modèle prêt ({secs:.0f} s). Tout se passe sur ce PC, sans Internet.")
        self.read_btn.setEnabled(True)

    def refresh_license(self):
        s = self.lic.status()
        self.lic_label.setText(s["message"])
        self.lic_label.setStyleSheet("color:#0a7a0a" if s["can_read"] else "color:#b00020;font-weight:bold")
        return s

    def show_license(self):
        ActivationDialog(self.lic, self).exec()
        self.refresh_license()

    def start_read(self):
        if not self.path:
            return
        if not self.refresh_license()["can_read"]:  # trial over or license over: the app stops and asks for the key
            self.show_license()
            if not self.lic.status()["can_read"]:
                return
        self.read_btn.setEnabled(False)
        self.status.setText("Lecture en cours sur le CPU…")
        self.ask_read.emit(self.path, self.mode.currentData(), self.template)

    def on_done(self, res, secs):
        self.lic.consume(1)  # one page read = one page counted
        self.refresh_license()
        self.result = res
        good = 0
        for row, key in enumerate(self.template["fields"]):
            item = QTableWidgetItem(res.get(key, ""))
            exp = self.truth.get(key)
            if exp is not None:
                ok = res.get(key, "").replace(" ", "") == exp.replace(" ", "")
                good += ok
                item.setBackground(QColor("#d8f5d8" if ok else "#ffd9d9"))
                item.setForeground(QColor("#111"))
            self.table.setItem(row, 1, item)
        extra = f" — {good}/{len(self.truth)} exacts" if self.truth else ""
        self.status.setText(f"Lu en {secs:.1f} s{extra}. Corrigez les cases rouges puis enregistrez.")
        self.read_btn.setEnabled(True)
        self.save_btn.setEnabled(True)

    def save_excel(self):
        from openpyxl import Workbook, load_workbook

        p, _ = QFileDialog.getSaveFileName(self, "Fichier Excel", str(HERE / "formulaires.xlsx"), "Excel (*.xlsx)")
        if not p:
            return
        keys = list(self.template["fields"])
        if Path(p).exists():
            wb = load_workbook(p)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.append([self.template["fields"][k]["label"] for k in keys])
        ws.append([self.table.item(r, 1).text() for r in range(len(keys))])
        wb.save(p)
        self.status.setText(f"Ajouté comme nouvelle ligne dans {Path(p).name}")

    def closeEvent(self, e):
        if hasattr(self.worker.reader, "close"):
            self.worker.reader.close()  # stop llama-server with the window
        self.thread.quit()
        self.thread.wait(2000)
        super().closeEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Window()
    w.show()
    sys.exit(app.exec())
