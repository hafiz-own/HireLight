"""Quote finding that survives PDF line wraps, dash styles and LaTeX escapes."""

from rizzume.components.vault.text import bare_link, digits, find_quote, location, normalise
from rizzume.contracts import SourceDocument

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
