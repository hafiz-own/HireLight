# Plan F-003: Shared contracts (first eight)

## Context

Spec `specs/foundation/F-003-contracts/spec.md` (approved by asking for the plan, 4 Dec 2026). Components must exchange data only through versioned Pydantic models in `src/hirelight/contracts/`. D31 limits this spec to the eight contracts whose fields are settled; D32 makes the fixtures bitbyte's real CV data. Shape: plain Python (D27). Branch: `spec/F-003-contracts`.

First step after approval: copy this plan to `specs/foundation/F-003-contracts/plan.md`, mark the spec Approved, and apply the approved contact call to `prd/01-profile-vault.md` line 40 (drop `contact` from the kind list, add "contact details live in `Profile.contact`").

## Files

| File | Change |
|---|---|
| `src/hirelight/contracts/__init__.py` | New: re-exports, `CONTRACTS` registry |
| `src/hirelight/contracts/base.py` | New: `ContractModel`, `new_id`, `utc_now` |
| `src/hirelight/contracts/profile.py` | New: `Evidence`, `Fact`, `Contact`, `Preferences`, `Profile`, `VaultQuestion` |
| `src/hirelight/contracts/documents.py` | New: `SourceDocument` |
| `src/hirelight/contracts/jobs.py` | New: `JobPosting`, `Knockouts`, `JobRequirements` |
| `src/hirelight/contracts/export.py` | New: `schema_files()`, `write_schemas()`, `__main__` entry |
| `src/hirelight/contracts/schemas/*.schema.json` | Generated, 9 files |
| `fixtures/contracts/*.json` | New, 9 files |
| `tests/contracts/test_models.py`, `test_fixtures.py`, `test_schemas.py` | New |
| `prd/01-profile-vault.md` | Contact call (above) |

Module split by domain (profile/vault, documents, jobs) keeps each file short; deferred contracts get their own modules later (`resume.py`, `approvals.py`, ...).

## Code

### `base.py`

- `class ContractModel(BaseModel)`: `model_config = ConfigDict(extra="forbid")`.
- `def new_id(prefix: str) -> str`: `f"{prefix}_{uuid4().hex[:8]}"`.
- `def utc_now() -> datetime`: `datetime.now(UTC)`.
- `SchemaVersion1 = Literal[1]` type alias, so every contract reads `schema_version: SchemaVersion1 = 1`.

### Models

Exactly the field tables in the spec. Pydantic features used: `Field(default_factory=..., min_length=1, ge=0)`, `AwareDatetime`, `Literal`, `model_validator(mode="after")`.

Validators:

- `Profile._check_fact_links`: duplicate ids; `part_of` / `proven_by` pointing at missing ids. Message names the id.
- `VaultQuestion._check_answer_matches_status`.
- `JobPosting._require_url_unless_pasted`.

`CONTRACTS` (in `__init__.py`), name -> model: `evidence`, `fact`, `preferences`, `profile`, `source_document`, `vault_question`, `job_posting`, `job_requirements`, `knockouts`. Nested models without `schema_version` (`Evidence`, `Knockouts`) still get a schema and fixture, as the spec's "one per entry" rule says; `Contact` is only nested (no fixture of its own, it is inside `profile.json`).

### `export.py`

- `SCHEMA_DIR = Path(__file__).parent / "schemas"`.
- `schema_files() -> dict[str, str]`: name -> `json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"`.
- `write_schemas() -> list[Path]`: writes each file, returns paths. `if __name__ == "__main__":` prints what it wrote.

The test compares `schema_files()` with the committed files, so the test and the command share one code path.

## Fixtures

- `profile.json`, from `data/resume.tex` (read 4 Dec 2026). Fixed timestamps (`2026-12-04T00:00:00Z`) so diffs stay stable; readable ids (`fact_edu01`, `fact_exp01`, `fact_exp01b1`, `fact_proj01`, `fact_skill_python` ...) still match the `prefix_...` format.
  - Contact: name, phone, email, city Lahore, links linkedin / github / portfolio (lines 115-119).
  - Education: BS CS, PUCIT, CGPA 3.71/4.00, Sep 2023 - Present (126-128).
  - Experience: 3 jobs (136-155), each with its bullet as a `part_of` fact.
  - Projects: 4 (162-189) with tech in `details["tech"]` and link; 9 bullet facts.
  - Skills: one fact per listed skill (199-203), `proven_by` the projects whose tech line names it (e.g. Python -> Text to Scene, Dots and Boxes; LangChain, FastAPI, MySQL -> Text to Scene; C++ -> Space Invaders); others empty ("claimed"). Soft skills (204) as `skill`; interests (205) as `other`.
  - Certificates: 3 (215-217).
  - Every fact: `status: confirmed`, `Evidence(source_type="cv", source_ref="data/resume.tex", location="line N", quote=...)`.
  - Preferences per D32.
- `fact.json`, `evidence.json`, `preferences.json`: copied from `profile.json` (one Python project fact).
- `source_document.json`: resume body (lines 106-222) as text.
- `vault_question.json`: months of the "2024 -- 2025" Al-Hadi instructor role (line 151).
- `job_posting.json` (source `pasted`, no URL), `job_requirements.json`, `knockouts.json`: junior AI/Python engineer at a fictional Lahore company; must-haves the profile supports (Python, LangChain, FastAPI, SQL) plus one trap (`Kubernetes`, not in the profile).

## Tests

`tests/contracts/test_models.py`

| Test | Proves |
|---|---|
| `test_new_id_format` | `fact_` + 8 hex |
| `test_fact_defaults` | `status="proposed"`, `proposed_by="vault"`, timestamps aware |
| `test_preferences_defaults` | cap 10, salary floor `None`, `remote_ok` |
| `test_unknown_field_rejected` (parametrised over `CONTRACTS`) | `extra="forbid"` on every contract, using its fixture plus one extra key |
| `test_wrong_schema_version_rejected` | `schema_version=2` fails |
| `test_fact_requires_evidence_and_text` | empty evidence / empty text fail |
| `test_naive_datetime_rejected` | |
| `test_job_url_required_unless_pasted` | pasted without URL OK; `mustakbil` without URL fails |
| `test_profile_rejects_duplicate_fact_ids` / `test_profile_rejects_dangling_links` | message names the id |
| `test_vault_question_answer_matches_status` | answered without answer fails; open with answer fails |
| `test_profile_round_trips_through_json` | dump and load is equal |

`tests/contracts/test_fixtures.py`

| Test | Proves |
|---|---|
| `test_every_contract_has_a_fixture` / `test_every_fixture_has_a_contract` | registry and folder agree |
| `test_fixture_validates` (parametrised) | FD-1 |
| `test_profile_facts_all_confirmed_with_cv_evidence` | D32 rule: every fact confirmed, CV evidence with `line N` |

`tests/contracts/test_schemas.py`

| Test | Proves |
|---|---|
| `test_committed_schemas_match_models` | `schema_files()` equals files on disk, and no extra or missing files |

Shared helper in `tests/contracts/conftest.py`: `FIXTURE_DIR` path and a `load_fixture(name) -> dict` fixture.

## Contracts touched

New at version 1 (listed in the spec header). No existing contract changes.

## New dependencies

None (Pydantic only; no `email-validator`, emails stay `str`).

## Order of work

1. Copy plan, mark spec Approved, update `prd/01` (contact call); `tasks.md`.
2. `base.py` + `test_models.py` id/default tests; red, then green.
3. Models in `profile.py`, `documents.py`, `jobs.py`, `__init__.py`; edge-case tests red then green.
4. Fixtures (profile from `data/resume.tex` by hand), `test_fixtures.py`.
5. `export.py`, generate schemas, `test_schemas.py`.
6. Full suite, ruff, format, pre-commit; acceptance check "export then `git status` shows no change".
7. Commits: docs (spec, plan, tasks, PRD, D31-D33, CLAUDE.md), then `feat(foundation): shared contracts v1 with schemas and real-profile fixtures`.

## Verification

- `uv run pytest tests/contracts -v` (all acceptance tests above).
- `uv run python -m hirelight.contracts.export && git status --porcelain src/hirelight/contracts/schemas` prints nothing.
- `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run pre-commit run --all-files`.
- Manual spot check: `uv run python -c "from hirelight.contracts import Profile; import pathlib; p = Profile.model_validate_json(pathlib.Path('fixtures/contracts/profile.json').read_text()); print(len(p.facts), p.preferences)"`.

## Risks

- Hand-building about 60 facts is error-prone; the `proven_by` links and line numbers are checked by validators and the D32 test, but quote text is only spot-checked.
- `model_json_schema()` output could change with a Pydantic upgrade; the schema test then fails and `export` is rerun (intended).
- The repo is shown to students and now holds bitbyte's contact details (D32, accepted).
