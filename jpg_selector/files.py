"""Busca e cópia de imagens com a biblioteca padrão."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import errno
import os
import re
import shutil
import stat
import tempfile
from threading import Event


IMAGE_EXTENSIONS = {".jpg", ".jpeg"}
GENERATED_MARKER = ".jpg-selector-output"
CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True, slots=True)
class ImageFile:
    path: Path
    folder: str
    size: int

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def extension(self) -> str:
        return self.path.suffix


@dataclass(slots=True)
class Issues:
    count: int = 0
    examples: list[str] = field(default_factory=list)

    def add(self, path: Path, error: OSError) -> None:
        self.count += 1
        if len(self.examples) < 5:
            reason = {
                errno.EACCES: "acesso negado",
                errno.EPERM: "permissão insuficiente",
                errno.ENOENT: "arquivo ou pasta não encontrado",
                errno.ENOSPC: "espaço insuficiente",
                errno.ENAMETOOLONG: "caminho ou nome muito longo",
                errno.EROFS: "unidade somente leitura",
                errno.ENOTDIR: "o caminho não é uma pasta",
                errno.EEXIST: "o nome já existe",
            }.get(error.errno, error.strerror or str(error))
            self.examples.append(f"{path.name or path} — {reason}")


@dataclass(slots=True)
class ScanResult:
    images: list[ImageFile] = field(default_factory=list)
    issues: Issues = field(default_factory=Issues)
    cancelled: bool = False
    root_unavailable: bool = False


@dataclass(slots=True)
class CopyResult:
    destination: Path
    total: int
    created: bool = False
    copied: int = 0
    renamed: int = 0
    skipped: int = 0
    issues: Issues = field(default_factory=Issues)
    metadata_issues: Issues = field(default_factory=Issues)
    cancelled: bool = False


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def scan_images(root: Path, recursive: bool, cancel: Event, progress) -> ScanResult:
    result = ScanResult()
    folders = [root]
    visited = 0
    while folders and not cancel.is_set():
        folder = folders.pop()
        try:
            if folder != root:
                try:
                    (folder / GENERATED_MARKER).lstat()
                except FileNotFoundError:
                    pass
                else:
                    continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if cancel.is_set():
                        break
                    visited += 1
                    if visited % 256 == 0:
                        progress(len(result.images))
                    try:
                        if os.path.splitext(entry.name)[1].lower() in IMAGE_EXTENSIONS:
                            info = entry.stat(follow_symlinks=False)
                            if stat.S_ISREG(info.st_mode) and not is_link(info):
                                location = "" if folder == root else str(folder.relative_to(root))
                                result.images.append(ImageFile(Path(entry.path), location, info.st_size))
                                continue
                        if recursive and entry.is_dir(follow_symlinks=False):
                            if not is_link(entry.stat(follow_symlinks=False)):
                                folders.append(Path(entry.path))
                    except OSError as error:
                        result.issues.add(Path(entry.path), error)
        except OSError as error:
            result.issues.add(folder, error)
            result.root_unavailable |= folder == root

    result.images.sort(key=lambda image: (image.name.casefold(), image.folder.casefold()))
    result.cancelled = cancel.is_set()
    return result


def default_folder_name() -> str:
    return datetime.now().strftime("JPG_Selecionados_%Y-%m-%d_%H-%M-%S")


def validate_folder_name(name: str) -> str:
    name = name.strip()
    if not name or name.endswith(".") or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError("Informe um nome de pasta válido para o Windows.")
    stem = name.partition(".")[0].rstrip().upper()
    if stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} or re.fullmatch(
        r"(COM|LPT)[1-9¹²³]", stem
    ):
        raise ValueError("Esse nome é reservado pelo Windows. Escolha outro.")
    return name


def make_output_folder(parent: Path, name: str) -> Path:
    name = validate_folder_name(name)
    for number in range(1, 10_001):
        candidate = parent / (name if number == 1 else f"{name} ({number})")
        try:
            candidate.mkdir()
        except FileExistsError:
            continue
        try:
            (candidate / GENERATED_MARKER).touch(exist_ok=False)
        except OSError:
            try:
                candidate.rmdir()
            except OSError:
                pass
            raise
        return candidate
    raise FileExistsError("Não foi possível gerar um nome de pasta disponível.")


class CopyCancelled(Exception):
    pass


def copy_to_temporary(source: Path, destination: Path, cancel: Event, metadata: Issues) -> Path:
    if is_link(source.lstat()):
        raise OSError("O arquivo de origem passou a ser um link.")
    with source.open("rb") as original:
        descriptor, temp_name = tempfile.mkstemp(prefix=".jpg-selector-", suffix=".part", dir=destination)
        temporary = Path(temp_name)
        try:
            with os.fdopen(descriptor, "wb") as target:
                while not cancel.is_set():
                    chunk = original.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    target.write(chunk)
            if cancel.is_set():
                raise CopyCancelled
            try:
                shutil.copystat(source, temporary, follow_symlinks=False)
            except OSError as error:
                metadata.add(source, error)
            return temporary
        except BaseException:
            remove_temporary(temporary)
            raise


def remove_temporary(temporary: Path) -> None:
    try:
        temporary.unlink(missing_ok=True)
    except PermissionError:
        if os.name != "nt":
            raise
        # A origem pode ter o atributo somente leitura. Só alteramos o temporário.
        temporary.chmod(stat.S_IWRITE)
        temporary.unlink(missing_ok=True)


def publish_copy(temporary: Path, final: Path) -> None:
    if os.name == "nt":
        # No Windows, rename falha caso o destino já exista.
        temporary.rename(final)
    else:
        os.link(temporary, final)


def copy_images(
    images: tuple[ImageFile, ...],
    destination: Path,
    rename: bool,
    cancel: Event,
    progress,
    new_folder_name: str | None = None,
) -> CopyResult:
    created = not cancel.is_set() and new_folder_name is not None
    if created:
        destination = make_output_folder(destination, new_folder_name)
    result = CopyResult(destination, len(images), created=created)
    if cancel.is_set():
        result.cancelled = True
        return result

    occupied = set()
    with os.scandir(destination) as entries:
        for entry in entries:
            if cancel.is_set():
                result.cancelled = True
                return result
            occupied.add(entry.name.casefold())
    next_suffix: dict[str, int] = {}
    for index, image in enumerate(images, start=1):
        if cancel.is_set():
            result.cancelled = True
            break
        temporary = None
        try:
            key = image.name.casefold()
            final_name = image.name
            number = 1
            while not cancel.is_set():
                final_key = final_name.casefold()
                if final_key not in occupied:
                    if temporary is None:
                        temporary = copy_to_temporary(
                            image.path, destination, cancel, result.metadata_issues
                        )
                    if cancel.is_set():
                        break
                    try:
                        publish_copy(temporary, destination / final_name)
                    except FileExistsError:
                        occupied.add(final_key)
                    else:
                        occupied.add(final_key)
                        result.copied += 1
                        result.renamed += number > 1
                        break
                if not rename:
                    result.skipped += 1
                    break
                number = next_suffix.get(key, 2)
                next_suffix[key] = number + 1
                final_name = f"{image.path.stem} ({number}){image.extension}"
            else:
                result.cancelled = True
                break
            if cancel.is_set():
                result.cancelled = True
                break
        except CopyCancelled:
            result.cancelled = True
            break
        except OSError as error:
            result.issues.add(image.path, error)
        finally:
            if temporary is not None:
                try:
                    remove_temporary(temporary)
                except OSError as error:
                    result.issues.add(temporary, error)
        progress((index, result.total))

    return result
