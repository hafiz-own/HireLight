# File extraction for the file connector (F-006)

Date: 4 Dec 2026. Scratch runs in the session scratchpad, on bitbyte's real CV (`data/resume.tex`).

## Versions

- pypdf 7.2.0, python-docx 1.2.0 (both already in `pyproject.toml`, D28).
- Tectonic 0.17.0 (`/usr/bin/tectonic`), pdfTeX 3.141592653-2.6-1.40.29 (TeX Live 2026, Arch).

## Compiling the CV

- `tectonic resume.tex` **fails**:
  `error: glyphtounicode:7: Undefined control sequence` ... `the XeTeX engine had an unrecoverable error`.
  Cause: Jake's Resume has `\input{glyphtounicode}` (line 21) and `\pdfgentounicode=1` (line 61), both pdfTeX-only; Tectonic is XeTeX-based.
- `pdflatex -interaction=nonstopmode -halt-on-error resume.tex` works: 1 page, 121 KB.
- Consequence for the Tailor (T-001, D21 "Tectonic by default"): either guard those two lines (e.g. `\ifdefined\pdfgentounicode ... \fi`) in the template, or make TeX Live the default engine. Not decided here; raised with bitbyte.
- First Tectonic run also downloads its bundle (took over 2 minutes here).

## pypdf on the compiled CV

- `PdfReader(...).pages[0].extract_text()`: 3078 characters; contact name, email and phone from `fixtures/contracts/profile.json` all present.
- Blank page (`PdfWriter().add_blank_page(612, 792)`): `extract_text()` returns `''` -> basis for `needs_ocr`.
- Encrypted (`writer.encrypt("pw")`): `reader.is_encrypted` is `True`; `extract_text()` raises `FileNotDecryptedError`.
- Owner-password-only PDFs (`encrypt(user_password="", owner_password="owner")`, RC4-128 and AES-256): open without a password and `extract_text()` works, **but `is_encrypted` is still `True`**. So `is_encrypted` must not be used to skip; catch `FileNotDecryptedError` instead. `cryptography` 51.0.0 is installed (needed for AES).
- Corrupt bytes (`b"%PDF-1.4 garbage"`): `PdfStreamError` (subclass of `PdfReadError` -> `PyPdfError`), and pypdf logs "EOF marker not found".

## python-docx

- A document with a heading, a paragraph and a 1x2 table round-trips: paragraphs `['Experience', 'Built a FastAPI service.']`, table row `['Python', '5 years']`.
- Not a zip: `zipfile.BadZipFile`.

## MCP

- `import langchain.mcp` fails: `ModuleNotFoundError: No module named 'fastmcp'`. MCP connectors are deferred to V-005 (GitHub), which will add the dependency through its plan.
