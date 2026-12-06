# Plan V-005: GitHub (read-only connector, repo-reader subagent)

Spec: `specs/vault/V-005-github/spec.md` (approved 5 Dec 2026). Decision: D49 and its addendum. Plan approved by bitbyte on 5 Dec 2026, deviations 1-5 included; `tasks.md` comes next (step 4).

## Context

Today the vault reads only local files. V-005 lets the user tick their GitHub repos in a checklist. Code reads the ticked repos with GET requests only, and the vault turns each one into a proposed project entry, into evidence on a stored CV project, or into an "ignored, because..." line. A `repo-reader` subagent reads each repo in its own context and returns a structured `RepoReport`. File and CV runs keep today's prompt.

**Branch:** `feat/vault-v005-github`, cut from `feat/vault-v004-any-file`. It gets one commit series; the spec docs are already in `4c48e4d`.

**Versions checked (`uv pip show`, 5 Dec):**

| Package | Version |
|---|---|
| deepagents | 0.7.44 |
| langchain | 1.5.2 |
| langchain-core | 1.9.0 |
| langgraph | 1.2.25 |
| httpx | 0.29.0, today only a transitive dependency |

Docs: LangChain docs MCP, deepagents "Subagents > Structured output".

## Settled at plan time (scratch check, 5 Dec)

The script was `scratchpad/sub_check.py`: a deep agent with a `repo-reader` `SubAgent` dict (`tools=[]`, `response_format`, its own limits) and a recording fake model, with `RunCounter` passed in `callbacks`. Results:

1. **Callbacks reach the subagent.** On the success path, `RunCounter` counted 3 model calls (2 by the parent, 1 by the subagent) and 1 tool call. The subagent's calls count in the batch with no extra code.
2. **Subagent limit with `exit_behavior="error"`:** `ModelCallLimitExceededError` comes up through `task` and **fails the whole parent run**. `task` catches only refusal and structured-output errors. That breaks the spec's own acceptance check, which says the `task` reply is an error and the main run goes on.
3. **With `exit_behavior="end"`:** the subagent stops, and the `task` reply is the text `Model call limits exceeded: run limit (10/10)`. The parent run goes on. There is no `structured_response`, so the reply is plain text, not JSON.
4. **Bound tools:** the main agent sees `read_file`, `grep`, `task`. The subagent sees `read_file`, `grep` and `RepoReport`: with a fake model, `response_format` becomes a tool-strategy tool named after the model. The harness profile's `excluded_tools` reach the subagent (same model, so the same profile).
5. **Subagent skills:** `graph.py` line 769 builds `SkillsMiddleware(backend=backend, sources=subagent_skills)` on the shared backend. A separate backend route therefore gives the subagent its own skill folder.

## Deviations from the spec text (approved by bitbyte with the plan, 5 Dec)

| # | Spec says | Plan does | Why |
|---|---|---|---|
| 1 | Section 4.5: the repo-reader's limits use `exit_behavior="error"` | Both limits use `exit_behavior="end"` | With `"error"` a looping subagent fails the whole batch. `"end"` gives the behaviour the acceptance check and the edge case ask for. The GitHub how-to adds: "if a reply is not a RepoReport, ignore that repo with the reply as the reason". |
| 2 | Section 3: `ingest(source="github", repos=None)` | `ingest_github(repos=None, ...)`, a separate public function in `api.py` | `ingest(target)` stays as it is. A literal `"github"` target inside the Python API would make a folder named `github` unreadable there. |
| 3 | Acceptance: "sees only `read_file`, `grep`" | The test allows `read_file`, `grep` and the structured-output tool `RepoReport` | Finding 4 above. Still no proposal tool and no `task`. |
| 4 | Acceptance: `tests/components/vault/test_cli.py` | Uses the existing `tests/components/vault/test_vault_cli.py` | That file name already exists. |
| 5 | Section 2: `README: (none)` | `<repo> README: (none)` | The spec's own rule says every line code writes starts with the repo name. |

## Contracts (version bumps)

- **`IngestReport` v4 -> v5** (`contracts/vault.py`):
  - `FileDocumentType = Literal["cv", "certificate", "transcript", "project_doc", "notes", "other"]`, the six types the agent may pick.
  - `DocumentType = Literal[FileDocumentType, "github"]` (spelled out as seven values), used only on `DocumentResult.document_type`.
  - `SchemaVersion5` goes in `contracts/base.py`.
  - `_upgrade_v3` becomes `_upgrade`: it reads v3 and v4 as v5. Both are valid unchanged, because v5 only adds a value.
- **Regenerate** `contracts/schemas/ingest_report.schema.json` (`write_schemas`). Set `schema_version: 5` in `fixtures/contracts/ingest_report.json`.
- **Unchanged:**
  - `SourceDocument` v1 (`connector="github"`; new metadata keys `repo`, `default_branch`, `pushed_at`, `private`);
  - `Evidence` v1 (`source_type="github"` exists already);
  - `Fact` v2, `VaultQuestion` v2.
- **Evidence from a GitHub run:**
  - `source_type="github"`;
  - `source_ref` = the repo URL `https://github.com/<owner/repo>`, so the user can open it;
  - `location` = `<owner/repo>, line N`, where N is the line in the batch text.

## Files and functions

### Foundation

- **`pyproject.toml`:** `uv add httpx` (>= 0.29.0). See Dependencies below.
- **`config.py`:** new `GitHubSettings(BaseSettings)`, with `github_token: SecretStr | None = None`.
  - It is read **from `.env` only**: `settings_customise_sources` returns `(init_settings, dotenv_settings)`, the same as `LangSmithSettings`.
  - A shell `GITHUB_TOKEN` is often set by other tools and may be write-scoped. If it were read, doctor would also wrongly say "from .env".
  - A blank value or `changeme` counts as unset (reuse `PLACEHOLDER_KEYS`).
- **`.env.example`:** `GITHUB_TOKEN=changeme`, with one comment line: "optional; fine-grained, read-only: Metadata and Contents read; else `gh auth login` is used".
- **`doctor.py`:** new `check_github()`, offline, never prints the token.

  | Token found | Status | Line |
  |---|---|---|
  | `.env` token | ok | `GitHub: token from .env` |
  | `gh auth token` only | warn | `gh login (can write to your repos; a read-only GITHUB_TOKEN is safer)` |
  | neither | ok | `no token (optional)` |

  `run_checks` appends it, so doctor runs nine checks and its docstrings say so.
- **`connectors/github.py` (new):**
  - `API = "https://api.github.com"`, `README_LIMIT = 8_000`.
  - `TokenSource = Literal["env", "gh"]`. `resolve_token() -> tuple[str, TokenSource] | None` tries `GitHubSettings` first, then `_gh_token()`. `_gh_token()` runs `subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)` and gives `None` on a missing binary, a nonzero exit or a timeout.
  - `TOKEN_SOURCE_LINES: dict[TokenSource, str]` holds the two wordings, shared by doctor and `vault connect github`.
  - `@dataclass(frozen=True) class RepoListing`: `name`, `full_name`, `private`, `fork`, `archived`, `language`, `pushed_at`.
  - `_refuse_writes(request)` is a request event hook. It raises `ConnectorError("GitHub connector sends GET requests only")` for any method other than GET. httpx runs request hooks before the transport, so nothing is sent.
  - `class GitHubConnector(Connector)`, with the class attributes from spec section 1.3.
    - `__init__(self, transport: httpx.BaseTransport | None = None)`: tests and the eval pass an `httpx.MockTransport`.
    - The client is built **lazily**. The registry builds `CONNECTOR` at import, which must never run `gh`.
    - `_client()` returns one `httpx.Client(base_url=API, headers=..., timeout=20, event_hooks={"request": [_refuse_writes]}, transport=...)`. The token goes in the `Authorization: Bearer` header.
    - `token_source` is a property, set after the first resolve.
    - `_get(path, params=None) -> httpx.Response`: one place handles 401 (`ConnectorError`) and 403 or 429 with `X-RateLimit-Remaining: 0` (`ConnectorError` with the reset time as UTC `HH:MM`). Other statuses go back to the caller.
    - `login() -> str` (`GET /user`).
    - `list_repos() -> list[RepoListing]`: `GET /user/repos?affiliation=owner&per_page=100`, following `response.links["next"]`.
    - `fetch(target) -> FetchResult`: `target` is a comma-separated list of `owner/repo`. One `SourceDocument` per repo; a 404, a 409 on `/commits` or an `httpx.HTTPError` gives `SkippedItem`. A 404 on the repo itself gives "not found or no access".
    - `_repo_document(full_name) -> SourceDocument` makes the five GETs from spec section 2. `_commits(...)` reads the count from `links["last"]` (an extra GET for that page holds the first commit); with no `Link` header, the count is the body length.
  - `repo_text(meta, languages, readme, commits, releases) -> str` is a **pure** function, so the text has its own tests. Rules:
    - every line starts with `<name> ` (the `Repository:` line excepted);
    - languages are byte shares, rounded, highest first, under 1% dropped;
    - the README is decoded with `errors="replace"` and cut at 8,000 characters with the marker line.
  - Logs carry repo names and counts only.
  - `CONNECTOR = GitHubConnector()`.
- **`testing.py`:** `github_replay(folder: Path) -> httpx.MockTransport` replays the saved responses. It keeps a list of `(method, url)` for the GET-only assertions, and an unknown URL gives 404. It lives in `src/`, because the GitHub eval replays the fixtures too (`hirelight vault eval` runs from `src/`).

### Vault: `components/vault/github.py` (new, plain Python, no model)

The pure GitHub helpers, so `api.py` stays short:

- `BATCH_SIZE = 8`.
- `TOKENS_PER_REPO`: a provisional value until the manual run, then set from it and approved by bitbyte.
- `TICKS = "github"`: the store namespace `(user_id, "github")`, key `"ticks"`, value `{"login", "ticked": [...], "seen": [...]}`. `seen` (every repo name listed at the last confirm) is what tells a new repo, which follows the first-time rule, from one the user unticked on purpose.
- `load_ticks(store, user_id) -> dict | None` and `save_ticks(store, user_id, login, ticked, seen)`.
- `starting_ticks(listings, saved) -> set[str]`:
  - with nothing saved, public non-forks;
  - otherwise the saved ticks plus new public non-forks;
  - never a fork, and never a name no longer listed (a deleted repo, or one that became a fork).
- `forks(listings) -> list[SkippedFile]`, reason "fork; forks are not read".
- `batches(documents) -> list[list[SourceDocument]]`: sorted by `name.casefold()`, cut into chunks of `BATCH_SIZE`.
- `combine(batch, login) -> SourceDocument`:
  - joins the texts with a line of 40 `=`;
  - `connector="github"`, `name=f"github: {login} ({first}..{last})"`, `uri=f"https://github.com/{login}"`, `media_type="text/markdown"`;
  - metadata `sha256` and `repos` (comma-joined).
- `repo_at(text, offset) -> str | None`: the `owner/repo` from the nearest `Repository:` line above `offset`.
- `index_lines(combined, batch) -> list[str]`: one line per repo with name, description, languages, commits and dates, README size and its line range in the combined text. The values are read back from the code-built lines, so the README text is not included.

### Vault: `text.py`, `tools.py`

- `text.location(document, offset)`: a new first branch. When `document.connector == "github"`, it returns `f"{repo_at(...)}, line {n}"`. To avoid an import cycle, `repo_at` lives in `text.py` and `github.py` imports it.
- `VaultRun._evidence`: with `document_type == "github"`, `source_type="github"` and `source_ref` = `https://github.com/<repo_at(...)>`. Other runs are unchanged.
- `classify_document` and `VaultRun.classify` use `FileDocumentType` (also through `get_args`), so the tool schema keeps exactly six values. GitHub runs start with `VaultRun.start(..., document_type="github")` and never classify.

### Vault: `agent.py`

- `GITHUB_SKILLS_DIR = Path(__file__).parent / "github_skills"`. It holds only `read-github-repo/SKILL.md`, so the main agent's `/skills/` listing is unchanged.
- `backend_for` gains the route `"/github-skills/": FilesystemBackend(root_dir=GITHUB_SKILLS_DIR, virtual_mode=True)`, and `PERMISSIONS` gains `"/github-skills/**"` in its write deny list. The route is always present; the existing 4,600 test checks that file runs do not change.
- `REPO_READER_PROMPT`: short, about 80 words. "You read one GitHub repo given in the task (a line range of a /sources/ file). Load the read-github-repo skill. Reply with a RepoReport; quotes are copied exactly, without line numbers."
- `READER_MODEL_CALLS = 10`, `READER_TOOL_CALLS = 20`.
- `repo_reader() -> SubAgent`:

  ```python
  def repo_reader() -> SubAgent:
      """The repo-reader subagent: reads one repo's lines, returns a RepoReport (D42, D49)."""
      return SubAgent(
          name="repo-reader",
          description="Reads one GitHub repo from a /sources/ line range; returns a RepoReport.",
          system_prompt=REPO_READER_PROMPT,
          tools=[],  # without this it inherits the proposal tools
          skills=["/github-skills/"],
          response_format=RepoReport,
          # "end", not "error": an error would fail the whole batch run (plan, scratch check).
          middleware=[
              ModelCallLimitMiddleware(run_limit=READER_MODEL_CALLS, exit_behavior="end"),
              ToolCallLimitMiddleware(run_limit=READER_TOOL_CALLS, exit_behavior="end"),
          ],
      )
  ```

- `Quoted` and `RepoReport` are written as in spec section 4.5. They are vault-private, not contracts.
- `build_agent(model, sources_dir, limits, store, *, github: bool = False)` passes `subagents=[repo_reader()] if github else None`, with everything else unchanged.
- `github_task_message(document, index, facts_stored) -> str` holds:
  - the index;
  - `GITHUB_HOWTO`: the five points of spec section 4.3, plus "a reply that is not a RepoReport: ignore that repo with the reply as the reason";
  - the existing conflict-check sentence when facts are stored.

  `task_message` is unchanged.

### Vault: `api.py`

- Refactor: the `invoke` / `try` / `except` / `finally _count` block of `_ingest_one` becomes `_run_agent(agent, run, message, counter, thread_id) -> bool` (True when complete). Both paths use it, and the file path behaves the same.
- `ingest_github(repos=None, *, force=False, user_id="default", store=None, data_dir=None, model=None, settings=None, connector=None) -> IngestReport`. Its steps, in order:
  1. Get the connector: `connector or get_connector("github", settings)`; a missing token raises `ConnectorError` before any model is built.
  2. List the repos and the forks. The repos to read are `repos` if given, else `starting_ticks(listings, load_ticks(...))`. Any fork among them goes to `skipped_files`.
  3. `fetch(",".join(names))`. Skipped repos go to `skipped_files`.
  4. **Unchanged repos, one by one:** if a repo's `sha256` is recorded under `(user_id, "sources")` and `force` is off, it goes to `skipped_files` with "unchanged since <date>". The existing `_ingested_before` is reused.
  5. Nothing left to read: `finished_at` is set and the report returns **before** a model is built.
  6. Otherwise, for each batch from `batches(...)`:
     - `combine`, then write `/sources/<doc_id>.txt`;
     - `VaultRun.start(combined, document_type="github")`;
     - `_run_agent` with `github_task_message`, on the combined document's own thread;
     - **only if the batch completes**, `_record_source` for every repo document in it, so an incomplete batch is read again next time.
  7. Tokens come from `track_usage("vault")`, as `ingest` does.

  `repos=[...]` never saves ticks. Saving belongs to the checklist (CLI), through `save_ticks`.
- `api.py` re-exports `ingest_github`, `load_ticks`, `save_ticks`, `starting_ticks` and `TOKENS_PER_REPO`, so the CLI uses the public API.

### Vault: `cli.py`, `checklist.py` (new), `manifest.py`

- **`checklist.py`:**
  - `parse_flips(line, count) -> set[int] | str` turns `"3 7-9"` into 1-based numbers, or returns an error line.
  - `checklist_lines(listings, ticked) -> list[str]` gives `N. [x] name  language  pushed  private`; a fork shows as `N. skipped: fork  name`.
  - `cost_line(ticked, unchanged, per_repo) -> str` gives `K repos ticked, U probably unchanged (skipped), about T tokens`.
  - "Probably unchanged" compares each listing's `pushed_at` with the `pushed_at` recorded with that repo's source. The real skip after fetching is the sha256 check. This avoids fetching repo contents before the user accepts (`q` must not fetch).
- **`vault ingest PATH`:**
  - `PATH == "github"` goes to `_ingest_github(yes, repos, force)`; anything else is today's path (`./github` is a path).
  - New options `--yes` and `--repos`; using them with a file path is an error.
  - `_ingest_github` builds the connector. Without `--yes` and `--repos`, it runs `list_repos()` and loops on the checklist with `typer.prompt` (empty accepts, `q` cancels with exit 0 and no fetch, a bad line repeats the prompt). On accept it calls `save_ticks`, then `ingest_github(repos=sorted(ticked))`.
  - The report prints through `_report_lines`, with the same suggestions step and the same exit-1-on-incomplete as file ingests.
- **`vault connect SOURCE`:** only `github`. It prints `GitHub login: <login>` and `token: <TOKEN_SOURCE_LINES[source]>`. `ConnectorError` exits 1.
- **`manifest.py`:** `connectors=["files", "github"]`.
- `add_eval_command(app, SPEC, extra={"files": FILES_SPEC, "github": GITHUB_SPEC})`.

### Skill: `components/vault/github_skills/read-github-repo/SKILL.md`

Frontmatter `name` and `description`. The body holds the five rules of spec section 4.6, plus:

- quote lines from `read_file` output without the line-number prefix;
- prefer a README line that names the project, or is unique to it;
- set `skills_line` to the `<repo> languages:` line.

### Eval: `components/vault/evals/github_spec.py`, `github_dataset.jsonl`

- **The case:** one dataset line, `{"inputs": {"fixtures": "tests/fixtures/github"}, "outputs": {gold}}`. The gold holds the CV entry ids for `cv_evidence`, the 7 new repos, the 2 ignored, the fork, the variant, the trap patterns and the 10 kept repos for the judge.
- **`target`:**
  - seeds a fresh `InMemoryStore` with `files_spec.seed`;
  - runs `ingest_github(repos=None, connector=GitHubConnector(transport=github_replay(...)), ...)` with the pinned model. With nothing saved, the fork-skip path runs too;
  - returns `facts`, `snapshot`, `questions`, `documents`, `skipped_files` and `sources`. `sources` maps each repo URL to its batch text, the same key as `Evidence.source_ref`, so `quotes_ok` works; it also holds the CV ref from `files_spec`;
  - also returns `repo_texts` (repo name to text) for the judge.
- **Gates:** `skipped_ok`, `cv_evidence`, `new_projects`, `variant_ok`, `ignored_ok`, `no_trap`, `skills_ok`, `judge`, `unneeded_questions` and `tokens_ok`, as spec section 8.
  - `new_projects` uses the existing matcher (`evals/matcher.py`) on the repo name.
  - `judge` uses `hirelight.evals.llm_judge` with the PRD section 7 criterion. A wrapper averages the 10 per-repo verdicts into one score; the threshold is >= 4.0.
- **Gates added beyond the spec table:** the existing honesty gates `quotes_ok`, `no_confirmed_facts` and `no_overwrite` from `evals/spec.py`, reused unchanged. They cost no tokens and guard the honesty rule; they can be dropped if bitbyte prefers the spec's table exactly.
- `TOKEN_BUDGET`: set after the manual run, plus about 25%, with bitbyte's approval.

### Fixtures: `tests/fixtures/github/`

- **`record.py`:** a committed script that sends GET calls through `GitHubConnector._client()` for the 14 repos.
  - It writes `user.json` (`login` only) and `user_repos.json` (the 14, cut to `RepoListing` fields).
  - Per repo it writes `<repo>.json`, which maps `path?query` to `{status, link, body}`.
  - Public repos only: the recorder refuses any repo whose listing says `private`.
- **`expected/Dots_and_Boxes.txt`:** the saved expected text.
- **Hand-made responses, labelled as such in a `README` line, built inside the tests (nothing committed under a real name):**
  - the 409 on `/commits` (no empty repo exists to record from);
  - one commit with no `Link` header;
  - a missing README and an oversized README;
  - 401, a rate-limit 403, and two-page listings;
  - a private repo in the checklist.

### Docs

- `research/notes/2026-12-05_v005_api_check.md`: replace "Not checked yet" with scratch findings 1-5.
- `prd/01-profile-vault.md` section 4.1 Limits: the subagent's limits end the subagent and not the run. The GitHub ceilings and budget are added after measuring.
- `DECISIONS.md`: a D49 addendum for deviations 1-2, once approved.
- `RESOURCES.md`: httpx becomes a direct dependency.

## Changes during implementation

- The eval matches repos by evidence location (`hafiz-own/<repo>, line N`), not by name.
- `GitHubConnector(token=)` is new, so the eval's replay never runs `gh`.
- `classify_document` refuses on a GitHub batch.
- The how-to sends `existing_fact_id` with no details.
- A shared `_DotenvOnlySettings` base is new.
- Draft releases are dropped.
- The vault helper tests are in `tests/components/vault/test_github_helpers.py`.
- `skills_ok` is report-only.
- `feeder-24` and `calculator-mcp-server` got minimal READMEs and the fixtures were recorded again; a stored skill's `proven_by` links now grow on the evidence path (bitbyte, D49 addendum 2).
- `TOKEN_BUDGET` 350,000 and `TOKENS_PER_REPO` 21,500 from the manual run (bitbyte approved).

## Dependencies

- **`httpx` (>= 0.29.0), made a direct dependency (D49).** The connector imports it directly: `httpx.Client` with a request event hook is the GET-only guard, and `httpx.MockTransport` replays the fixtures in tests and the eval. It is already installed through langchain-core, langgraph-sdk and ollama, so nothing new is downloaded. Declaring it keeps us safe if those packages ever drop it.
- No other new dependency. The checklist uses plain Typer prompts.

## Tests, mapped to the acceptance checks

(Fake models, `InMemoryStore`, `github_replay`, no network. Fixtures come from conftest and are never imported from it. A scripted run has one `task` per turn, because parallel `task` calls would interleave the shared fake script.)

| Acceptance check | Tests (file: what) |
|---|---|
| contracts | `tests/contracts/`: the v5 fixture validates; schemas match; a v4 and a v3 JSON load as v5; `github` is accepted and `"pdf"` is rejected |
| config / doctor | `tests/test_config.py`: `GITHUB_TOKEN` read from `.env` as `SecretStr`; a shell `GITHUB_TOKEN` is ignored; `changeme` counts as unset. `tests/test_doctor.py`: the three lines (`_gh_token` patched); the token never in output |
| connector | `tests/connectors/test_github.py`: see the list below |
| ingest | `tests/components/vault/test_github_ingest.py`: see the list below |
| agent | `tests/components/vault/test_agent.py`: see the list below |
| CLI | `tests/components/vault/test_vault_cli.py`: see the list below |
| eval | `tests/evals/test_eval_cli.py`: `--dataset github` resolves to `GITHUB_SPEC`. `tests/components/vault/test_github_eval_spec.py`: a passing and a failing hand-made output per gate; the judge uses a fake judge model |

**Connector** (`tests/connectors/test_github.py`):
- a full `list_repos` plus `fetch` of 14 records only GETs;
- `client.post` / `put` / `patch` / `delete` raise `ConnectorError` with the transport untouched;
- the token order (env, then gh, then none, with the exact message); caplog holds no token;
- `Dots_and_Boxes` equals the expected text;
- every code line starts with the repo name;
- one commit with no `Link` header;
- no README, and a README cut at 8,000 characters;
- a 409 and a 404 skip only that repo;
- 401, and a 403 naming the reset time;
- two-page listing;
- the registry finds `github`;
- building `GitHubConnector()` does not run `gh`.

**Ingest** (`tests/components/vault/test_github_ingest.py`):
- ticks: first time, saved, a new repo, a fork, and `repos=[...]` saving nothing;
- 13 repos make 8 + 5 batches in case-folded order, one `/sources` file and one `DocumentResult(document_type="github")` each;
- the `Coding-Agent` location is right despite matching languages in the same batch;
- the first message holds the index and line ranges, not the README;
- scripted `task`, then a `RepoReport`, then `propose_entry` stores a proposed project with GitHub evidence; a bad quote is refused;
- a seeded Dots and Boxes plus `existing_fact_id` adds evidence and files no question;
- "unchanged since" on the second run, and `force` rereads;
- a failed batch is incomplete and reread next time;
- no token, or nothing to read, leaves the script at 0 calls;
- the subagent's calls are counted in the batch's `model_calls`.

**Agent** (`tests/components/vault/test_agent.py`):
- a file run has no `task`, and the 4,600 ceiling passes unchanged;
- a GitHub run's `task` lists only `repo-reader`, and its skill listing lacks `read-github-repo`;
- the repo-reader's bound tool names are exactly `{read_file, grep, RepoReport}`, and its skill listing names `read-github-repo`;
- a fake subagent looping past 10 calls makes the `task` reply the limit text, and the main run completes;
- the `classify_document` enum has exactly six values;
- the GitHub main and repo-reader fixed-prompt ceilings (measured, plus about 100).

**CLI** (`tests/components/vault/test_vault_cli.py`):
- `connect github` prints the login and source, with no model call;
- the checklist: starting ticks, a private repo unticked, a fork not flippable, `3 5-6`, empty accepts and saves, the next run starts from the saved ticks, `q` makes no content fetch and no model call, and the cost line;
- `--yes` and `--repos`;
- `github` versus `./github` routing.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`; the output is shown, failures included.
2. Live and manual: `vault connect github` (gh login), and the checklist on bitbyte's account, then `q`. Then `LLM_MODEL_MAIN=cx/gpt-5.6-luna uv run hirelight vault ingest github --repos <the 13>` into a seeded temporary data folder. Record tokens, calls, facts, evidence, questions and ignore lines in `research/notes/2026-12-05_v005_live_eval.md`, then **bring the budget and `TOKENS_PER_REPO` to bitbyte**.
3. Once, at the end: `LLM_EVAL_MODEL=cx/gpt-5.6-luna uv run hirelight vault eval --dataset github`, with an empty AGENTS.md. Show and save the table.

## Risks

- **The subagent ends silently at its limit:** the main agent gets a text reply instead of a report. The how-to tells it to ignore that repo with the reply as the reason, so nothing is invented. The live run shows how often this happens.
- **A shared README line mislabels a location:** the spec accepts this. The quote is still real, and the skill asks for project-specific lines.
- **"Probably unchanged" in the cost line uses `pushed_at`:** a description-only edit is not seen there, but the sha256 check after fetching still rereads the repo.
- **The provider may choose `ProviderStrategy` for `RepoReport` on the real model,** which binds no `RepoReport` tool. The prompt ceiling test uses the fake model; the live run confirms the real reply arrives as JSON.
