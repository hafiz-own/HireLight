# Spec F-006: Connector base and file connector

| | |
|---|---|
| Status | Done (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-006 |
| PRD refs | Main PRD section 8 (connectors); Foundation section 2 (connectors), section 5 (F-006 acceptance); Profile vault PV-1, PV-2, PV-7; Orchestrator OR-5 (connector toggles) |
| Contracts touched | None. Uses `SourceDocument` v1 as it is (its `metadata: dict[str, str]` carries the new keys) |
| Decisions | D37; research in `research/notes/2026-12-04_file_extraction.md` |

## Goal

Any component can turn a file or a folder of files into `SourceDocument`s through one connector interface. The user can list the connectors, switch them on or off in `hirelight.toml`, and preview what a connector extracts with `uv run hirelight connectors fetch files <path>`.

## User stories

- As the vault, I call `get_connector("files").fetch("data/master/resume.pdf")` and get a `SourceDocument` with the CV's text, its page count and a content hash, plus a list of anything skipped and why.
- As the vault, I re-fetch a folder later and compare `metadata["sha256"]` to tell unchanged files apart (PV-7).
- As the vault, I see `needs_vision` on an image or `needs_ocr` on a scanned PDF and send it to the vision model myself.
- As a connector author (GitHub in V-005), I add `src/hirelight/connectors/github.py` with a `Connector` subclass and a `CONNECTOR` instance, and it shows up in `hirelight connectors list` without editing any Foundation file.
- As the user, I set `enabled = false` under `[connectors.files]` and no component can use the file connector.

## Behaviour

### Interface (`connectors/base.py`)

- `AuthType = Literal["none", "file", "token", "oauth", "mcp"]`.
- `Capability = Literal["read_files", "read_repos", "write_repo", "send_email", "read_email", "read_drive"]` (main PRD section 8).
- `SkippedItem` (frozen dataclass): `uri: str`, `reason: str`.
- `FetchResult` (dataclass): `documents: list[SourceDocument]`, `skipped: list[SkippedItem]`. This adds skip reasons to the PRD's "`fetch()` returning `SourceDocument`s", because the vault's `IngestReport` must list ignored items with reasons (PV-2).
- `Connector(ABC)`, with class attributes and one abstract method:
  - `name: ClassVar[str]` (pattern `^[a-z][a-z0-9_]*$`, equal to the module name);
  - `description: ClassVar[str]`;
  - `auth_type: ClassVar[AuthType]`;
  - `scopes: ClassVar[tuple[str, ...]] = ()`;
  - `capabilities: ClassVar[frozenset[Capability]]`;
  - `fetch(self, target: str) -> FetchResult`. A target the connector cannot read at all (for files: a path that does not exist) raises `ConnectorError`. A single item that fails becomes a `SkippedItem`, never an exception.
- Outward actions (an `act` method, approvals) are **not** part of F-006 (D37). They come with F-007 and the first sending connector (Gmail).

### Registry (`connectors/registry.py`)

- `discover_connectors() -> list[Connector]` imports each module in the `hirelight.connectors` package except `base` and `registry`. It then takes the module's `CONNECTOR` attribute, which must be a `Connector` instance whose `name` equals the module name. A broken module is skipped with a warning, the same way `discover()` handles components (F-005). The list is sorted by name.
- `enabled_connectors(settings: AppSettings | None = None) -> list[Connector]` filters by `[connectors.<name>] enabled` (default true). Like components, it re-reads `hirelight.toml` on every call.
- `get_connector(name: str, settings: AppSettings | None = None) -> Connector` raises `ConnectorError`:
  - for an unknown name: `Unknown connector 'x'. Available: files`;
  - for a disabled one: `Connector 'files' is disabled in hirelight.toml`.

### Settings (`config.py`)

- `AppSettings` gains `connectors: dict[str, ConnectorSettings]`, where `ConnectorSettings` has `enabled: bool = True`.
- The committed `hirelight.toml` keeps no `[connectors.*]` table, because the default is enabled. Its header comment shows how to switch a connector off.

### File connector (`connectors/files.py`)

`FilesConnector`: `name = "files"`, `auth_type = "file"`, `capabilities = {"read_files"}`, no scopes.

`fetch(target)`:

1. `target` is a path. It must exist, otherwise `ConnectorError("No such file or folder: <path>")`.
2. **File:** read that one file. **Folder:** walk it recursively in sorted order. Skip anything whose name starts with `.`, and anything under a folder that does, silently: hidden files are not reported as skipped. Symlinked folders are not followed.
3. Each file:
   - suffix (lower-cased) not supported: skip with `unsupported file type '.xyz'`;
   - larger than 10 MB (`MAX_FILE_BYTES = 10 * 1024 * 1024`): skip with `larger than 10 MB`;
   - otherwise extract text by type (table below). An extraction error is skipped with a short reason:
     - a corrupt PDF (`pypdf.errors.PyPdfError`): `could not read PDF: <error>`;
     - a PDF that needs a password (`FileNotDecryptedError`): `encrypted PDF (password needed)`. A PDF locked only by an owner password (permission limits) opens without one and is read normally, even though pypdf reports `is_encrypted`;
     - any other unexpected error: `could not read <suffix> file: <error>`, so one file never aborts a fetch;
     - a bad `.docx` (`zipfile.BadZipFile`, `KeyError`, `ValueError`): `could not read .docx: <error>`.
4. Every document gets:
   - `connector="files"`;
   - `name` = the file name;
   - `uri` = the resolved absolute path;
   - `media_type` from the table below;
   - `metadata`: `sha256` (hex of the file bytes) and `size_bytes`, plus `relative_path` when the file came from a folder walk, plus the type-specific keys below. Every value is a string, because the contract's metadata is `dict[str, str]`.

| Suffix | `media_type` | Text | Extra metadata |
|---|---|---|---|
| `.pdf` | `application/pdf` | pypdf `extract_text()` per page, pages joined by a form feed (`\f`) | `page_count`; `needs_ocr="true"` and `empty_pages` (comma-separated 1-based numbers) when any page has no text |
| `.docx` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | python-docx: non-empty paragraphs in order, one per line, then each table row as its cells joined by ` \| `; headers and footers skipped | none |
| `.tex` | `text/x-tex` | The raw source, unchanged | `encoding_errors="true"` if any bytes were replaced |
| `.md` | `text/markdown` | As written | same |
| `.txt` | `text/plain` | As written | same |
| `.png`, `.jpg`, `.jpeg` | `image/png`, `image/jpeg` | `""` | `needs_vision="true"` |

Text files are decoded as UTF-8 (`utf-8-sig`, which drops a BOM) with `errors="replace"`. `encoding_errors` is set when the result contains U+FFFD and the bytes did not already decode cleanly.

The connector never logs document text, only counts and file names, because CVs carry contact details.

### CLI (`hirelight connectors ...`)

- A built-in `connectors` Typer group in `cli.py`. `connectors` is added to the registry's `RESERVED_NAMES`, so no component can take it.
- `hirelight connectors list`: one line per discovered connector, showing its name, `enabled` or `disabled`, its capabilities and its description.
- `hirelight connectors fetch <name> <target>`: runs `get_connector(name).fetch(target)` and prints, for each document, its name, media type, character count and metadata, then the first 300 characters of text. `--full` prints all of the text. Skipped items are printed as `skipped: <uri>: <reason>`.
  - A `ConnectorError` prints one line and exits 1.
  - Exit 0 otherwise, even when some files were skipped.

### Fixtures and repository rules

- `fixtures/master/resume.tex`: a copy of `data/resume.tex` (bitbyte's real Jake's Resume CV, D32), with trailing whitespace trimmed by the pre-commit hook (no effect on the output).
- `fixtures/master/resume.pdf`: compiled once from it with `pdflatex` (TeX Live), committed. Tectonic cannot compile Jake's template as written: `\input{glyphtounicode}` and `\pdfgentounicode=1` are pdfTeX-only and Tectonic runs XeTeX (verified 4 Dec 2026, note `research/notes/2026-12-04_file_extraction.md`). That matters for the Tailor's default engine (T-001), not for F-006.
- `.gitignore` keeps `*.pdf` but adds `!fixtures/**/*.pdf`. The pre-commit `block-private-files` hook's regex no longer matches PDFs under `fixtures/`.
- CLAUDE.md section 2, step 7 becomes "Never commit `.env`, `data/`, tokens or generated PDFs (except the committed CV fixture under `fixtures/`, D37)". The section 9 layout line for `fixtures/master/` mentions the PDF.
- The `.docx`, image and scanned-PDF test inputs are built at test time in `tmp_path`:
  - the `.docx` with python-docx (a heading, paragraphs and a table);
  - a 1x1 PNG from a short byte string;
  - a blank-page PDF with pypdf's `PdfWriter`;
  - an encrypted PDF.

## Edge cases and errors

- **Missing target:** `ConnectorError`; the CLI prints it and exits 1.
- **Empty folder, or only hidden files:** an empty `FetchResult`.
- **Mixed folder:** good files become documents; unsupported, oversized and broken files are listed in `skipped`. The call never fails because of one file.
- **Scanned PDF** (every page empty): one document with `text` of only form feeds, plus `needs_ocr="true"`.
- **Encrypted PDF:** skipped with `encrypted PDF (password needed)`; owner-password-only PDFs are read. Passwords are out of scope.
- **Upper-case suffix** (`CV.PDF`): handled like `.pdf`.
- **Same file reached twice** (a file target inside a folder that is fetched again later): no dedupe in the connector. The vault uses `sha256`.
- **Broken connector module:** skipped with a warning; the others keep working.
- **Disabled connector:** `get_connector` raises, and `connectors fetch` exits 1 with the message.
- **Unit tests** use only committed fixtures and files in `tmp_path`, and never the real `data/` folder.

## Out of scope

- Outward actions and the `act()` method (F-007 and Gmail, D37).
- GitHub, Gmail, Drive and LinkedIn-export connectors (their own specs).
- MCP connectors through `langchain.mcp.MCPAdapter`. `import langchain.mcp` currently fails because it needs `fastmcp`, which is not installed; this is deferred to V-005, the first spec that needs it.
- OCR and vision: the connector only flags pages and images; the vault calls the model.
- A folder allowlist (D37); the user picks the path.
- Parsing LaTeX structure: the vault's job (V-001).
- Password-protected PDFs, `.doc` (old Word), `.rtf`, `.odt`, `.html`.
- Storing fetched documents: the vault decides what to keep.

## Judgment criteria

- Foundation section 5: "A PDF, a .tex and a .docx fixture become `SourceDocument`s". Checked by tests.
- PV-1 (file types) and PV-2 (skipped items carry reasons). Checked by tests.
- OR-5 (connector toggles): a toggle in `hirelight.toml` is seen without a restart. Checked by a test.

## Acceptance checks

- [x] `uv run pytest tests/connectors/test_files.py`, covering:
  - **PDF:** `fixtures/master/resume.pdf` gives one document with `media_type="application/pdf"`, `page_count="1"`, no `needs_ocr`, text containing the contact name and email read from `fixtures/contracts/profile.json`, and `sha256` equal to `hashlib.sha256` of the file;
  - **.tex:** `fixtures/master/resume.tex` gives `text` equal to the file's content and `media_type="text/x-tex"`;
  - **.docx:** a python-docx file built in `tmp_path` gives its heading, paragraphs and a table row as `Python | 5 years`, in order;
  - `.md` and `.txt` read as written; a file with invalid UTF-8 is read with `encoding_errors="true"`;
  - a PNG gives `text=""` and `needs_vision="true"`;
  - a blank-page PDF gives `needs_ocr="true"` and `empty_pages="1"`; an encrypted PDF and a corrupt PDF are skipped with reasons, an owner-password-only PDF is read, and an unexpected extractor error skips only that file;
  - a folder with good, unsupported, oversized (size faked by monkeypatching `MAX_FILE_BYTES`), hidden and nested files gives the right documents (with `relative_path`), the right skipped items, and no hidden files in either list;
  - `CV.PDF` is handled as a PDF;
  - a missing path raises `ConnectorError`;
  - every document validates as `SourceDocument` and every metadata value is a string.
- [x] `uv run pytest tests/connectors/test_connector_registry.py`:
  - `discover_connectors()` finds `files`;
  - a temp module added to `hirelight.connectors.__path__` with a valid `CONNECTOR` appears without editing Foundation files;
  - broken modules are skipped with a warning: an import error, no `CONNECTOR`, the wrong type, or a name that does not match;
  - `[connectors.files] enabled = false` removes it from `enabled_connectors()`, and `get_connector("files")` raises the disabled message;
  - re-enabling it in the same process brings it back (OR-5);
  - an unknown name raises with the list of available connectors.
- [x] `uv run pytest tests/test_cli.py tests/test_registry.py` (connectors CLI):
  - `connectors list` shows `files  enabled  read_files ...`;
  - `connectors fetch files fixtures/master/resume.tex` prints the name, media type and a text preview with exit 0;
  - `--full` prints the whole text;
  - a missing path, an unknown connector and a disabled connector exit 1 with one line;
  - a component named `connectors` is skipped as reserved.
- [x] `git check-ignore fixtures/master/resume.pdf` prints nothing (the file can be committed), while `git check-ignore data/x.pdf` and `git check-ignore out.pdf` still match. `uv run pre-commit run --all-files` passes with the PDF staged.
- [x] Manual: `uv run hirelight connectors fetch files fixtures/master/resume.pdf` shows the CV text, and `uv run hirelight connectors fetch files fixtures/master` lists both CV files.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all defaults (D37).
