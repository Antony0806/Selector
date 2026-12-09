"""Preferências locais do aplicativo."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from qfluentwidgets import Theme, setTheme


RESOURCE_DIR = Path(__file__).with_name("resources")
THEMES = {"system": "Sistema", "light": "Claro", "dark": "Escuro"}


class Settings:
    def __init__(self):
        self.storage = QSettings("JPG Selector", "JPG Selector")

    @property
    def theme(self) -> str:
        value = self.storage.value("theme", "system", str)
        return value if value in THEMES else "system"

    @theme.setter
    def theme(self, value: str) -> None:
        self.storage.setValue("theme", value)

    @property
    def recursive(self) -> bool:
        return self.storage.value("recursive", False, bool)

    @recursive.setter
    def recursive(self, value: bool) -> None:
        self.storage.setValue("recursive", value)

    def apply_theme(self) -> bool:
        choice = self.theme
        hints = QGuiApplication.styleHints()
        if choice == "system":
            hints.unsetColorScheme()
        else:
            hints.setColorScheme(
                Qt.ColorScheme.Dark if choice == "dark" else Qt.ColorScheme.Light
            )
        dark = choice == "dark" or (
            choice == "system" and hints.colorScheme() == Qt.ColorScheme.Dark
        )
        setTheme(Theme.DARK if dark else Theme.LIGHT)
        return dark
