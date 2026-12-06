"""The file connector: turns local files (CVs, notes, certificates) into `SourceDocument`s.

No model is called here (D27). Images and scanned PDF pages come back with empty text and a
`needs_vision` / `needs_ocr` flag; the Profile vault sends them to a vision model itself.
"""

import hashlib
import io
import logging
from collections.abc import Callable
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PyPdfError

from hirelight.connectors.base import Connector, ConnectorError, FetchResult, SkippedItem
from hirelight.contracts import SourceDocument

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 10 * 1024 * 1024

MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".tex": "text/x-tex",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

Extracted = tuple[str, dict[str, str]]


class _Unreadable(Exception):
    """A file of a supported type that could not be read; the message is the skip reason."""


def _read_text(data: bytes) -> Extracted:
    """UTF-8 text (a BOM is dropped); bad bytes are replaced and flagged, never fatal."""
    try:
        return data.decode("utf-8-sig"), {}
    except UnicodeDecodeError:
        return data.decode("utf-8-sig", errors="replace"), {"encoding_errors": "true"}


def _read_pdf(data: bytes) -> Extracted:
    """Text per page joined by form feeds; pages without text are listed for OCR."""
    # No `is_encrypted` check: PDFs locked only by an owner password (permission limits) open
    # with an empty password and are readable, yet still report `is_encrypted`.
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except FileNotDecryptedError as error:
        raise _Unreadable("encrypted PDF (password needed)") from error
    except PyPdfError as error:
        raise _Unreadable(f"could not read PDF: {error}") from error
    metadata = {"page_count": str(len(pages))}
    empty = [str(number) for number, text in enumerate(pages, start=1) if not text.strip()]
    if empty:
        metadata |= {"needs_ocr": "true", "empty_pages": ",".join(empty)}
    return "\f".join(pages), metadata


def _read_docx(data: bytes) -> Extracted:
    """Non-empty paragraphs in order, then each table row as cells joined by ' | '."""
    try:
        document = Document(io.BytesIO(data))
    except (BadZipFile, KeyError, ValueError) as error:
        raise _Unreadable(f"could not read .docx: {error}") from error
    lines = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        lines += [" | ".join(cell.text for cell in row.cells) for row in table.rows]
    return "\n".join(lines), {}


def _read_image(data: bytes) -> Extracted:
    """No text without a vision model; flag it for the vault."""
    return "", {"needs_vision": "true"}


_EXTRACTORS: dict[str, Callable[[bytes], Extracted]] = {
    ".pdf": _read_pdf,
    ".docx": _read_docx,
    ".tex": _read_text,
    ".md": _read_text,
    ".txt": _read_text,
    ".png": _read_image,
    ".jpg": _read_image,
    ".jpeg": _read_image,
}


def _files_under(folder: Path) -> list[Path]:
    """Every non-hidden file under `folder`, sorted; symlinked folders are not followed."""
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and not any(part.startswith(".") for part in path.relative_to(folder).parts)
    )


class FilesConnector(Connector):
    """Reads one local file or every supported file in a folder."""

    name = "files"
    description = "Local files: PDF, .docx, .tex, .md, .txt and images."
    auth_type = "file"
    capabilities = frozenset({"read_files"})

    def fetch(self, target: str) -> FetchResult:
        """Read a file or a folder (recursively); unsupported or broken files are skipped."""
        path = Path(target).expanduser()
        if not path.exists():
            raise ConnectorError(f"No such file or folder: {path}")
        root = path if path.is_dir() else None
        result = FetchResult()
        for file in _files_under(path) if root else [path]:
            item = self._document(file, root)
            if isinstance(item, SkippedItem):
                result.skipped.append(item)
            else:
                result.documents.append(item)
        # Counts only: document text can hold contact details.
        logger.info(
            "files: %d document(s), %d skipped from %s",
            len(result.documents),
            len(result.skipped),
            path,
        )
        return result

    def _document(self, file: Path, root: Path | None) -> SourceDocument | SkippedItem:
        """Turn one file into a document, or say why it was skipped."""
        uri = str(file.resolve())
        suffix = file.suffix.lower()
        if suffix not in _EXTRACTORS:
            return SkippedItem(uri, f"unsupported file type '{suffix}'")
        try:
            if file.stat().st_size > MAX_FILE_BYTES:
                return SkippedItem(uri, "larger than 10 MB")
            data = file.read_bytes()
            text, extra = _EXTRACTORS[suffix](data)
            # Some PDFs extract lost ligatures as NUL ("Certi\x00cates"); NUL is never text.
            text = text.replace("\x00", "")
        except _Unreadable as error:
            return SkippedItem(uri, str(error))
        except Exception as error:  # files are arbitrary input; one must never abort a fetch
            return SkippedItem(uri, f"could not read {suffix} file: {error}")
        metadata = {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": str(len(data))}
        if root is not None:
            metadata["relative_path"] = file.relative_to(root).as_posix()
        return SourceDocument(
            connector=self.name,
            name=file.name,
            uri=uri,
            media_type=MEDIA_TYPES[suffix],
            text=text,
            metadata=metadata | extra,
        )


CONNECTOR = FilesConnector()
