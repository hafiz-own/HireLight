"""Quote finding that survives PDF line wraps, dash styles and LaTeX escapes."""

from hirelight.components.vault.text import (
    bare_link,
    digits,
    find_quote,
    location,
    normalise,
    repo_at,
)
from hirelight.contracts import SourceDocument

WRAPPED = (
    "core data structures,\nproviding technical feedback to strengthen problem-solving skills."
)


def test_normalise_folds_layout_only() -> None:
    assert normalise("  Jan 2026 --  Present\n") == "Jan 2026 - Present"
    assert normalise("Sep, 2023 – Present") == "Sep, 2023 - Present"
    assert normalise("Data Structures \\& Algorithms") == "Data Structures & Algorithms"
    assert normalise("“quoted”") == '"quoted"'


def test_find_quote_across_a_wrapped_line() -> None:
    offset = find_quote("x\n" + WRAPPED, "core data structures, providing technical feedback")

    assert offset == 2


def test_find_quote_rejects_text_not_in_the_document() -> None:
    assert find_quote(WRAPPED, "mentored 500 students") is None
    assert find_quote(WRAPPED, "   ") is None


def test_find_quote_matches_latex_dashes_against_pdf_dashes(cv_pdf: SourceDocument) -> None:
    assert find_quote(cv_pdf.text, "Jan 2026 -- Present") is not None


def test_location_is_line_for_tex_and_page_for_pdf(
    cv_tex: SourceDocument, cv_pdf: SourceDocument
) -> None:
    tex_offset = find_quote(cv_tex.text, "Conducted lab sessions and mentored 100+ students")
    pdf_offset = find_quote(cv_pdf.text, "Conducted lab sessions and mentored 100+ students")

    assert location(cv_tex, tex_offset) == "line 140"
    assert location(cv_pdf, pdf_offset) == "page 1"


def test_digits_and_bare_link() -> None:
    assert digits("+92 326 0706350") == "923260706350"
    assert bare_link("https://www.GitHub.com/hafiz-own/") == "github.com/hafiz-own"


CERTIFICATE = "J un  12,  2025\nHafiz Muhammad Mustafvi\n\xa0 C ou r ser a h as con fir med"


def test_find_quote_ignores_spaces_split_inside_words() -> None:
    """Some PDF text layers split words; spaces are ignored only after the normal match fails."""
    document = SourceDocument(
        connector="files", name="c.txt", uri="c.txt", media_type="text/plain", text=CERTIFICATE
    )

    assert find_quote(CERTIFICATE, "Jun 12, 2025") == 0
    coursera = find_quote(CERTIFICATE, "Coursera has confirmed")
    assert coursera is not None
    assert location(document, coursera) == "line 3"


def test_find_quote_prefers_the_normal_match() -> None:
    assert find_quote("ab c\nabc", "abc") == 5


def test_space_blind_match_still_needs_the_same_characters() -> None:
    assert find_quote(CERTIFICATE, "Jun 13, 2025") is None
    assert find_quote(CERTIFICATE, " \n ") is None


def test_location_of_a_vision_transcript() -> None:
    document = SourceDocument(
        connector="files",
        name="cert.png",
        uri="cert.png",
        media_type="image/png",
        text="Certificate\nAwarded to Hafiz Own",
        metadata={"transcribed_by": "vision-model"},
    )

    assert location(document, document.text.index("Awarded")) == "vision transcript, line 2"


BATCH = (
    "Repository: me/one\none languages: Python 100%\none README: (none)\n" + "=" * 40 + "\n"
    "Repository: me/two\ntwo languages: Python 100%\ntwo README (README.md):\nSame line\n"
)


def test_repo_at_finds_the_nearest_repository_line_above() -> None:
    assert repo_at(BATCH, 0) == "me/one"
    assert repo_at(BATCH, BATCH.index("two languages")) == "me/two"
    assert repo_at("no repo here", 3) is None


def test_github_location_names_the_repo_and_line() -> None:
    document = SourceDocument(
        connector="github", name="batch", uri="u", media_type="text/markdown", text=BATCH
    )

    assert location(document, BATCH.index("Same line")) == "me/two, line 8"
