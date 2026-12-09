"""Aparência, miniaturas e área de visualização."""

from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget
from qfluentwidgets import FluentIcon


@dataclass(frozen=True)
class Colors:
    background: str
    panel: str
    ink: str
    muted: str
    subtle: str
    border: str
    divider: str
    canvas: str
    grid: str
    accent: str
    selected: str
    hover: str
    icon_bg: str


LIGHT = Colors(
    "#edf2f8", "#ffffff", "#17243a", "#53637a", "#627289", "#dbe4ef",
    "#eef2f7", "#f3f6fb", "#e6edf6", "#265fd2", "#eaf1ff", "#f4f7fc", "#e4edff",
)
DARK = Colors(
    "#121923", "#192330", "#edf3fd", "#acbad0", "#96a8c1", "#303e52",
    "#263447", "#141d29", "#202d3f", "#8eb5ff", "#233957", "#202e41", "#233d64",
)


def window_style(c: Colors) -> str:
    return f"""
        QWidget#workspace {{ background: {c.background}; }}
        QFrame[panel="true"] {{
            background: {c.panel}; border: 1px solid {c.border}; border-radius: 12px;
        }}
        QLabel[role="title"] {{ color: {c.ink}; font-size: 31px; font-weight: 650; }}
        QLabel[role="heading"] {{ color: {c.ink}; font-size: 16px; font-weight: 650; }}
        QLabel[role="strong"] {{ color: {c.ink}; font-size: 13px; font-weight: 650; }}
        QLabel[role="number"] {{ color: {c.ink}; font-size: 20px; font-weight: 650; }}
        QLabel[role="selectedNumber"] {{ color: {c.accent}; font-size: 20px; font-weight: 650; }}
        QLabel[role="body"] {{ color: {c.muted}; font-size: 13px; }}
        QLabel[role="small"] {{ color: {c.subtle}; font-size: 12px; }}
        QFrame[divider="true"] {{ background: {c.divider}; border: none; }}
        QTableView#filesTable {{
            background: {c.panel}; border: none; outline: none; color: {c.ink};
            selection-background-color: {c.selected};
        }}
        QHeaderView, QHeaderView::section {{
            background: {c.canvas}; color: {c.muted}; border: none;
            font-size: 12px; font-weight: 600;
        }}
        QHeaderView::section {{ padding-left: 10px; border-bottom: 1px solid {c.divider}; }}
        QTableCornerButton::section {{ background: {c.canvas}; border: none; }}
        QTableView#filesTable QScrollBar:vertical {{
            background: {c.panel}; width: 10px; margin: 2px 0;
        }}
        QTableView#filesTable QScrollBar::handle:vertical {{
            background: {c.border}; min-height: 28px; border-radius: 3px; margin: 0 2px;
        }}
        QTableView#filesTable QScrollBar::handle:vertical:hover {{ background: {c.subtle}; }}
        QTableView#filesTable QScrollBar::add-line:vertical,
        QTableView#filesTable QScrollBar::sub-line:vertical {{ height: 0px; }}
        QTableView#filesTable QScrollBar::add-page:vertical,
        QTableView#filesTable QScrollBar::sub-page:vertical {{ background: transparent; }}
    """


def draw_photo_placeholder(painter: QPainter, rect: QRectF, colors: Colors, edge: int):
    center = rect.center()
    tile = QRectF(center.x() - edge / 2, center.y() - edge / 2, edge, edge)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colors.icon_bg))
    painter.drawRoundedRect(tile, edge * 0.23, edge * 0.23)
    icon_edge = int(edge * 0.50)
    FluentIcon.PHOTO.render(
        painter,
        QRectF(center.x() - icon_edge / 2, center.y() - icon_edge / 2, icon_edge, icon_edge),
        fill=colors.accent,
    )


class PreviewCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = LIGHT
        self.image = None
        self.setMinimumSize(163, 134)
        self.setAccessibleName("Miniatura ampliada")

    def sizeHint(self):
        return QSize(240, 260)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(self.colors.border)))
        painter.setBrush(QColor(self.colors.canvas))
        painter.drawRoundedRect(rect, 10, 10)
        if self.image is None or self.image.isNull():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.colors.grid))
            for y in range(15, self.height() - 10, 15):
                for x in range(15, self.width() - 10, 15):
                    painter.drawEllipse(QRectF(x, y, 1.5, 1.5))
            draw_photo_placeholder(painter, rect, self.colors, 52)
            return

        available = self.size() - QSize(22, 22)
        size = self.image.size().scaled(available, Qt.AspectRatioMode.KeepAspectRatio)
        target = QRectF(
            (self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
            size.width(), size.height(),
        )
        painter.drawImage(target, self.image)
