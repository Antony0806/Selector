"""Testes de busca, organização e cópia sem dependência do Qt."""

import errno
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from jpg_selector import files


def ignore_progress(_):
    pass


class FileTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.source = self.base / "Imagens de São Paulo"
        self.source.mkdir()
        self.target = self.base / "Cópias"
        self.target.mkdir()

    def write(self, name, contents=b"conteudo de teste"):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def scan(self, recursive=False, cancel=None):
        return files.scan_images(self.source, recursive, cancel or Event(), ignore_progress)

    def copy(self, rename=True, cancel=None, progress=ignore_progress, name=None):
        return files.copy_images(
            tuple(self.scan(True).images), self.target, rename, cancel or Event(), progress, name
        )

    def test_extensions_recursion_and_empty_folder(self):
        self.assertEqual(self.scan().images, [])
        self.write("Praça 01.JpG")
        self.write("subpasta/Café.JPEG")
        self.write("ignorar.png")
        self.write("ignorar.jpg.bak")
        (self.source / "pasta.jpg").mkdir()
        self.assertEqual([item.name for item in self.scan().images], ["Praça 01.JpG"])
        items = self.scan(True).images
        self.assertEqual([item.name for item in items], ["Café.JPEG", "Praça 01.JpG"])
        self.assertEqual(items[0].folder, "subpasta")
        self.assertGreater(items[0].size, 0)

    def test_round_trip_preserves_name_bytes_and_mtime(self):
        original = self.write("Árvore & céu.JPEG", b"jpeg incl. metadados")
        os.utime(original, (1_670_000_000, 1_680_000_000))
        result = self.copy()
        target = self.target / original.name
        self.assertEqual(result.copied, 1)
        self.assertEqual(target.read_bytes(), original.read_bytes())
        self.assertEqual(target.stat().st_mtime, original.stat().st_mtime)
        self.assertEqual(original.read_bytes(), b"jpeg incl. metadados")

    def test_existing_names_and_selected_duplicates_are_renamed(self):
        first = self.write("a/Foto.JPG", b"primeira")
        second = self.write("b/Foto.JPG", b"segunda")
        (self.target / "FoTo.JPG").write_bytes(b"preexistente")
        result = self.copy()
        self.assertEqual((result.copied, result.renamed, result.skipped), (2, 2, 0))
        self.assertEqual((self.target / "Foto (2).JPG").read_bytes(), first.read_bytes())
        self.assertEqual((self.target / "Foto (3).JPG").read_bytes(), second.read_bytes())
        self.assertEqual((self.target / "FoTo.JPG").read_bytes(), b"preexistente")

    def test_skip_policy_and_copying_into_source(self):
        original = self.write("Foto.jpg", b"original")
        (self.target / original.name).write_bytes(b"destino")
        result = self.copy(rename=False)
        self.assertEqual((result.copied, result.skipped), (0, 1))
        self.assertEqual((self.target / original.name).read_bytes(), b"destino")
        result = files.copy_images(tuple(self.scan().images), self.source, True, Event(), ignore_progress)
        self.assertEqual((result.copied, result.renamed), (1, 1))
        self.assertEqual(original.read_bytes(), b"original")

    def test_atomic_publication_never_overwrites_late_arrival(self):
        self.write("Foto.jpg", b"original")
        real_publish = files.publish_copy

        def introduce_conflict(temp, dest):
            if dest.name == "Foto.jpg":
                dest.write_bytes(b"arquivo concorrente")
            return real_publish(temp, dest)

        with patch.object(files, "publish_copy", side_effect=introduce_conflict):
            result = self.copy()
        self.assertEqual(result.renamed, 1)
        self.assertEqual((self.target / "Foto.jpg").read_bytes(), b"arquivo concorrente")
        self.assertEqual((self.target / "Foto (2).jpg").read_bytes(), b"original")
        self.assertEqual(list(self.target.glob("*.part")), [])

    def test_created_folders_are_excluded_even_with_a_custom_name(self):
        self.write("Céu.jpeg")
        auto = files.default_folder_name()
        self.assertRegex(auto, r"^JPG_Selecionados_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")
        entries = tuple(self.scan().images)
        for name in (auto, "Curadoria ção", "Curadoria ção"):
            result = files.copy_images(entries, self.source, True, Event(), ignore_progress, name)
            self.assertTrue(result.created)
            self.assertTrue((result.destination / files.GENERATED_MARKER).exists())
            self.assertEqual(result.copied, 1)
        self.assertEqual(result.destination.name, "Curadoria ção (2)")
        self.assertEqual(len(self.scan(True).images), 1)

    def test_missing_file_is_reported_and_remaining_files_are_copied(self):
        missing = self.write("a.jpg")
        self.write("b.jpg")
        images = tuple(self.scan().images)
        missing.unlink()
        result = files.copy_images(images, self.target, True, Event(), ignore_progress)
        self.assertEqual((result.issues.count, result.copied), (1, 1))
        self.assertTrue((self.target / "b.jpg").exists())
        self.assertFalse((self.target / "a.jpg").exists())

    def test_root_permission_error_is_reported(self):
        with patch.object(files.os, "scandir", side_effect=PermissionError(errno.EACCES, "denied")):
            result = self.scan()
        self.assertTrue(result.root_unavailable)
        self.assertEqual(result.issues.count, 1)

    def test_cancellation_preserves_completed_files(self):
        self.write("a.jpg")
        self.write("b.jpg")
        cancel = Event()
        result = self.copy(cancel=cancel, progress=lambda value: cancel.set())
        self.assertTrue(result.cancelled)
        self.assertEqual(result.copied, 1)
        self.assertEqual([f.name for f in self.target.iterdir()], ["a.jpg"])
        self.assertTrue(self.scan(True, cancel).cancelled)

    def test_cancellation_before_publication_leaves_no_partial_file(self):
        self.write("a.jpg")
        cancel = Event()
        real_metadata = files.shutil.copystat

        def stop_after_transfer(*args, **kwargs):
            real_metadata(*args, **kwargs)
            cancel.set()

        with patch.object(files.shutil, "copystat", side_effect=stop_after_transfer):
            result = self.copy(cancel=cancel)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.copied, 0)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_invalid_windows_folder_names(self):
        for name in ("", "..", "Pasta.", "A/B", r"A\B", "A|B", "A:B", "COM2.txt", "LPT¹", "NUL"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                files.validate_folder_name(name)
        self.assertEqual(files.validate_folder_name(" Seleção de João "), "Seleção de João")


if __name__ == "__main__":
    unittest.main()
