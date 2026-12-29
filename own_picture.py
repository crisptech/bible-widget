"""Your own picture behind the verse: a copy of the one you chose, made small enough for a card. The
original is only read, once."""

import os
import logging
from PySide6.QtCore import QBuffer, QIODevice, QRect, QSize, Qt
from PySide6.QtGui import QColorSpace, QImage, QImageReader, QPainter
from paths import data_path

FILE = "my_picture.jpg"
LONGEST_SIDE = 3200  # pixels: enough for a card on a 4K screen, and for Save as Image
MOST_MEMORY = 1024  # MB a picture may take while it is read; Qt's own limit refuses a 100 megapixel photo

log = logging.getLogger("bible_widget")


def stamp():
    """Changes with the picture; None if there is none."""
    try:
        found = os.stat(data_path(FILE))
    except OSError:
        return None
    return found.st_mtime_ns ^ found.st_size


def file_types():
    """For the window that asks for a picture: "*.jpg *.png ..."."""
    can_read = {bytes(kind).decode() for kind in QImageReader.supportedImageFormats()}
    return " ".join(f"*.{kind}" for kind in ("jpg", "jpeg", "jfif", "png", "webp", "bmp") if kind in can_read)


def _read(path):
    limit = QImageReader.allocationLimit()
    QImageReader.setAllocationLimit(MOST_MEMORY)
    try:
        reader = QImageReader(path)
        reader.setDecideFormatFromContent(True)  # a photo saved under another kind's name
        reader.setAutoTransform(True)  # upright, as the camera was held
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > LONGEST_SIDE:
            reader.setScaledSize(size.scaled(LONGEST_SIDE, LONGEST_SIDE, Qt.KeepAspectRatio).expandedTo(QSize(1, 1)))
        image = reader.read()
        if image.isNull():
            log.warning("The chosen picture can't be opened: %s", reader.errorString())
        return image
    finally:
        QImageReader.setAllocationLimit(limit)


def take(path):
    """Keep a copy of this picture. False, with the one there was still in place, if it can't be opened or saved."""
    image = _read(path)
    if image.isNull():
        return False
    if image.colorSpace().isValid():
        image.convertToColorSpace(QColorSpace(QColorSpace.SRgb))
    flat = QImage(image.size(), QImage.Format_RGB32)
    flat.fill(Qt.black)  # behind what is see-through
    painter = QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    if not flat.save(data, "JPG", 92):
        log.warning("The chosen picture can't be turned into a JPEG")
        return False
    target = data_path(FILE)
    tmp = f"{target}.{os.getpid()}.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(bytes(data.data()))
        os.replace(tmp, target)
        return True
    except OSError:
        log.exception("Could not save %s", FILE)
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def cover(size):
    """The middle of the picture, filling this many pixels; black if it has been damaged."""
    image = QImage(data_path(FILE))
    if image.isNull():
        image = QImage(size, QImage.Format_RGB32)
        image.fill(Qt.black)
        return image
    image = image.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    middle = QRect(0, 0, size.width(), size.height())
    middle.moveCenter(image.rect().center())
    return image.copy(middle)
