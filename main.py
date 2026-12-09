"""Ponto de entrada do JPG Selector."""

import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication
from qfluentwidgets import setFontFamilies, setThemeColor

from jpg_selector.window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("JPG Selector")
    QLocale.setDefault(QLocale("pt_BR"))
    translator = QTranslator(app)
    if translator.load(
        QLocale(), "qt", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    ):
        app.installTranslator(translator)

    available_fonts = set(QFontDatabase.families())
    preferred_fonts = ("Segoe UI", "Arial", "Liberation Sans", "DejaVu Sans")
    families = [family for family in preferred_fonts if family in available_fonts]
    if families:
        font = QFont(families[0], 10)
        font.setStyleHint(QFont.StyleHint.SansSerif)
        app.setFont(font)
        setFontFamilies(families)
    setThemeColor("#265fd2")
    window = MainWindow()
    app.setWindowIcon(window.windowIcon())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
