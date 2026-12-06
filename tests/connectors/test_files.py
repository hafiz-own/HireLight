"""Tests for the file connector."""

import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest

from hirelight.connectors import ConnectorError
from hirelight.connectors import files as files_module
from hirelight.connectors.files import CONNECTOR
from hirelight.contracts import SourceDocument


def _one(target: Path) -> SourceDocument:
    result = CONNECTOR.fetch(str(target))
    assert result.skipped == []
    assert len(result.documents) == 1
    return result.documents[0]


def test_cv_pdf(cv_pdf: Path, contact: dict[str, str]) -> None:
    document = _one(cv_pdf)

    assert document.connector == "files"
    assert document.name == "resume.pdf"
    assert document.uri == str(cv_pdf.resolve())
    assert document.media_type == "application/pdf"
    assert document.metadata["page_count"] == "1"
    assert "needs_ocr" not in document.metadata
    assert contact["name"] in document.text
    assert contact["email"] in document.text
    assert document.metadata["sha256"] == hashlib.sha256(cv_pdf.read_bytes()).hexdigest()
    assert document.metadata["size_bytes"] == str(cv_pdf.stat().st_size)


def test_cv_tex_is_raw(cv_tex: Path) -> None:
    document = _one(cv_tex)

    assert document.media_type == "text/x-tex"
    assert document.text == cv_tex.read_text(encoding="utf-8")


def test_docx_paragraphs_then_tables(tmp_path: Path, make_docx: Callable[[Path], Path]) -> None:
    document = _one(make_docx(tmp_path / "cv.docx"))

    assert document.media_type.endswith("wordprocessingml.document")
    assert document.text == "Experience\nBuilt a FastAPI service.\nPython | 5 years"


@pytest.mark.parametrize(
    ("name", "media_type"), [("notes.md", "text/markdown"), ("a.txt", "text/plain")]
)
def test_md_and_txt(name: str, media_type: str, tmp_path: Path) -> None:
    path = tmp_path / name
    path.write_text("# Projects\nText to Scene — FastAPI\n", encoding="utf-8")

    document = _one(path)

    assert document.media_type == media_type
    assert document.text == "# Projects\nText to Scene — FastAPI\n"
    assert "encoding_errors" not in document.metadata


def test_invalid_utf8_flagged(tmp_path: Path) -> None:
    path = tmp_path / "chat.txt"
    path.write_bytes(b"hello \xff world")

    document = _one(path)

    assert document.metadata["encoding_errors"] == "true"
    assert document.text == "hello � world"


def test_png_needs_vision(tmp_path: Path, make_png: Callable[[Path], Path]) -> None:
    document = _one(make_png(tmp_path / "certificate.png"))

    assert document.media_type == "image/png"
    assert document.text == ""
    assert document.metadata["needs_vision"] == "true"


def test_blank_pdf_needs_ocr(tmp_path: Path, make_pdf: Callable[..., Path]) -> None:
    document = _one(make_pdf(tmp_path / "scan.pdf"))

    assert document.metadata["needs_ocr"] == "true"
    assert document.metadata["empty_pages"] == "1"
    assert document.metadata["page_count"] == "1"


def test_encrypted_and_corrupt_pdf_skipped(tmp_path: Path, make_pdf: Callable[..., Path]) -> None:
    make_pdf(tmp_path / "locked.pdf", encrypted=True)
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 garbage")

    result = CONNECTOR.fetch(str(tmp_path))
    reasons = {Path(item.uri).name: item.reason for item in result.skipped}

    assert result.documents == []
    assert reasons["locked.pdf"] == "encrypted PDF (password needed)"
    assert reasons["broken.pdf"].startswith("could not read PDF:")


def test_bad_docx_skipped(tmp_path: Path) -> None:
    (tmp_path / "bad.docx").write_bytes(b"not a zip")

    result = CONNECTOR.fetch(str(tmp_path / "bad.docx"))

    assert result.documents == []
    assert result.skipped[0].reason.startswith("could not read .docx:")


def test_folder_walk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "projects").mkdir()
    (tmp_path / ".git").mkdir()
    (tmp_path / "b.md").write_text("b")
    (tmp_path / "projects" / "a.txt").write_text("a")
    (tmp_path / "archive.zip").write_bytes(b"zip")
    (tmp_path / "big.txt").write_text("x" * 50)
    (tmp_path / ".hidden.md").write_text("hidden")
    (tmp_path / ".git" / "x.md").write_text("hidden")
    monkeypatch.setattr(files_module, "MAX_FILE_BYTES", 10)

    result = CONNECTOR.fetch(str(tmp_path))

    assert [d.metadata["relative_path"] for d in result.documents] == ["b.md", "projects/a.txt"]
    assert {Path(s.uri).name: s.reason for s in result.skipped} == {
        "archive.zip": "unsupported file type '.zip'",
        "big.txt": "larger than 10 MB",
    }


def test_uppercase_suffix(tmp_path: Path, cv_pdf: Path) -> None:
    path = tmp_path / "CV.PDF"
    path.write_bytes(cv_pdf.read_bytes())

    assert _one(path).media_type == "application/pdf"


def test_missing_path_raises(tmp_path: Path) -> None:
    with pytest.raises(ConnectorError, match="No such file or folder"):
        CONNECTOR.fetch(str(tmp_path / "absent"))


def test_documents_are_valid_contracts(
    tmp_path: Path,
    cv_pdf: Path,
    cv_tex: Path,
    make_docx: Callable[[Path], Path],
    make_png: Callable[[Path], Path],
) -> None:
    for source in (cv_pdf, cv_tex):
        (tmp_path / source.name).write_bytes(source.read_bytes())
    make_docx(tmp_path / "cv.docx")
    make_png(tmp_path / "photo.png")

    documents = CONNECTOR.fetch(str(tmp_path)).documents

    assert len(documents) == 4
    for document in documents:
        assert SourceDocument.model_validate(document.model_dump()) == document
        assert all(isinstance(value, str) for value in document.metadata.values())


def test_owner_password_pdf_is_read(tmp_path: Path, make_pdf: Callable[..., Path]) -> None:
    document = _one(make_pdf(tmp_path / "transcript.pdf", owner_only=True))

    assert document.metadata["page_count"] == "1"


def test_unexpected_error_skips_one_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(data: bytes) -> tuple[str, dict[str, str]]:
        raise RuntimeError("boom")

    monkeypatch.setitem(files_module._EXTRACTORS, ".md", boom)
    (tmp_path / "bad.md").write_text("x")
    (tmp_path / "good.txt").write_text("fine")

    result = CONNECTOR.fetch(str(tmp_path))

    assert [d.name for d in result.documents] == ["good.txt"]
    assert result.skipped[0].reason == "could not read .md file: boom"


def test_nul_characters_are_dropped(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"Google Career Certi\x00cates\n")

    assert _one(path).text == "Google Career Certicates\n"


def test_certificate_pdf_has_no_nul(certificate_pdf: Path) -> None:
    document = _one(certificate_pdf)

    assert "\x00" not in document.text
    assert "Tools of the Trade: Linux and SQL" in document.text
