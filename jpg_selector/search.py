"""Pesquisa por trecho e por listas de nomes do EPICS."""

from dataclasses import dataclass
import os
import re

from .files import IMAGE_EXTENSIONS


QUOTED_NAME = re.compile(r'"([^"\r\n]+)"')
EPICS_LIST = re.compile(r'"[^"\r\n]+"(?:\s*(?:OR\s*)?"[^"\r\n]+")*', re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class NameQuery:
    fragment: str = ""
    filenames: frozenset[str] = frozenset()
    stems: frozenset[str] = frozenset()
    invalid: bool = False

    @classmethod
    def parse(cls, text: str):
        text = text.strip()
        if '"' in text:
            if not EPICS_LIST.fullmatch(text):
                return cls(invalid=True)
            terms = QUOTED_NAME.findall(text)
        else:
            terms = text.splitlines()
            if len(terms) < 2:
                return cls(fragment=text.casefold())

        filenames = set()
        stems = set()
        for term in terms:
            name = term.strip().casefold()
            if not name or name == ".":
                continue
            if os.path.splitext(name)[1] in IMAGE_EXTENSIONS:
                filenames.add(name)
            else:
                stems.add(name.removesuffix("."))
        return cls(
            filenames=frozenset(filenames), stems=frozenset(stems),
            invalid=not (filenames or stems),
        )

    def matches(self, filename: str) -> bool:
        if self.invalid:
            return False
        name = filename.casefold()
        if self.filenames or self.stems:
            return name in self.filenames or os.path.splitext(name)[0] in self.stems
        return self.fragment in name
