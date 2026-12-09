"""Testes da pesquisa por nome e do formato EPICS."""

import unittest

from jpg_selector.search import NameQuery


class NameQueryTests(unittest.TestCase):
    def test_searches_for_a_literal_fragment_case_insensitively(self):
        query = NameQuery.parse("  CAFÉ[1]  ")
        self.assertTrue(query.matches("Meu café[1].JPG"))
        self.assertFalse(query.matches("Meu café1.JPG"))
        self.assertTrue(NameQuery.parse("").matches("Foto.jpg"))

    def test_epics_blocks_match_only_the_specified_names(self):
        query = NameQuery.parse(
            '"IMG0001." OR "IMG0002.JPEG"\r\n\r\n"ÁLBUM 01." or "clipe.v2."'
        )
        self.assertFalse(query.invalid)
        for filename in ("img0001.JPG", "img0001.jpeg", "img0002.jpeg", "Álbum 01.jpg", "clipe.v2.JPG"):
            with self.subTest(filename=filename):
                self.assertTrue(query.matches(filename))
        for filename in ("img00010.JPG", "copia-img0001.JPG", "img0002.jpg", "clipe.jpg"):
            with self.subTest(filename=filename):
                self.assertFalse(query.matches(filename))

    def test_accepts_one_bare_name_per_line_and_ignores_blank_lines(self):
        query = NameQuery.parse(" IMG0001\n\nÁlbum 01.jpg\n")
        self.assertTrue(query.matches("img0001.jpeg"))
        self.assertTrue(query.matches("álbum 01.JPG"))
        self.assertFalse(query.matches("álbum 01.jpeg"))

    def test_loads_hundreds_of_names_in_separate_blocks(self):
        terms = [f'"IMG{index:04d}."' for index in range(558)]
        text = "\r\n\r\n".join(" OR ".join(terms[i:i + 26]) for i in range(0, len(terms), 26))
        query = NameQuery.parse(text)
        self.assertEqual(len(query.stems), 558)
        self.assertTrue(all(query.matches(f"IMG{i:04d}.JPG") for i in range(558)))
        self.assertFalse(query.matches("IMG0558.jpg"))

    def test_malformed_quoted_list_never_matches_files(self):
        for text in ('"IMG0001." OR', '"IMG0001." AND "IMG0002."', '"  "'):
            with self.subTest(text=text):
                query = NameQuery.parse(text)
                self.assertTrue(query.invalid)
                self.assertFalse(query.matches("IMG0001.JPG"))
