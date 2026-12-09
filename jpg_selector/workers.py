"""Execução em segundo plano para operações de disco e prévias."""

from collections import OrderedDict
from pathlib import Path
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThread, QThreadPool, Signal, Slot
from PySide6.QtGui import QImage, QImageReader


class FileTask(QThread):
    progressed = Signal(object)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation
        self.cancel = Event()
        self.result = None
        self.error = None
        self.last_update = 0.0

    def report(self, value):
        now = monotonic()
        if now - self.last_update >= 0.06:
            self.last_update = now
            self.progressed.emit(value)

    def run(self):
        try:
            self.result = self.operation(cancel=self.cancel, progress=self.report)
        except (OSError, ValueError) as error:
            self.error = error


class ImageSignals(QObject):
    loaded = Signal(object, QImage)


class ImageJob(QRunnable):
    def __init__(self, key, receiver):
        super().__init__()
        self.key = key
        self.signals = ImageSignals()
        self.signals.loaded.connect(receiver, Qt.ConnectionType.QueuedConnection)

    def run(self):
        path, edge = self.key
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > edge:
            reader.setScaledSize(size.scaled(QSize(edge, edge), Qt.AspectRatioMode.KeepAspectRatio))
        self.signals.loaded.emit(self.key, reader.read())


class ImageLoader(QObject):
    updated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.cache: OrderedDict[tuple[Path, int], QImage] = OrderedDict()
        self.cache_size = 0
        self.pending: dict[tuple[Path, int], ImageJob] = {}
        self.wanted = ()

    def get(self, key):
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        return None

    def request(self, keys):
        self.wanted = tuple(keys)
        self.schedule()

    def schedule(self):
        for key in self.wanted:
            if len(self.pending) >= self.pool.maxThreadCount():
                break
            if key not in self.cache and key not in self.pending:
                job = ImageJob(key, self.complete)
                self.pending[key] = job
                self.pool.start(job)

    @Slot(object, QImage)
    def complete(self, key, image):
        self.pending.pop(key)
        if key in self.wanted:
            self.cache[key] = image
            self.cache_size += image.sizeInBytes()
            while len(self.cache) > 256 or self.cache_size > 28 * 1024 * 1024:
                _, old_image = self.cache.popitem(last=False)
                self.cache_size -= old_image.sizeInBytes()
            self.updated.emit()
        self.schedule()
