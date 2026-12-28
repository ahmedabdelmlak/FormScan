"""Open the window, read the test photo once, save a picture of the window."""
import sys

from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtWidgets import QApplication

from app import HERE, Window

app = QApplication(sys.argv)
w = Window()
w.show()


def wait_ready():
    # The model may already be loaded (llama.cpp starts in ~2 s): poll the Lire button.
    if w.read_btn.isEnabled():
        w.start_read()
    else:
        QTimer.singleShot(200, wait_ready)


class Main(QObject):
    """Lives in the GUI thread, so the slot runs there (a bare function would run in the worker thread)."""

    @Slot(dict, float)
    def finished(self, *_):
        QTimer.singleShot(500, lambda: (w.grab().save(str(HERE / "window.png")), w.close(), app.quit()))


main = Main()
w.worker.done.connect(main.finished)
w.worker.failed.connect(lambda m: (print("ERROR", m), app.quit()))
QTimer.singleShot(200, wait_ready)
app.exec()
