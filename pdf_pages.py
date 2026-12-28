"""Render PDF pages to images with Qt's own PDF module (no extra package): pdf_pages(path, dpi) -> [PIL images]."""
from pathlib import Path

from PIL import Image


def pdf_pages(path, dpi=200, only=None):
    """only: page indexes to render (None = every page); the list keeps the PDF order of those pages."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QGuiApplication, QImage
    from PySide6.QtPdf import QPdfDocument

    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 (Qt needs an app object)
    doc = QPdfDocument()
    doc.load(str(path))
    out = []
    for i in range(doc.pageCount()):
        if only is not None and i not in only:
            continue
        pt = doc.pagePointSize(i)
        size = QSize(int(pt.width() * dpi / 72), int(pt.height() * dpi / 72))
        img = doc.render(i, size).convertToFormat(QImage.Format_RGBA8888)
        rgba = Image.frombuffer("RGBA", (img.width(), img.height()), bytes(img.constBits()), "raw", "RGBA",
                                img.bytesPerLine(), 1).copy()
        page = Image.new("RGB", rgba.size, "white")  # a PDF page without a background is transparent: put it on white
        page.paste(rgba, mask=rgba.split()[3])
        out.append(page)
    doc.close()
    return out


if __name__ == "__main__":
    import sys

    for p in sys.argv[2:]:
        for i, im in enumerate(pdf_pages(p)):
            o = Path(sys.argv[1]) / f"{Path(p).stem}_{i + 1}.png"
            im.save(o)
            print(o, im.size)
