"""Text checks the vault tools rely on: finding a quote despite layout, and where it is.

A quote must really occur in the document (no fuzzy matching). Only differences that
layout and typesetting introduce are folded: runs of whitespace (PDF lines wrap
mid-sentence), dash styles (`--` in LaTeX, `–` in the PDF), curly quotes and LaTeX
escapes such as `\\&`. If that fails, spaces are ignored altogether, because some PDF text
layers split words ("J un  12,  2025"); the characters must still match exactly.
"""

import re

from rapidfuzz import fuzz

from hirelight.contracts import SourceDocument

_DASHES = "-‐‑‒–—−"
_QUOTES = {"‘": "'", "’": "'", "“": '"', "”": '"'}
_LATEX_ESCAPED = "&%$#_"
# Spacing and punctuation that layout changes between formats; `+`, `#` and `/` are kept,
# so "C", "C++", "C#" and "C/C++" stay different skills.
_LOOSE = re.compile(r"[\s.,;:!?()\[\]'\"-]+")
# The first line of each repo in a GitHub batch text (V-005), written by the connector.
_REPOSITORY_LINE = re.compile(r"^Repository: (\S+)$", re.MULTILINE)
# Two texts at least this similar (rapidfuzz `token_set_ratio`) may say the same thing (D43).
SIMILAR = 85


def _normalise_with_map(text: str) -> tuple[str, list[int]]:
    """Fold `text` and return it with, for each folded character, its index in `text`."""
    chars: list[str] = []
    origin: list[int] = []
    i = 0
    while i < len(text):
        char = text[i]
        start = i
        if char.isspace():
            while i < len(text) and text[i].isspace():
                i += 1
            char = " "
        elif char in _DASHES:
            while i < len(text) and text[i] in _DASHES:
                i += 1
            char = "-"
        elif char == "\\" and i + 1 < len(text) and text[i + 1] in _LATEX_ESCAPED:
            char = text[i + 1]
            i += 2
        else:
            char = _QUOTES.get(char, char)
            i += 1
        chars.append(char)
        origin.append(start)
    return "".join(chars), origin


def normalise(text: str) -> str:
    """`text` with whitespace, dashes, curly quotes and LaTeX escapes folded, trimmed."""
    return _normalise_with_map(text)[0].strip()


def find_quote(text: str, quote: str) -> int | None:
    """Where `quote` starts in `text` (an index into the original `text`), or `None`."""
    needle = normalise(quote)
    if not needle:
        return None
    haystack, origin = _normalise_with_map(text)
    position = haystack.find(needle)
    if position >= 0:
        return origin[position]
    kept = [index for index, char in enumerate(haystack) if char != " "]
    position = "".join(haystack[index] for index in kept).find(needle.replace(" ", ""))
    return None if position < 0 else origin[kept[position]]


def repo_at(text: str, offset: int) -> str | None:
    """The `owner/repo` of the nearest `Repository:` line at or above `offset`, or `None`."""
    found = [m.group(1) for m in _REPOSITORY_LINE.finditer(text) if m.start() <= offset]
    return found[-1] if found else None


def location(document: SourceDocument, offset: int) -> str:
    """`page N` for a PDF (pages are joined by form feeds), otherwise `line N`.

    Text a vision model transcribed from an image says so (V-004, D48); a GitHub batch
    names the repo the line belongs to (V-005, D49).
    """
    before = document.text[:offset]
    if document.connector == "github" and (repo := repo_at(document.text, offset)):
        return f"{repo}, line {before.count(chr(10)) + 1}"
    if document.metadata.get("transcribed_by"):
        return f"vision transcript, line {before.count(chr(10)) + 1}"
    if document.media_type == "application/pdf":
        return f"page {before.count(chr(12)) + 1}"
    return f"line {before.count(chr(10)) + 1}"


def digits(text: str) -> str:
    """Only the digits of `text`, to compare phone numbers however they are written."""
    return re.sub(r"\D", "", text)


def bare_link(url: str) -> str:
    """`url` without scheme, `www.` or trailing slash, lowercased: `github.com/name`."""
    url = re.sub(r"^[a-z][a-z0-9+.-]*://", "", url.strip().lower())
    return url.removeprefix("www.").rstrip("/")


def same_text(a: str, b: str) -> bool:
    """True when `a` and `b` differ only in case, spacing, dashes and punctuation."""
    return _LOOSE.sub("", normalise(a).casefold()) == _LOOSE.sub("", normalise(b).casefold())


def similarity(a: str, b: str) -> float:
    """How alike two texts are, 0 to 100, ignoring word order and layout (`token_set_ratio`)."""
    return fuzz.token_set_ratio(normalise(a).casefold(), normalise(b).casefold())
