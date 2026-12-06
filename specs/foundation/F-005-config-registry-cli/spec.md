# Spec F-005: Config, registry and CLI

| | |
|---|---|
| Status | Done (4 Dec 2026) |
| Component | foundation (`prd/00-foundation.md`) |
| Spec ID | F-005 |
| PRD refs | Foundation section 2 (config, registry, CLI, logging), section 3 (component contract), section 6 (done-criterion), FD-4 to FD-8; Orchestrator OR-1, OR-5 |
| Contracts touched | None. `ComponentManifest` lives in `registry.py` (Foundation PRD section 2). It is product wiring, not data exchanged between components, so it has no `schema_version` and is not exported to `contracts/schemas/` |
| Decisions | D35 |

## Goal

A component becomes part of HireLight when someone adds its folder and manifest. `uv run hirelight --help` lists only the enabled components, and switching one off in `hirelight.toml` takes effect without code changes. Two new commands help the user: `hirelight doctor` says what in their setup is broken and how to fix it, and `hirelight delete-my-data` wipes their data safely. Log lines never show emails, phone numbers or CNICs.

## User stories

- As a component author, I add `src/hirelight/components/<name>/` with `__init__.py` and `manifest.py`, and my commands show up as `uv run hirelight <name> ...` without editing any Foundation file.
- As the user, I set `enabled = false` under `[components.tailor]` in `hirelight.toml`, and the Tailor disappears from `--help`.
- As the Orchestrator (later), I call `enabled_components()` again after the user toggles a component in Settings, and I get the new list without a restart (OR-1, OR-5).
- As the user, I run `uv run hirelight doctor` and see one line per check, each ok, warn or fail with a fix.
- As the user, I run `uv run hirelight delete-my-data`, see what will go, type the confirmation phrase, and everything in my data folder is gone.

## Behaviour

### Settings (`config.py`, `hirelight.toml`)

- `LLMSettings` and `StorageSettings` do not change. Secrets and machine-specific values stay in `.env`.
- New `AppSettings(BaseSettings)`, read **only** from `hirelight.toml`. It uses pydantic-settings' `TomlConfigSettingsSource`, with keyword arguments taking priority, and does not read env vars or `.env`:
  - `components: dict[str, ComponentSettings]`. `ComponentSettings` has `enabled: bool = True`.
  - `tex: TexSettings`. `TexSettings` has `engine: Literal["tectonic", "texlive"] = "tectonic"`.
- The file's location comes from env var `HIRELIGHT_CONFIG`, default `hirelight.toml` in the current folder. `AppSettings.load(path: Path | None = None)` reads that path, or the given one, which lets tests point at a file in `tmp_path`.
- A missing file gives the defaults: every discovered component enabled, engine `tectonic`.
- `hirelight.toml` is committed at the repo root with no secrets. It holds a comment header and `[tex] engine = "tectonic"`, and no `[components.*]` tables yet, because no components exist.
- `.env.example` gains a commented `# HIRELIGHT_CONFIG=hirelight.toml`.
- Other sections (connectors, schedule, salary floor) arrive with the specs that need them.

### Registry (`registry.py`)

`ComponentManifest` (Pydantic, `extra="forbid"`):

| Field | Type | Meaning |
|---|---|---|
| `name` | `str`, pattern `^[a-z][a-z0-9_]*$` | Must equal the folder name; also the CLI group name |
| `description` | `str` | One line shown in `--help` |
| `version` | `str` | The component's own version, e.g. `"0.1.0"` |
| `requires_contracts` | `list[str]` | Contract class names it reads or writes, e.g. `["Profile", "JobPosting"]` |
| `connectors` | `list[str]` | Connector names it uses (empty until F-006) |
| `cli` | `str` | Dotted path `"package.module:attr"` to its `typer.Typer` app |
| `api` | `str \| None` | Dotted path to its `api` module or object |
| `subagent` | `str \| None` | Dotted path to its `as_subagent` factory |

Functions:

- `load_entry(path: str) -> object`: imports `package.module` and returns `attr`. A malformed path or a failed import raises `EntryPointError`, naming the path.
- `discover() -> list[ComponentManifest]`: walks the folders in `hirelight.components.__path__` that contain `__init__.py` and `manifest.py`, imports `hirelight.components.<folder>.manifest`, and reads its `MANIFEST`. It returns all valid manifests sorted by name and imports only `manifest.py` files, never `cli`, `api` or `subagent` targets.
- `enabled_components(settings: AppSettings | None = None) -> list[ComponentManifest]`: the result of `discover()` filtered by `settings.components[name].enabled` (missing entry means enabled). With no settings given it calls `AppSettings.load()` each time, so a toggle in `hirelight.toml` shows on the next call (OR-5).
- `src/hirelight/components/__init__.py` is created, empty, so the package exists before the first component.

### CLI (`cli.py`)

- `build_app() -> typer.Typer` builds the root app; the module-level `app = build_app()` stays the `[project.scripts]` entry.
- The root group lists `doctor`, `delete-my-data` and one group per **enabled** component, with the manifest's description as its help. A component's `cli` target is imported only when that component's command runs. `--help` uses the manifest alone, so it stays fast and a broken component CLI cannot break `--help`.
- Running a discovered but disabled component prints `Component '<name>' is disabled in hirelight.toml. Set enabled = true under [components.<name>] to use it.` and exits 2.
- The root callback calls `setup_logging()` before any command runs.
- `--version` keeps working as in F-001.

### `hirelight doctor`

Runs seven checks in this order. Each prints one line: `[ok]`, `[warn]` or `[fail]`, the check name, a short result, and for warn or fail a `fix:` hint. The command exits 1 if any check fails and 0 otherwise. HTTP uses stdlib `urllib.request` with a 5 s timeout. Output never contains the API key (FD-4).

| # | Check | ok when | Otherwise | Fix hint |
|---|---|---|---|---|
| 1 | Python | `sys.version_info >= (3, 14)` | fail | `uv python install 3.14` |
| 2 | uv | `uv` on `PATH` | warn | link to uv install docs |
| 3 | `.env` keys | `LLM_MODEL` and `LLM_API_KEY` are set (env or `.env`) | fail, naming the missing keys | `cp .env.example .env` and fill them in |
| 4 | OmniRoute | `GET {LLM_BASE_URL}/models` with `Authorization: Bearer <key>` returns 200 | fail (unreachable, or non-200 with its status) | start OmniRoute or fix `LLM_BASE_URL` |
| 5 | Ollama | `EMBEDDINGS_MODEL` starts with `ollama:`, `GET {OLLAMA_BASE_URL}/api/tags` returns 200, and the model is listed, with or without `:latest` | warn (only `search()` needs it); a non-Ollama embeddings model gives ok "not using Ollama" | `ollama serve` or `ollama pull <model>` |
| 6 | TeX engine | the engine from `hirelight.toml` runs: `tectonic --version` or, for `texlive`, `pdflatex --version` | warn (only the Tailor needs it) | install hint for that engine |
| 7 | Data folder | `HIRELIGHT_DATA_DIR` can be created and a temp file written and removed in it | fail | fix permissions or `HIRELIGHT_DATA_DIR` |

When check 3 fails, check 4 is reported as fail with the result "skipped: no API key or model".

### `hirelight delete-my-data`

1. Resolves `HIRELIGHT_DATA_DIR`. It **refuses** (exit 1, nothing deleted) when the resolved path is:
   - the filesystem root;
   - the home folder;
   - the current folder, or one of its parents;
   - any folder containing `.git` or `pyproject.toml`.
2. If the folder is missing or empty, it prints `Nothing to delete in <path>.` and exits 0.
3. Lists the top-level entries (files and folders) that will be deleted.
4. Asks the user to type `delete my data`. Any other answer prints `Cancelled. Nothing was deleted.` and exits 1. `--yes` skips the prompt.
5. Deletes everything inside the folder and keeps the empty folder. Symlinks are removed as links; their targets are never followed or touched.
6. Prints what was deleted, then two notes:
   - LangSmith traces are not deleted; remove them in LangSmith.
   - `.env`, `hirelight.toml` and the committed fixtures in `fixtures/` (D32) are not touched.

### Logging (`log.py`)

The module is named `log.py` so it does not read like the stdlib `logging` module.

- `mask_pii(text: str) -> str` replaces each match with a placeholder:
  - emails become `<email>`;
  - Pakistani phone numbers become `<phone>`: `+92 3xx xxxxxxx`, `92 3xx...` and `03xx-xxxxxxx` / `03xxxxxxxxx`, with spaces or dashes allowed between groups;
  - CNICs become `<cnic>`: `12345-1234567-1` and the same 13 digits without dashes.
- `PIIMaskingFilter(logging.Filter)` formats the record first (`record.getMessage()`), masks the result into `record.msg`, and sets `record.args = ()`, so values passed as log arguments are masked too. It also masks the formatted exception text.
- `setup_logging(level: str = "INFO") -> None` installs one stderr handler on the root logger with the filter attached **to the handler**, so records from every child logger (`hirelight.*`, `langchain`, ...) pass through it. Calling it twice does not add a second handler.
- Masking LangSmith traces is deferred to F-008 (D35).

## Edge cases and errors

- **Broken manifest.** The manifest fails to import, has no `MANIFEST`, `MANIFEST` is not a `ComponentManifest`, or its `name` differs from the folder. That component is skipped with a warning on stderr naming the folder and the reason; every other component and the CLI keep working.
- **Duplicate names** cannot happen once the name must match its folder; the name check covers it.
- **Reserved names.** A manifest named `doctor` or `delete_my_data` is skipped with a "reserved name" warning. The name pattern already rules out `delete-my-data`.
- **Unknown component in `hirelight.toml`.** A `[components.x]` table for a component that does not exist is ignored.
- **Invalid `hirelight.toml`.** A TOML syntax error, or a bad value such as `engine = "miktex"`, stops the CLI with one line naming the file and the problem, not a traceback.
- **Broken component CLI.** A component's `cli` path fails to import when its command runs: the error names the component and the dotted path, and exits 1.
- **No components installed** (the state after this spec): `--help` shows only `doctor` and `delete-my-data`.
- **doctor with no `.env`.** It does not crash; check 3 fails and names the missing keys.
- **delete-my-data with an unset `HIRELIGHT_DATA_DIR`.** It uses `./data`, the same default as `StorageSettings`.
- **Test isolation.** Unit tests never read the real `hirelight.toml`, `.env` or `data/`, and never open a network connection, not even to localhost. HTTP and subprocess calls are faked.

## Out of scope

- Settings sections beyond `components` and `tex`: connectors (F-006), models stay in `.env`, schedule and salary floor go with the components that need them.
- A `hirelight components` list command, and writing `hirelight.toml` from the CLI. The Orchestrator's Settings page writes toggles later (O-005).
- Connector toggles (OR-5's connector half) come with F-006.
- Masking PII in LangSmith traces (F-008).
- Deleting LangSmith traces or anything outside the data folder.
- Doctor checking that `LLM_MODEL` appears in OmniRoute's model list (auto-routing names may not be listed).
- Loading third-party components through Python entry points. Discovery is the `hirelight.components` package only.

## Judgment criteria

- Foundation done-criterion: a new dummy component, added by creating only its folder (`__init__.py`) and `manifest.py`, appears in the CLI. Checked by a test.
- FD-4: doctor output never contains the key. FD-5: masked logs. FD-6: only enabled components in the CLI. FD-7: seven checks. FD-8: confirmation and safe deletion.
- OR-5 groundwork: a toggle in `hirelight.toml` is seen without restarting the process.

Measured by the tests below.

## Acceptance checks

- [x] `uv run pytest tests/test_registry.py::test_dummy_component_appears_in_cli`: **Foundation done-criterion.** The `make_component` fixture creates `<tmp_path>/components/dummy/__init__.py` (empty) and `manifest.py` next to it. The manifest defines `MANIFEST` and a small Typer app with a `hello` command, and `cli` points at `hirelight.components.dummy.manifest:app`. The fixture adds that folder to `hirelight.components.__path__` with monkeypatch. `build_app()` `--help` then shows `dummy` and its description, and `dummy hello` runs with exit 0. No Foundation file is edited.
- [x] `uv run pytest tests/test_registry.py`, also covering:
  - a disabled component (`enabled = false` in a temp `hirelight.toml`) is absent from `enabled_components()` and from `--help`, and running it prints the "disabled in hirelight.toml" message with exit 2;
  - **toggle without restart:** in one process, `enabled_components()` before and after rewriting the temp toml returns different lists (OR-5);
  - **lazy loading:** after `--help`, the dummy's separate `cli.py` module is not in `sys.modules`; after running its command, it is;
  - broken manifests are skipped with a warning while the CLI still runs, covering an import error, no `MANIFEST`, a name not matching the folder, and a reserved name;
  - `load_entry` returns the attribute for a good path and raises `EntryPointError` for a malformed path and for a missing module;
  - with no components on the path, `--help` lists only `doctor` and `delete-my-data`.
- [x] `uv run pytest tests/test_config.py`: `AppSettings.load(missing_path)` gives the defaults; a temp toml sets `enabled` and `engine`; `engine = "miktex"` raises a validation error; `HIRELIGHT_CONFIG` picks the file; the earlier `LLMSettings` tests still pass unchanged.
- [x] `uv run pytest tests/test_doctor.py`, with `urlopen`, `shutil.which` and `subprocess.run` faked:
  - all seven checks ok: exit 0, seven lines in order;
  - OmniRoute unreachable: `[fail]` with a fix, exit 1;
  - Ollama down or model not pulled: `[warn]`, exit 0; the model name is accepted with and without `:latest`;
  - TeX engine missing: `[warn]`; `texlive` checks `pdflatex`;
  - missing `.env` keys: check 3 fails naming them, check 4 reports skipped;
  - data folder not writable: `[fail]`;
  - the `LLM_API_KEY` value never appears in the output.
- [x] `uv run pytest tests/test_delete_my_data.py`:
  - `--yes` empties a temp data folder and keeps the folder;
  - a wrong phrase deletes nothing and exits 1;
  - the right typed phrase deletes;
  - a missing folder prints "Nothing to delete" and exits 0;
  - a file next to the data folder survives;
  - a symlink inside the data folder pointing to an outside file is removed while the outside file is untouched;
  - `HIRELIGHT_DATA_DIR` set to the home folder, `/`, the current folder, or a folder with `pyproject.toml` is refused with nothing deleted;
  - the output mentions LangSmith traces.
- [x] `uv run pytest tests/test_log.py`, with planted values on a `logging.getLogger("hirelight.anything")` logger after `setup_logging()`:
  - an email, `+92 300 1234567`, `0300-1234567` and the CNIC `12345-1234567-1` are masked in the message, in `%s` arguments and in exception text;
  - ordinary numbers such as a year (`2026`) and a version (`3.14`) are left alone;
  - calling `setup_logging()` twice leaves one handler.
- [x] `uv run pytest -m live tests/test_doctor_live.py`: real `doctor` against the local OmniRoute (:20128) and Ollama (:11434) reports checks 4 and 5 as ok.
- [x] Manual: `uv run hirelight --help` lists `doctor` and `delete-my-data`; `uv run hirelight doctor` prints seven lines on this machine.
- [x] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files` pass.

## Open questions

None. Interview answers (4 Dec 2026): all defaults (D35). The gaps D35 left open (warn or fail per doctor check, the `delete-my-data` guard list, `HIRELIGHT_CONFIG`, exit 2 for a disabled component, `log.py`) were approved with the plan and are recorded as D36.
