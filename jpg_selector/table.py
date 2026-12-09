"""Modelo de seleção e apresentação da lista de imagens."""

from enum import IntEnum
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel, QEvent, QModelIndex, QPointF, QRectF, QSortFilterProxyModel, Qt, Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QTableView

from .files import ImageFile
from .search import NameQuery
from .visual import LIGHT, draw_photo_placeholder


class Column(IntEnum):
    CHECK = 0
    THUMBNAIL = 1
    NAME = 2
    EXTENSION = 3
    SIZE = 4


THUMBNAIL_EDGE = 144


def file_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            text = f"{int(value)}" if unit == "B" else f"{value:.1f}".replace(".", ",")
            return f"{text} {unit}"
        value /= 1024
    raise AssertionError


class ImageModel(QAbstractTableModel):
    checked_count = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.images: list[ImageFile] = []
        self.checked: dict[Path, ImageFile] = {}

    def replace(self, images: list[ImageFile], keep_checks: bool = False):
        previous = self.checked if keep_checks else {}
        self.beginResetModel()
        self.images = images
        self.checked = {image.path: image for image in images if image.path in previous}
        self.endResetModel()
        self.checked_count.emit(len(self.checked))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.images)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(Column)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return ("", "Miniatura", "Nome do arquivo", "Extensão", "Tamanho")[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        image = self.images[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.UserRole:
            return image
        if role == Qt.ItemDataRole.ToolTipRole and column == Column.NAME:
            return str(image.path)
        if column == Column.CHECK:
            if role == Qt.ItemDataRole.AccessibleTextRole:
                return f"Selecionar {image.name}"
            if role == Qt.ItemDataRole.CheckStateRole:
                return Qt.CheckState.Checked if image.path in self.checked else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DisplayRole:
            if column == Column.NAME:
                return image.name
            if column == Column.EXTENSION:
                return image.extension.upper()
            if column == Column.SIZE:
                return file_size(image.size)
        return None

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and index.column() == Column.CHECK:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid() or index.column() != Column.CHECK or role != Qt.ItemDataRole.CheckStateRole:
            return False
        self.set_checked((index.row(),), value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value))
        return True

    def set_checked(self, rows, checked: bool):
        changed = False
        for row in rows:
            image = self.images[row]
            if checked and image.path not in self.checked:
                self.checked[image.path] = image
                changed = True
            elif not checked and image.path in self.checked:
                del self.checked[image.path]
                changed = True
        if changed:
            self.dataChanged.emit(
                self.index(0, Column.CHECK), self.index(len(self.images) - 1, Column.CHECK),
                [Qt.ItemDataRole.CheckStateRole],
            )
            self.checked_count.emit(len(self.checked))

    def selected_images(self):
        return tuple(image for image in self.images if image.path in self.checked)


class ImageFilter(QSortFilterProxyModel):
    def __init__(self, model: ImageModel, parent=None):
        super().__init__(parent)
        self.query = NameQuery()
        self.setDynamicSortFilter(False)
        self.setSourceModel(model)

    def set_query(self, text: str):
        query = NameQuery.parse(text)
        if query != self.query:
            self.query = query
            self.invalidateRowsFilter()

    def filterAcceptsRow(self, source_row, source_parent):
        return self.query.matches(self.sourceModel().images[source_row].name)


class FileDelegate(QStyledItemDelegate):
    def __init__(self, loader, parent=None):
        super().__init__(parent)
        self.loader = loader
        self.colors = LIGHT

    def paint(self, painter, option, index):
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect)
        column = index.column()
        image = index.data(Qt.ItemDataRole.UserRole)
        colors = self.colors
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(colors.selected))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, QColor(colors.hover))
        painter.setPen(QPen(QColor(colors.divider)))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        if column == Column.CHECK:
            self.paint_checkbox(painter, rect, index.data(Qt.ItemDataRole.CheckStateRole))
        elif column == Column.THUMBNAIL:
            self.paint_thumbnail(painter, rect, image.path)
        elif column == Column.NAME:
            self.paint_name(painter, rect, option, image)
        else:
            painter.setPen(QColor(colors.muted))
            painter.drawText(rect.adjusted(10, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, index.data())
        painter.restore()

    def paint_checkbox(self, painter, rect, state):
        center = rect.center()
        box = QRectF(center.x() - 8, center.y() - 8, 16, 16)
        checked = state == Qt.CheckState.Checked
        painter.setPen(QPen(QColor(self.colors.accent if checked else self.colors.subtle), 1.15))
        painter.setBrush(QColor(self.colors.accent if checked else self.colors.panel))
        painter.drawRoundedRect(box, 4, 4)
        if checked:
            check = QPainterPath(QPointF(center.x() - 4.1, center.y()))
            check.lineTo(center.x() - 1.2, center.y() + 3)
            check.lineTo(center.x() + 4.6, center.y() - 3.2)
            ink = "#17243a" if self.colors is not LIGHT else "#ffffff"
            painter.setPen(QPen(QColor(ink), 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPath(check)

    def paint_thumbnail(self, painter, rect, path):
        thumb_rect = QRectF(rect.center().x() - 28, rect.center().y() - 20, 56, 40)
        thumbnail = self.loader.get((path, THUMBNAIL_EDGE))
        if thumbnail is None or thumbnail.isNull():
            draw_photo_placeholder(painter, thumb_rect, self.colors, 31)
            return
        clip = QPainterPath()
        clip.addRoundedRect(thumb_rect, 6, 6)
        painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        scaled = thumbnail.size().scaled(
            thumb_rect.size().toSize(), Qt.AspectRatioMode.KeepAspectRatioByExpanding
        )
        target = QRectF(
            thumb_rect.center().x() - scaled.width() / 2,
            thumb_rect.center().y() - scaled.height() / 2,
            scaled.width(), scaled.height(),
        )
        painter.drawImage(target, thumbnail)

    def paint_name(self, painter, rect, option, image):
        font = option.font
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(self.colors.ink))
        text_rect = rect.adjusted(10, 0, -12, 0)
        name = painter.fontMetrics().elidedText(
            image.name, Qt.TextElideMode.ElideMiddle, max(0, int(text_rect.width()))
        )
        if not image.folder:
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, name)
            return

        painter.drawText(text_rect.adjusted(0, 0, 0, -17), Qt.AlignmentFlag.AlignVCenter, name)
        font.setWeight(font.Weight.Normal)
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor(self.colors.subtle))
        folder = painter.fontMetrics().elidedText(
            image.folder, Qt.TextElideMode.ElideMiddle, max(0, int(text_rect.width()))
        )
        painter.drawText(text_rect.adjusted(0, 23, 0, 0), Qt.AlignmentFlag.AlignVCenter, folder)

    def editorEvent(self, event, model, option, index):
        if (
            index.column() == Column.CHECK
            and event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
            and option.rect.contains(event.position().toPoint())
        ):
            return ImageTable.toggle(model, index)
        return False


class ImageTable(QTableView):
    viewport_changed = Signal()

    @staticmethod
    def toggle(model, index):
        state = index.data(Qt.ItemDataRole.CheckStateRole)
        new_state = Qt.CheckState.Unchecked if state == Qt.CheckState.Checked else Qt.CheckState.Checked
        return model.setData(index, new_state, Qt.ItemDataRole.CheckStateRole)

    def keyPressEvent(self, event):
        current = self.currentIndex()
        if event.key() == Qt.Key.Key_Space and current.isValid():
            self.toggle(self.model(), current.siblingAtColumn(Column.CHECK))
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.viewport_changed.emit()
