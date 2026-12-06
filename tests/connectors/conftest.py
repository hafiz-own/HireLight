"""Fixtures for connector tests: bitbyte's CV files and builders for test-time inputs."""

import importlib
import json
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

import hirelight.connectors

FIXTURES = Path(__file__).parents[2] / "fixtures"

# A valid 1x1 transparent PNG.
_PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


@pytest.fixture
def cv_tex() -> Path:
    """bitbyte's master CV source (D32)."""
    return FIXTURES / "master" / "resume.tex"


@pytest.fixture
def cv_pdf() -> Path:
    """bitbyte's CV compiled with pdflatex (D37)."""
    return FIXTURES / "master" / "resume.pdf"


@pytest.fixture
def certificate_pdf() -> Path:
    """bitbyte's Coursera certificate; its text layer has NUL characters and broken spacing."""
    return FIXTURES / "master" / "Coursera 13PNUJUYJCPN.pdf"


@pytest.fixture
def contact() -> dict[str, str]:
    """Contact details from the profile fixture, to look for in extracted CV text."""
    return json.loads((FIXTURES / "contracts" / "profile.json").read_text())["contact"]


@pytest.fixture
def make_docx() -> Callable[[Path], Path]:
    """Return a builder for a .docx with a heading, paragraphs and one table row."""

    def make(path: Path) -> Path:
        document = Document()
        document.add_heading("Experience", 1)
        document.add_paragraph("Built a FastAPI service.")
        document.add_paragraph("")
        table = document.add_table(rows=1, cols=2)
        table.rows[0].cells[0].text = "Python"
        table.rows[0].cells[1].text = "5 years"
        document.save(path)
        return path

    return make


@pytest.fixture
def make_png() -> Callable[[Path], Path]:
    """Return a builder for a 1x1 PNG image."""

    def make(path: Path) -> Path:
        path.write_bytes(_PNG_1X1)
        return path

    return make


@pytest.fixture
def make_pdf() -> Callable[..., Path]:
    """Return a builder for a one-page blank PDF (a scanned-PDF stand-in).

    `encrypted=True` needs a password to open; `owner_only=True` only restricts permissions.
    """

    def make(path: Path, *, encrypted: bool = False, owner_only: bool = False) -> Path:
        writer = PdfWriter()
        writer.add_blank_page(612, 792)
        if encrypted:
            writer.encrypt("secret")
        if owner_only:
            # Permission limits only: opens without a password.
            writer.encrypt(user_password="", owner_password="owner", algorithm="AES-256")
        with path.open("wb") as file:
            writer.write(file)
        return path

    return make


@pytest.fixture
def make_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[str, str], Path]]:
    """Return a factory that adds a connector module under `hirelight.connectors`.

    `make(name, source)` writes `<tmp>/connectors/<name>.py`; no file under `src/` changes.
    """
    folder = tmp_path / "connectors"
    folder.mkdir()
    monkeypatch.setattr(
        hirelight.connectors, "__path__", [*hirelight.connectors.__path__, str(folder)]
    )
    names: list[str] = []

    def make(name: str, source: str) -> Path:
        path = folder / f"{name}.py"
        path.write_text(source)
        names.append(f"hirelight.connectors.{name}")
        importlib.invalidate_caches()
        return path

    yield make
    for name in names:
        sys.modules.pop(name, None)
