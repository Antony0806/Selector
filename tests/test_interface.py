"""Testes dos fluxos da janela com o backend gráfico offscreen do Qt."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from jpg_selector.dialogs import DestinationDialog, SearchListDialog
from jpg_selector.table import Column
from jpg_selector.window import MainWindow


class MemorySettings:
    theme = "system"
    recursive = False

    def apply_theme(self):
        from qfluentwidgets import Theme, setTheme

        setTheme(Theme.DARK if self.theme == "dark" else Theme.LIGHT)
        return self.theme == "dark"


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "Origem ç"
        self.source.mkdir()
        self.destination = self.root / "Destino"
        self.destination.mkdir()
        with patch("jpg_selector.window.Settings", MemorySettings):
            self.window = MainWindow()
        self.addCleanup(self.close_window)
        self.window.show()

    def close_window(self):
        self.window.close()
        self.wait_until(lambda: self.window.task is None)
        self.window.loader.pool.waitForDone(4000)
        QApplication.processEvents()
        self.window.deleteLater()

    def wait_until(self, predicate):
        deadline = monotonic() + 8
        while not predicate() and monotonic() < deadline:
            QTest.qWait(25)
        self.assertTrue(predicate())

    def image(self, location, color):
        path = self.source / location
        path.parent.mkdir(parents=True, exist_ok=True)
        image = QImage(120, 80, QImage.Format.Format_RGB32)
        image.fill(QColor(color))
        self.assertTrue(image.save(str(path), "JPEG"))
        return path

    def browse(self):
        with patch("jpg_selector.window.choose_directory", return_value=self.source):
            self.window.browse.click()
        self.wait_until(lambda: self.window.task is None)

    def test_search_checkboxes_bulk_copy_and_create(self):
        first = self.image("Café.JPG", "#537db7")
        second = self.image("Viagem.JPEG", "#d39553")
        self.image("subpasta/Café.JPG", "#5a8d63")
        self.browse()
        self.assertEqual(self.window.found.text(), "2")
        self.window.recursive.setChecked(True)
        self.wait_until(lambda: self.window.task is None and self.window.filter.rowCount() == 3)

        self.window.search.setText("CAFÉ")
        self.wait_until(lambda: self.window.filter.rowCount() == 2)
        self.wait_until(lambda: self.window.preview.image is not None)
        self.assertFalse(self.window.preview.image.isNull())
        check = self.window.filter.index(0, Column.CHECK)
        pos = self.window.table.visualRect(check).center()
        QTest.mouseClick(self.window.table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(self.window.selected.text(), "1")

        self.window.select_all.click()
        self.assertEqual(self.window.selected.text(), "2")
        self.window.search.setText("VIAGEM")
        self.wait_until(lambda: self.window.filter.rowCount() == 1)
        QTest.keyClick(self.window.table, Qt.Key.Key_Space)
        self.assertEqual(self.window.selected.text(), "3")
        self.window.clear_selection.click()
        self.assertEqual(self.window.selected.text(), "0")
        self.window.select_all.click()
        self.assertEqual(self.window.selected.text(), "1")

        def accept_copy(dialog):
            dialog.parent_folder = self.destination
            return True

        with patch.object(DestinationDialog, "exec", accept_copy):
            self.window.copy_button.click()
        self.wait_until(lambda: self.window.task is None)
        self.assertEqual((self.destination / second.name).read_bytes(), second.read_bytes())
        self.assertFalse((self.destination / first.name).exists())

        def accept_new(dialog):
            dialog.parent_folder = self.source
            dialog.name.setText("Seleção de dezembro")
            return dialog.validate()

        with patch.object(DestinationDialog, "exec", accept_new):
            self.window.new_folder_button.click()
        self.wait_until(lambda: self.window.task is None)
        folder = self.source / "Seleção de dezembro"
        self.assertEqual(self.window.last_folder, folder)
        self.assertTrue((folder / second.name).is_file())
        self.assertTrue(self.window.open_button.isVisible())
        self.browse()
        self.assertEqual(self.window.found.text(), "3")

    def test_empty_no_results_theme_and_resize(self):
        self.browse()
        self.assertEqual(self.window.empty_title.text(), "Nenhuma imagem encontrada")
        self.image("Sol.jpg", "#f6bd4e")
        self.browse()
        self.window.search.setText("lua")
        self.wait_until(lambda: self.window.filter.rowCount() == 0)
        self.assertEqual(self.window.empty_title.text(), "Nenhum resultado")
        self.window.choose_theme("dark")
        self.assertIn("Escuro", self.window.theme_button.text())
        self.window.resize(820, 600)
        QApplication.processEvents()
        self.assertGreaterEqual(self.window.width(), 820)
        self.assertGreater(self.window.preview.width(), 0)

    def test_corrupt_image_keeps_selection_available(self):
        (self.source / "Danificada.jpg").write_bytes(b"sem dados de imagem")
        self.browse()
        self.wait_until(lambda: self.window.preview.image is not None)
        self.assertTrue(self.window.preview.image.isNull())
        self.window.select_all.click()
        self.assertTrue(self.window.copy_button.isEnabled())

    def test_pastes_epics_blocks_and_selects_only_matches(self):
        self.image("Foto001.JPG", "#537db7")
        self.image("Foto002.jpeg", "#d39553")
        self.image("Foto003.JPG", "#5a8d63")
        self.image("Foto0010.JPG", "#365991")
        self.image("Extra.JPG", "#bb5953")
        self.browse()

        self.window.search.setText("Extra")
        self.window.select_all.click()
        self.assertEqual(self.window.selected.text(), "1")

        clipboard = self.app.clipboard()
        previous_text = clipboard.text()
        self.addCleanup(clipboard.setText, previous_text)
        clipboard.setText('"foto001." OR "Foto002.JPEG"\r\n\r\n"Foto003."')
        self.window.search.selectAll()
        self.window.search.paste()
        self.window.select_all.click()
        self.assertEqual(self.window.filter.rowCount(), 3)
        self.assertEqual(
            {image.name for image in self.window.model.selected_images()},
            {"Foto001.JPG", "Foto002.jpeg", "Foto003.JPG", "Extra.JPG"},
        )

    def test_applies_list_from_multiline_dialog(self):
        self.image("Álbum 01.JPG", "#537db7")
        self.image("Praia.jpeg", "#d39553")
        self.image("Praia 2.jpeg", "#5a8d63")
        self.browse()

        def paste_names():
            dialog = self.window.body.findChild(SearchListDialog)
            dialog.editor.setPlainText("Álbum 01.JPG\n\nPraia")
            dialog.yesButton.click()

        QTimer.singleShot(0, paste_names)
        self.window.search_list.click()
        self.assertEqual(self.window.filter.rowCount(), 2)
        self.assertEqual(self.window.search.text(), "Álbum 01.JPG\n\nPraia")


if __name__ == "__main__":
    unittest.main()
