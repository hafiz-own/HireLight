# Plan F-005: Config, registry and CLI

## Context

Spec `specs/foundation/F-005-config-registry-cli/spec.md` (approved by asking for the plan, 4 Dec 2026; D35). Foundation still lacks four pieces:

- a way for components to plug into the product (registry + CLI);
- `hirelight.toml` settings, holding the component toggles and the TeX engine;
- `doctor` (FD-7) and `delete-my-data` (FD-8);
- PII-masked logging (FD-5).

This spec also delivers Foundation's done-criterion: a new component made of only a folder and a manifest shows up in the CLI. Shape: plain Python (D27). Branch: `spec/F-005-config-registry-cli`.

First step after approval: copy this plan to `specs/foundation/F-005-config-registry-cli/plan.md`, mark the spec Approved, and write `tasks.md`.

## Verified before planning (scratch runs in the scratchpad, 4 Dec 2026)

Installed versions: pydantic-settings 2.16.4, typer 0.29.3 (it ships its own copy of click as `typer._click`), Python 3.14.10.

**TOML-only settings.** `settings_customise_sources` returns `(init_settings,)`, and `cls(**TomlConfigSettingsSource(cls, toml_file=path)())`:

- reads the file;
- gives the defaults when the file is missing;
- ignores env vars (a `TEX` env var had no effect).

A TOML syntax error raises `tomllib.TOMLDecodeError` and a bad engine raises a pydantic `ValidationError`. Both are subclasses of `ValueError`.

**Lazy CLI group.** A `TyperGroup` subclass works:

- `list_commands` appends component names;
- `get_command` returns a placeholder `TyperCommand(name, help=description)` for the help list;
- `resolve_command` imports the real app only when the command runs.

The help listing showed the manifest description, `IMPORTED` was printed only when the command ran, and `dummy hello` exited 0, both through `CliRunner` and in a real process.

**Typer quirk.** `typer.main.get_command(sub_app)` returns a plain command, not a group, when the sub-app has only one command, which would break `hirelight dummy hello`. The fix is to wrap it: `w = typer.Typer(); w.add_typer(sub, name=name, help=desc); typer.main.get_command(w).commands[name]` gives a proper group. Verified.

**Test runner.** `CliRunner` has no `mix_stderr`. `result.output` holds stdout and stderr together, and `result.stderr` holds stderr alone. Unknown commands exit 2.

## Files

| File | Change |
|---|---|
| `src/hirelight/config.py` | Add `ComponentSettings`, `TexSettings`, `AppSettings` (`load`), `ConfigError`; docstring updated |
| `src/hirelight/registry.py` | New: `ComponentManifest`, `EntryPointError`, `RESERVED_NAMES`, `load_entry`, `discover`, `enabled_components` |
| `src/hirelight/components/__init__.py` | New, docstring only |
| `src/hirelight/cli.py` | `ComponentGroup` (lazy), `build_app`, `doctor` and `delete-my-data` commands, `setup_logging()` in the callback |
| `src/hirelight/doctor.py` | New: `CheckResult`, seven check functions, `run_checks`, `format_result` |
| `src/hirelight/privacy.py` | New: `unsafe_reason(path)`, `delete_contents(path)` (the logic behind `delete-my-data`) |
| `src/hirelight/log.py` | New: `mask_pii`, `PIIMaskingFilter`, `setup_logging` |
| `hirelight.toml` | New, committed: comment header and `[tex] engine = "tectonic"` |
| `.env.example` | Add commented `# HIRELIGHT_CONFIG=hirelight.toml` |
| `tests/conftest.py` | Add fixtures `isolated` (chdir to `tmp_path`, clear model and data env vars, point `HIRELIGHT_CONFIG` at `tmp_path/hirelight.toml`) and `make_component` (factory) |
| `tests/test_registry.py`, `test_doctor.py`, `test_doctor_live.py`, `test_delete_my_data.py`, `test_log.py` | New |
| `tests/test_config.py`, `tests/test_cli.py` | Add `AppSettings` tests; CLI help test also checks `doctor` and `delete-my-data` |

## Code

### `config.py`

```python
class ConfigError(ValueError):
    """Raised when `hirelight.toml` cannot be parsed or has an invalid value."""


class ComponentSettings(BaseModel):
    """Per-component settings from `[components.<name>]`."""

    enabled: bool = True


class TexSettings(BaseModel):
    """LaTeX engine used to compile resumes."""

    engine: Literal["tectonic", "texlive"] = "tectonic"


class AppSettings(BaseSettings):
    """Product settings from `hirelight.toml` only; secrets and machine values stay in `.env`."""

    model_config = SettingsConfigDict(extra="forbid")

    components: dict[str, ComponentSettings] = {}
    tex: TexSettings = TexSettings()

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, *_):
        # Only keyword arguments; `load` feeds the TOML file in through them.
        return (init_settings,)

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        """Read `path`, else `$HIRELIGHT_CONFIG`, else `./hirelight.toml`. Missing file: defaults."""
```

- `load` resolves the path with `Path(os.environ.get("HIRELIGHT_CONFIG", "hirelight.toml"))`.
- It catches `TOMLDecodeError` and `ValidationError` and raises `ConfigError(f"{path}: {reason}")`. For a validation error, the reason is the `loc: msg` pairs joined with `; `, so it fits on one line.
- `settings_customise_sources` keeps the full typed signature in the real code. It is shortened above.

### `registry.py`

- `ComponentManifest(BaseModel)`, `extra="forbid"`:
  - `name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")`;
  - `description`, `version`;
  - `requires_contracts: list[str] = []`, `connectors: list[str] = []`;
  - `cli: str`, `api: str | None = None`, `subagent: str | None = None`.
- `RESERVED_NAMES = frozenset({"doctor", "delete_my_data"})`.
- `load_entry(path)`:
  - splits on `:` (exactly one, both parts non-empty), then `importlib.import_module`, then `getattr`;
  - malformed paths, `ImportError` and `AttributeError` all become `EntryPointError(f"cannot load '{path}': {reason}")`.
- `discover()`:
  - for each folder in `hirelight.components.__path__`, takes the subfolders that have both `__init__.py` and `manifest.py`, sorted;
  - calls `_load_manifest(name)`, which imports `hirelight.components.<name>.manifest` and checks four things: `MANIFEST` exists, it is a `ComponentManifest`, `name` matches the folder, and the name is not reserved;
  - catches `Exception` around the import (manifest code is arbitrary) and logs a warning naming the folder and the reason. A broken component must not take the CLI down, so it is skipped;
  - returns the manifests sorted by name.
- `enabled_components(settings=None)`: `settings = settings or AppSettings.load()`, then `[m for m in discover() if settings.components.get(m.name, ComponentSettings()).enabled]`.
- Warnings use `logging.getLogger(__name__)`. Before `setup_logging()` runs (as on `--help`), Python's built-in last-resort handler still prints warnings to stderr, so nothing is lost.

### `cli.py`

`ComponentGroup(TyperGroup)`:

- `_components(ctx)` works out `(enabled: dict[str, ComponentManifest], disabled: set[str])` once per invocation and caches it in `ctx.meta`.
  - It calls `AppSettings.load()` and `discover()`.
  - A `ConfigError` prints `Invalid config: <msg>` to stderr and raises `typer.Exit(1)`.
  - Reading the config on every invocation means a toggle needs no rebuild (OR-5).
- `list_commands`: built-in commands plus `sorted(enabled)`.
- `get_command(ctx, name)`: for an enabled component, returns a placeholder `TyperCommand(name, help=manifest.description)` (help listing only). Otherwise it uses `super()`.
- `resolve_command(ctx, args)`, when `args[0]`:
  - is enabled: `load_entry(manifest.cli)`, wrapped through `add_typer` (the Typer quirk above), returns the real group. `EntryPointError` prints `Component '<name>': <error>` and exits 1.
  - is disabled: prints the spec's message and exits 2.
  - is anything else: `super()`.
- `build_app() -> typer.Typer`: `typer.Typer(cls=ComponentGroup, no_args_is_help=True, help=...)`, with the existing `--version` callback (it also calls `setup_logging()`) and the two commands. `app = build_app()`.
- `doctor()`:
  - `results = run_checks()`, then one `typer.echo(format_result(r))` per result;
  - `raise typer.Exit(1)` if any result has status `"fail"`.
- `delete_my_data(yes: bool = False)` (`--yes`):
  - `path = StorageSettings().hirelight_data_dir`;
  - `unsafe_reason(path)` returns a reason: print it and exit 1;
  - folder missing or empty: print `Nothing to delete in <path>.` and exit 0;
  - otherwise list the entries, then `typer.prompt("Type 'delete my data' to confirm")` unless `--yes`;
  - a mismatch prints `Cancelled. Nothing was deleted.` and exits 1;
  - otherwise call `delete_contents` and print what was deleted and the two notes (LangSmith traces; `.env`, `hirelight.toml`, `fixtures/`).

### `doctor.py`

- `CheckResult` (frozen dataclass): `name`, `status: Literal["ok", "warn", "fail"]`, `detail`, `fix: str = ""`.
- `check_python(version=sys.version_info)`:
  - `version >= (3, 14)` means ok;
  - `version` is a parameter so the fail path can be tested.
- `check_uv()`: `shutil.which("uv")`; a miss is a warn with a link to `https://docs.astral.sh/uv/getting-started/installation/`.
- `check_env_keys()`:
  - tries `LLMSettings()`; on a `ValidationError`, collects missing fields as upper-case env names (`LLM_MODEL`, `LLM_API_KEY`);
  - returns `(CheckResult, LLMSettings | None)`, so check 4 can be skipped.
- `check_omniroute(settings | None)`:
  - `None` gives fail "skipped: no API key or model";
  - otherwise `_get(f"{base}/models", {"Authorization": f"Bearer {key}"})`.
- `_get(url, headers) -> int`:
  - `urlopen(Request(url, headers=headers), timeout=5)`;
  - `HTTPError` returns its code;
  - `URLError` or `OSError` raises `_Unreachable`.
  - The result's detail shows only the URL and status, never the headers.
- `check_ollama(settings)`:
  - takes `LLMSettings(llm_model="-", llm_api_key="-")` when check 3 failed; the keyword arguments only fill the missing required fields;
  - a non-`ollama:` model gives ok "not using Ollama";
  - otherwise it reads `GET {ollama}/api/tags` (JSON) and accepts the model when `name` or `name:latest` is in `models[*].name`;
  - unreachable or not pulled gives a warn.
- `check_tex(app_settings | ConfigError)`:
  - binary map `{"tectonic": "tectonic", "texlive": "pdflatex"}`;
  - `shutil.which`, then `subprocess.run([bin, "--version"], capture_output=True, text=True, timeout=10, check=True)`;
  - the detail is the first output line;
  - a miss or error gives a warn;
  - an invalid `hirelight.toml` gives a fail "hirelight.toml invalid: ...".
- `check_data_dir()`:
  - `StorageSettings().hirelight_data_dir`, then `mkdir(parents=True, exist_ok=True)`;
  - writes a file with `tempfile.NamedTemporaryFile(dir=...)`, which deletes it on close;
  - an `OSError` gives a fail.
- `run_checks() -> list[CheckResult]`: the seven checks in spec order.
- `format_result(r)`: `f"[{r.status}]".ljust(7) + f"{r.name}: {r.detail}"`, followed by `f" (fix: {r.fix})"` when there is a fix. One line per check.

### `privacy.py`

- `unsafe_reason(path: Path) -> str | None`: compares `path.resolve()` against:
  - the filesystem root (`Path(resolved.anchor)`);
  - `Path.home().resolve()`;
  - `Path.cwd().resolve()` and its parents;
  - folders containing `.git` or `pyproject.toml`.
- `delete_contents(path) -> list[Path]`, for each entry in `sorted(path.iterdir())`:
  - a symlink or a file: `unlink()` (the link only, never its target);
  - a folder: `shutil.rmtree` (it does not follow symlinks inside);
  - returns the deleted entries. The folder itself is kept.

### `log.py`

```python
_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?<!\d)\d{5}-?\d{7}-?\d(?!\d)"), "<cnic>"),
    (re.compile(r"(?<!\d)(?:\+92|92|0)[\s-]?3\d{2}[\s-]?\d{7}(?!\d)"), "<phone>"),
)
```

- CNICs are masked before phone numbers, so a CNIC is never half-masked as a phone number.
- `PIIMaskingFilter.filter(record)`:
  - `record.msg = mask_pii(record.getMessage())`, `record.args = ()`;
  - if `record.exc_info` is set, masks the formatted exception into `record.exc_text` (the formatter reuses `exc_text` when it is set);
  - also masks `record.stack_info`;
  - returns `True`.
- `setup_logging(level="INFO")`:
  - removes any earlier root handler named `"hirelight"`, then adds a `StreamHandler(sys.stderr)` with that name, the filter **on the handler**, and the format `%(levelname)s %(name)s: %(message)s`;
  - sets the root level.

### `hirelight.toml`

```toml
# HireLight product settings (committed; no secrets, those live in .env).
# Switch a component off with:
#   [components.<name>]
#   enabled = false

[tex]
engine = "tectonic"  # or "texlive"
```

## Contracts touched

None. `ComponentManifest` stays in `registry.py` (spec header).

## Tests

**Fixtures** (`tests/conftest.py`, exposed as fixtures; tests never import from conftest):

- `isolated(tmp_path, monkeypatch)`:
  - `monkeypatch.chdir(tmp_path)`, so there is no `.env` or `hirelight.toml` in the cwd and `data/` resolves inside `tmp_path`;
  - deletes the model env vars and `HIRELIGHT_DATA_DIR`;
  - sets `HIRELIGHT_CONFIG=tmp_path/"hirelight.toml"`;
  - sets `HOME` to `tmp_path/"home"`;
  - returns `tmp_path`.
- `make_component(tmp_path, monkeypatch)`:
  - a factory `make(name, manifest_src=None, separate_cli=False)` that writes `tmp_path/"pkgs"/name/__init__.py` and `manifest.py` (default: a valid manifest whose Typer app has `hello`, or a separate `cli.py` when `separate_cli=True`);
  - `monkeypatch.setattr(hirelight.components, "__path__", [*orig, str(pkgs)])`, then `importlib.invalidate_caches()`;
  - at teardown, drops `hirelight.components.<name>*` from `sys.modules`.
  - Tests that need an empty registry set `__path__` to `[]`.

`tests/test_registry.py`

| Test | Proves |
|---|---|
| `test_dummy_component_appears_in_cli` | Done-criterion: folder + manifest only; `--help` shows `dummy` and its description; `dummy hello` exits 0 |
| `test_disabled_component_hidden_and_explained` | Not in `enabled_components()` or `--help`; running it gives the message and exit 2 |
| `test_toggle_seen_without_restart` | Rewrite the toml between two `enabled_components()` calls, and between two `--help` runs on the same `app` (OR-5) |
| `test_component_cli_loaded_lazily` | `separate_cli=True`: after `--help` the `cli` module is not in `sys.modules`; after `dummy hello`, it is |
| `test_broken_manifests_are_skipped` | parametrized over import error, no `MANIFEST`, wrong type, name mismatch, reserved name: warning in caplog naming the folder; a good component still listed |
| `test_load_entry` | good path, malformed path, missing module, missing attribute |
| `test_no_components_lists_only_builtins` | `--help` commands are exactly `doctor` and `delete-my-data` |
| `test_invalid_config_is_one_line_error` | bad toml: exit 1, `Invalid config:` with the file name, no traceback |

`tests/test_config.py` (added tests):

- `test_app_settings_defaults_when_file_missing`;
- `test_app_settings_reads_toml`;
- `test_bad_engine_raises_config_error`;
- `test_hirelight_config_env_picks_file`;
- `test_app_settings_ignore_env`.

`tests/test_doctor.py` uses `isolated`. It fakes `urlopen` and `shutil.which` with monkeypatch, plus `subprocess.run` through `hirelight.doctor`'s module attributes, and runs the command through `CliRunner(build_app())`.

| Test | Proves |
|---|---|
| `test_all_checks_ok` | exit 0; seven lines in order |
| `test_omniroute_unreachable_fails` | `[fail]`, fix hint, exit 1 |
| `test_ollama_down_warns` / `test_ollama_model_missing_warns` | `[warn]`, exit 0 |
| `test_ollama_accepts_latest_tag` | parametrized `nomic-embed-text` / `nomic-embed-text:latest` |
| `test_tex_missing_warns` / `test_texlive_checks_pdflatex` | |
| `test_missing_env_keys` | names both keys; check 4 "skipped" |
| `test_data_dir_not_writable_fails` | `HIRELIGHT_DATA_DIR` under a regular file |
| `test_python_too_old_fails` | `check_python((3, 13))` |
| `test_api_key_never_printed` | distinctive key absent from output |

`tests/test_doctor_live.py` (`@pytest.mark.live`): `run_checks()` on this machine shows OmniRoute and Ollama as ok.

`tests/test_delete_my_data.py` (uses `isolated`; `HIRELIGHT_DATA_DIR=tmp_path/"data"`)

| Test | Proves |
|---|---|
| `test_yes_empties_folder_keeps_it` | |
| `test_typed_phrase_deletes` | `input="delete my data\n"` |
| `test_wrong_phrase_deletes_nothing` | exit 1 |
| `test_missing_folder_nothing_to_delete` | exit 0 |
| `test_sibling_file_survives` | |
| `test_symlink_target_untouched` | |
| `test_refuses_unsafe_folders` | via the CLI: home (fake `HOME`), cwd (`.`), a folder with `pyproject.toml`; nothing deleted. `unsafe_reason(Path("/"))` is checked directly and never run through deletion |
| `test_mentions_langsmith` | |

`tests/test_log.py`:

- `test_masks_message_args_and_exception` (logger `hirelight.anything`, capsys/stderr);
- `test_leaves_years_and_versions`;
- `test_setup_logging_is_idempotent`;
- unit tests for `mask_pii`, parametrized over each form.

## New dependencies

None. Everything uses the stdlib (`tomllib` through pydantic-settings, `urllib`, `shutil`, `subprocess`, `tempfile`, `re`) and the existing pydantic-settings and Typer.

## Order of work

1. Plan copy, spec Approved, `tasks.md`.
2. `config.py` `AppSettings` (tests red, then green); `hirelight.toml`; `.env.example`.
3. `registry.py` + `components/__init__.py` + fixtures; `test_registry.py` red, then `cli.py` `ComponentGroup` green.
4. `log.py` with `test_log.py`.
5. `privacy.py` + `delete-my-data` with `test_delete_my_data.py`.
6. `doctor.py` + command with `test_doctor.py`; live test.
7. Full suite, ruff, format, pre-commit; manual `--help` and `doctor`.
8. Commits:
   - docs (spec, plan, tasks, PRD status if needed);
   - `feat(foundation): config, component registry, doctor and delete-my-data`.

## Verification

- `uv run pytest tests/test_registry.py tests/test_config.py tests/test_doctor.py tests/test_delete_my_data.py tests/test_log.py -v`
- `uv run pytest -m live tests/test_doctor_live.py` (OmniRoute :20128, Ollama :11434 on this machine)
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`
- Manual: `uv run hirelight --help` lists `doctor` and `delete-my-data`; `uv run hirelight doctor` prints seven lines; `HIRELIGHT_DATA_DIR=/tmp/claude-1000/s/646124920712/scratchpad/dd uv run hirelight delete-my-data` with a wrong phrase deletes nothing.

## Risks

- `ComponentGroup` overrides three methods on Typer's `TyperGroup`, which sits on its vendored click. A Typer upgrade could change those hooks; the registry tests would catch it.
- Component groups show Typer's `--install-completion` options in their own help. This is cosmetic and left as is.
- The phone regex covers only Pakistani formats (D35); other countries' numbers are not masked.
