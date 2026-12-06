# Plan F-006: Connector base and file connector

## Context

Spec `specs/foundation/F-006-connectors-base/spec.md` (approved by asking for the plan, 4 Dec 2026; D37; research `research/notes/2026-12-04_file_extraction.md`). The vault, Tailor and Scout need one way to turn files into `SourceDocument`s, and later connectors (GitHub, Gmail) need an interface and registry to plug into. Shape: plain Python (D27). Branch: `spec/F-006-connectors-base` (from `main`, which includes F-005).

First step after approval: copy this plan to `specs/foundation/F-006-connectors-base/plan.md`, mark the spec Approved, and write `tasks.md`.

## Verified before planning (scratch runs, 4 Dec 2026)

- **pdflatex compiles `data/resume.tex`:** 1 page, 121 KB. Tectonic fails on `glyphtounicode`.
- **pypdf 7.2.0:**
  - text extraction finds the contact name, email and phone;
  - a blank page gives `''`;
  - encrypted PDFs report `is_encrypted`, and extracting from them raises `FileNotDecryptedError`;
  - corrupt files raise `PdfStreamError`, a subclass of `PyPdfError`.
- **python-docx 1.2.0:** paragraphs and table rows come back in order. A file that is not a docx raises `zipfile.BadZipFile`.
- **`ComponentGroup`:** a group added with `root.add_typer(sub, name="connectors")` appears in `typer.main.get_command(root).commands`. So the F-005 rule that built-ins skip `hirelight.toml` covers `connectors` too.
- **`.gitignore`:** `*.pdf` plus `!fixtures/**/*.pdf` stops ignoring `fixtures/master/resume.pdf` while `data/x.pdf` and `out.pdf` stay ignored (checked with `git check-ignore -v` in a scratch repo).
- **`pkgutil.iter_modules(package.__path__)`** lists the package's module files, which is how connectors will be discovered.

## Files

| File | Change |
|---|---|
| `src/hirelight/connectors/__init__.py` | New: docstring, re-exports `Connector`, `ConnectorError`, `FetchResult`, `SkippedItem`, `discover_connectors`, `enabled_connectors`, `get_connector` |
| `src/hirelight/connectors/base.py` | New: `AuthType`, `Capability`, `SkippedItem`, `FetchResult`, `ConnectorError`, `Connector` |
| `src/hirelight/connectors/registry.py` | New: `discover_connectors`, `enabled_connectors`, `get_connector` |
| `src/hirelight/connectors/files.py` | New: `FilesConnector`, `CONNECTOR`, extractors |
| `src/hirelight/config.py` | `ConnectorSettings`; `AppSettings.connectors` |
| `src/hirelight/registry.py` | `RESERVED_NAMES` gains `"connectors"` |
| `src/hirelight/cli.py` | `connectors` Typer group: `list`, `fetch` |
| `hirelight.toml` | Header comment shows `[connectors.<name>] enabled = false` |
| `fixtures/master/resume.tex`, `fixtures/master/resume.pdf` | New: copy of `data/resume.tex`; PDF compiled with `pdflatex` in the scratchpad, then copied |
| `.gitignore` | Add `!fixtures/**/*.pdf` after `*.pdf` |
| `.pre-commit-config.yaml` | `block-private-files` regex: `(^\.env$\|^data/\|^(?!fixtures/).*\.pdf$)` |
| `CLAUDE.md` | Section 2 step 7 and the section 9 `fixtures/master/` line (D37) |
| `tests/connectors/conftest.py` | New fixtures: `make_docx`, `make_png`, `make_pdf` (blank or encrypted), `make_connector` (temp module factory), paths of the CV fixtures |
| `tests/connectors/test_files.py`, `tests/connectors/test_connector_registry.py` | New |
| `tests/test_cli.py` | Connectors CLI tests |
| `tests/test_registry.py` | Add `connectors` to the reserved-name parametrize |
| `tests/test_config.py` | `AppSettings` reads `[connectors.files] enabled` |

## Code

### `connectors/base.py`

```python
AuthType = Literal["none", "file", "token", "oauth", "mcp"]
Capability = Literal[
    "read_files", "read_repos", "write_repo", "send_email", "read_email", "read_drive"
]


class ConnectorError(Exception):
    """A connector cannot run: unknown, disabled, or its target cannot be read at all."""


@dataclass(frozen=True)
class SkippedItem:
    """One item a connector did not turn into a document, and why."""

    uri: str
    reason: str


@dataclass
class FetchResult:
    """Documents a fetch produced, plus the items it skipped."""

    documents: list[SourceDocument] = field(default_factory=list)
    skipped: list[SkippedItem] = field(default_factory=list)


class Connector(ABC):
    """A source of `SourceDocument`s. Subclasses set the class attributes and `fetch`."""

    name: ClassVar[str]
    description: ClassVar[str]
    auth_type: ClassVar[AuthType]
    scopes: ClassVar[tuple[str, ...]] = ()
    capabilities: ClassVar[frozenset[Capability]]

    @abstractmethod
    def fetch(self, target: str) -> FetchResult:
        """Read `target`; one failing item is skipped, an unreadable target raises."""
```

### `connectors/registry.py`

- `_load(module_name) -> Connector`: imports `hirelight.connectors.<module_name>` and takes its `CONNECTOR`. It must be a `Connector` whose `name` matches the module name, otherwise `ValueError` with the reason.
- `discover_connectors()`:
  - loops over `pkgutil.iter_modules(hirelight.connectors.__path__)`, skipping `base`, `registry` and packages;
  - wraps `_load` in `try/except Exception` and logs a warning `Skipping connector '<name>': <reason>`, the same pattern as `hirelight.registry.discover`;
  - returns the connectors sorted by name.
- `enabled_connectors(settings=None)`: `settings or AppSettings.load()`, then filters by `settings.connectors.get(c.name, ConnectorSettings()).enabled`.
- `get_connector(name, settings=None)`:
  - finds the name in `discover_connectors()`;
  - an unknown name raises `ConnectorError(f"Unknown connector '{name}'. Available: {', '.join(names) or 'none'}")`;
  - a disabled one raises `ConnectorError(f"Connector '{name}' is disabled in hirelight.toml")`.
- I'm not sharing a discovery helper with `hirelight.registry`. Components are folders and connectors are modules, so a shared helper would need more parameters than it saves lines.

### `connectors/files.py`

- Constants:
  - `MAX_FILE_BYTES = 10 * 1024 * 1024`;
  - `MEDIA_TYPES: dict[str, str]`, mapping each suffix to its media type (spec table);
  - `_TEXT_SUFFIXES = {".tex", ".md", ".txt"}`, `_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}`.
- `class _Unreadable(Exception)`: an extractor raises it with the skip reason.
- Extractors take `data: bytes` and return `(text, extra_metadata)`. They work on bytes so the file is read once and hashed once.
  - `_read_text(data)`:
    - `try: data.decode("utf-8-sig")`;
    - `except UnicodeDecodeError`: decode with `errors="replace"` and return `{"encoding_errors": "true"}`.
  - `_read_pdf(data)`:
    - `PdfReader(io.BytesIO(data))`; `PyPdfError` raises `_Unreadable(f"could not read PDF: {e}")`;
    - `reader.is_encrypted` raises `_Unreadable("encrypted PDF")`;
    - gets the page texts, then sets `page_count`, plus `needs_ocr` and `empty_pages` when any page is blank;
    - joins the pages with `"\f"`.
  - `_read_docx(data)`:
    - `Document(io.BytesIO(data))`;
    - `(BadZipFile, KeyError, ValueError)` raise `_Unreadable(f"could not read .docx: {e}")`;
    - returns the non-empty paragraph texts, then `" | ".join(cell.text for cell in row.cells)` for each table row.
  - `_read_image(data)`: returns `"", {"needs_vision": "true"}`.
- `_EXTRACTORS: dict[str, Callable[[bytes], tuple[str, dict[str, str]]]]` maps each suffix to its extractor.
- `_files_under(folder) -> list[Path]`:
  - `sorted(p for p in folder.rglob("*") if p.is_file() and not _hidden(p.relative_to(folder)))`;
  - `_hidden(rel)` checks `any(part.startswith(".") for part in rel.parts)`;
  - `rglob` does not follow symlinked folders by default in Python 3.14.
- `FilesConnector.fetch(target)`:
  - `path = Path(target).expanduser()`; missing raises `ConnectorError`;
  - a file gives `[path]` with `root = None`; a folder gives `_files_under(path)` with `root = path`;
  - each file goes through `self._document(file, root)` → `SourceDocument | SkippedItem`, appended to the right list;
  - logs one info line with the document and skip counts, never any text.
- `_document(file, root)`:
  - an unsupported suffix gives `SkippedItem(uri, f"unsupported file type '{suffix}'")`;
  - `file.stat().st_size > MAX_FILE_BYTES` gives `SkippedItem(uri, "larger than 10 MB")`;
  - reads the bytes once and runs the extractor; `_Unreadable` becomes a `SkippedItem`;
  - builds the `SourceDocument`. Metadata is `sha256`, `size_bytes`, `relative_path` (as a POSIX path) when `root` is set, plus the extractor's extras.
- `CONNECTOR = FilesConnector()`.

### `config.py`

- `ConnectorSettings(BaseModel)`: `enabled: bool = True`.
- `AppSettings.connectors: dict[str, ConnectorSettings] = {}`.

### `cli.py`

- `connectors_app = typer.Typer(help="List connectors and preview what they extract.", no_args_is_help=True)`, added in `build_app()` with `root.add_typer(connectors_app, name="connectors")`.
- `connectors list`:
  - loads `AppSettings` once (a `ConfigError` prints one line and exits 1);
  - prints one line per connector from `discover_connectors()`: `f"{c.name:<12}{state:<10}{','.join(sorted(c.capabilities)):<16}{c.description}"`.
- `connectors fetch NAME TARGET [--full]`:
  - `get_connector(name).fetch(target)`; a `ConnectorError` prints one line to stderr and exits 1;
  - for each document, prints `name  media_type  N chars`, then `  key=value` for each metadata key in sorted order, then the text: 300 characters, or all of it with `--full`;
  - prints the skipped items last.

## Contracts touched

None (`SourceDocument` v1 unchanged).

## Tests

**Fixtures** (`tests/connectors/conftest.py`; exposed as fixtures, never imported):

- `cv_tex`, `cv_pdf`: paths under `fixtures/master/`.
- `contact`: name and email from `fixtures/contracts/profile.json`.
- `make_docx(path)`: heading `Experience`, paragraph `Built a FastAPI service.`, an empty paragraph, and a table row `Python | 5 years`.
- `make_png(path)`: a valid 1x1 PNG from a bytes literal.
- `make_pdf(path, encrypted=False)`: a `PdfWriter` blank page.
- `make_connector(name, source)`: writes a temp module into a folder appended to `hirelight.connectors.__path__` (monkeypatch), calls `importlib.invalidate_caches()`, and drops the module from `sys.modules` at teardown.
- Tests that touch `hirelight.toml` use the F-005 `isolated` fixture.

`tests/connectors/test_files.py`

| Test | Proves |
|---|---|
| `test_cv_pdf` | media type, `page_count == "1"`, no `needs_ocr`, contact name and email in the text, `sha256` matches `hashlib` |
| `test_cv_tex_is_raw` | text equals the file, `text/x-tex` |
| `test_docx_paragraphs_then_tables` | `"Experience\nBuilt a FastAPI service.\nPython \| 5 years"` |
| `test_md_and_txt` | read as written |
| `test_invalid_utf8_flagged` | `encoding_errors == "true"`, U+FFFD in the text |
| `test_png_needs_vision` | |
| `test_blank_pdf_needs_ocr` | `needs_ocr`, `empty_pages == "1"` |
| `test_encrypted_and_corrupt_pdf_skipped` | reasons `encrypted PDF`, `could not read PDF:` |
| `test_bad_docx_skipped` | |
| `test_folder_walk` | nested good files with `relative_path`; unsupported and oversized files (`MAX_FILE_BYTES` monkeypatched small) skipped with reasons; `.hidden.md` and `.git/x.md` in neither list; sorted order |
| `test_uppercase_suffix` | `CV.PDF` |
| `test_missing_path_raises` | `ConnectorError` |
| `test_documents_are_valid_contracts` | `SourceDocument.model_validate(d.model_dump())`, every metadata value a `str` |

`tests/connectors/test_connector_registry.py`:

- `test_discovers_files`;
- `test_new_connector_module_appears`;
- `test_broken_connectors_skipped` (parametrized: import error, no `CONNECTOR`, wrong type, name mismatch; plus a caplog warning);
- `test_disabled_connector`, `test_toggle_without_restart`, `test_unknown_connector_lists_available`.

`tests/test_cli.py` (added):

- `test_connectors_list`;
- `test_connectors_fetch_preview`;
- `test_connectors_fetch_full`;
- `test_connectors_fetch_errors` (parametrized: missing path, unknown, disabled; exit 1, one line).

`tests/test_registry.py`: the `_BROKEN_MANIFESTS` reserved case gains `connectors`.

`tests/test_config.py`: `test_app_settings_reads_connectors`.

## New dependencies

None (pypdf, python-docx already installed, D28).

## Order of work

1. Plan copy, spec Approved, `tasks.md`.
2. Fixtures and repo rules:
   - copy the `.tex`;
   - compile the PDF in the scratchpad with `pdflatex -interaction=nonstopmode -halt-on-error` and copy `resume.pdf` in;
   - update `.gitignore`, the hook and CLAUDE.md;
   - verify with `git check-ignore`.
3. `config.py` + `test_config.py`.
4. `base.py`, `registry.py` + `test_registry.py` (red, then green).
5. `files.py` + `test_files.py` (red, then green).
6. CLI `connectors` group + `test_cli.py`; reserved name.
7. Full suite, ruff, format, pre-commit with the PDF staged; manual fetches.
8. Commits:
   - docs: D37, research note, resources, spec, plan, tasks, CLAUDE.md;
   - `feat(foundation): connector base, registry and file connector` with the fixtures.

## Verification

- `uv run pytest tests/connectors tests/test_cli.py tests/test_registry.py tests/test_config.py -v`
- `git check-ignore fixtures/master/resume.pdf` (no output); `git check-ignore data/x.pdf out.pdf` (both listed)
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`
- Manual:
  - `uv run hirelight connectors list`;
  - `uv run hirelight connectors fetch files fixtures/master/resume.pdf`;
  - `uv run hirelight connectors fetch files fixtures/master`.

## Risks

- **pypdf layout:** the extracted text may join words oddly on Jake's two-column header lines. That's fine: the vault's LLM reads it, and the test checks only the name and email.
- **PDF noise:** pypdf logs warnings for corrupt PDFs ("EOF marker not found"). This is harmless and goes through the masked logger.
- **Re-compiling:** recompiling the PDF changes its bytes (timestamps). The fixture is compiled once; tests hash the committed file, not a fixed value.
