# Component 1: Profile vault (shared memory)

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 2 |
| Depends on | Foundation |
| Agent shape | **Deep agent** (D42, 4 Dec 2026): see section 4.1 |

## 1. Purpose

HireLight's single, verified memory of the user. It knows everything about the user that can be backed by evidence, keeps it fresh, and serves it to every other component. It is the only writer of facts.

## 2. What it does

1. **Ingest anything.** The user hands it any file or connects a source: CV (PDF and the Overleaf `.tex`), GitHub, LinkedIn data export, certificates, transcripts, project write-ups, Drive files, plain notes.
2. **Reason first.** For each source it decides what kind of document it is, what is worth remembering, what conflicts with existing facts, and what is unclear. It does not blindly add everything.
3. **Ask questions** when evidence is ambiguous or incomplete ("Your CV says 2024 for the FYP but the repo starts in 2023: which is right?", "Was this a team project? What was your part?"). Questions are stored as `VaultQuestion`s and answered in the CLI (later the UI).
4. **Propose facts.** New and changed facts are saved with status `proposed` and their `Evidence`. The user confirms, edits or rejects them. Only `confirmed` facts can be used in any generated document.
5. **Keep fresh.** On demand, plus an optional daily check (GitHub new repos, commits, READMEs, releases), which produces proposals and questions, never silent changes.
6. **Serve.** `ProfileReader` API for other components: facts by kind, by skill, by relevance to a query (embeddings), preferences, contact. Accept `proposed` facts filed by other components.

## 3. Standalone interface

```bash
uv run hirelight vault ingest <file-or-folder>     # any file type
uv run hirelight vault connect github              # token, choose repos (saves the checklist ticks)
uv run hirelight vault sync [--source github|files]  # on-demand refresh (V-006, D50)
uv run hirelight vault daily [--last]             # the daily check, run by your scheduler
uv run hirelight vault review                      # confirm / edit / reject proposed facts
uv run hirelight vault questions                   # answer open questions
uv run hirelight vault show [--kind project]       # what HireLight knows
uv run hirelight vault prefs                       # roles, city, remote, salary floor (unset by default)
uv run hirelight vault export profile.json         # shared-format export (--confirmed-only: what components see)
uv run hirelight vault import profile.json         # restore an export: every fact comes back as proposed (D53)
uv run hirelight vault search "<query>"            # confirmed facts by meaning, as components see them (V-007)
uv run hirelight vault reindex [--all]             # make confirmed facts searchable (V-007)
```

Python API: `ingest(source) -> IngestReport`, `sync(source=None) -> IngestReport`, `pending_facts()`, `confirm(fact_id, edits=None)`, `reject(fact_id)`, `open_questions()`, `answer(question_id, option=None, text=None)`, `dismiss(question_id, reason=None)`, `add_user_fact(kind, text, part_of=None)` (V-003, D47), `reader() -> ProfileReader`, `reindex()`, `file_proposal(component, kind, text, user_words, ...)` (V-007, D51).

## 4. Design notes

- **Fact model:** atomic, true statements (`kind`: education, experience, project, skill, certificate, achievement, publication, other), with `details` (org, role, dates, tech, numbers, links) and one or more `Evidence` items. Contact details are not facts: they live in `Profile.contact` (F-003). Skills link to the facts that prove them (a skill with no proving project or job is marked "claimed").
- **Conflict handling:** a new statement that contradicts a stored fact that is not rejected becomes a question, never an overwrite (V-003, D47). Code catches same-entry clashes it can check (dates, CGPA, project link; identity by org + role or degree, or project name) and stores no second entry; the agent catches meaning-only clashes with the `conflict-check` skill. The new value lives only in the question's options, each the fact's whole text and details with evidence; option 0 keeps the stored fact. Answers need no model call: picking an option edits the fact, and a typed answer can edit a fact, add one in the user's words, or stay an answer. A question is never asked twice (same text, or the same field and new value). A new bullet >= 85 similar to a bullet under the same entry is refused with a pointer to it, so the agent adds evidence or asks; code never merges on a fuzzy match (D46). When facts are stored, the run's first message names the `conflict-check` skill.
- **GitHub reading (V-005, D49):** code reads, with GET requests only, the repos the user ticks in a checklist at `vault ingest github` (public non-forks ticked at first, private unticked, forks never; the ticks are saved in `data/`): README, description, topics, languages, commit count with first and last commit dates, releases. The token is a read-only `GITHUB_TOKEN` from `.env`, else the `gh` login. Forks are skipped. A repo becomes a project entry only after the `repo-reader` subagent has summarised what it does; a repo matching a stored project adds evidence to it. The contribution share is not used (bitbyte, D49); pinned repos (GraphQL only) are deferred. V-010 (D55): unless `--force`, a ticked repo whose listing `pushed_at`, `updated_at` and `default_branch` equal the values saved at its last read gets one releases GET instead of a download, and is skipped (`unchanged since <date> (listing)`) when its releases line is the same too; a hash skip saves the new values; the listing is fetched once per command. An unchanged run over 29 repos: 31 GitHub requests instead of 178.
- **LaTeX CV:** the Overleaf `.tex` (Jake's Resume) is parsed for structure and bullets; it is also kept as the master resume for the Tailor.
- **Skills (deep-agent skills):** `read-cv`, `read-github-repo`, `read-certificate` (certificates and transcripts), `read-document` (project write-ups and notes, V-004, D48), `conflict-check`. Each describes how to read that source and what a good fact looks like (`read-github-repo` belongs to the repo-reader subagent, section 4.1).
- **Embeddings and the reader (V-007, D51):** a confirmed fact is embedded (local Ollama nomic-embed-text, with the `search_document:` / `search_query:` prefixes its model card requires) when it is confirmed or edited. What is embedded is the fact's text, its parent entry's text and the tech, so a bullet matches its project's stack. A confirm never fails because Ollama is down: the fact is marked not searchable, `vault review`, `vault show` and `doctor` report the count, and `vault reindex` embeds it later. `ProfileReader.search(query, limit, kind=, min_score=, rerank=)` returns `FactHit`s (fact and score): the vector score plus 0.05 per query term naming the fact's skill or tech (at most 0.15), optionally reordered by the `cheap` model. `facts_for_skill(name)` returns the skill, the facts proving it, and entries whose tech names it (one-way token match: "Node" ~ "Node.js", "Java" is not "JavaScript", a bare "JS" proves no "Node.js"). Proposed facts are never embedded or returned. V-011 (D57): the search text also holds `repo: <name>` for a GitHub link, and each query word found in a fact's search text adds 0.15 (at most 0.30); a word found in no fact is matched as a typo (6+ letters, 1 edit). `no_close_match(query, hits)` flags a top hit with no query word and a similarity under 0.70, and `vault search` then prints `No close match (best: ...)`.
- **Proposals from other components (V-007, D51):** `file_proposal(...)`, plain Python. It takes one fact per call, with the user's words as the evidence (`source_type="user"`, `source_ref=<component>`), always `proposed`, with `proposed_by=<component>`. The same text adds evidence (D45); a clash code can see opens a question (D47); a similar bullet is stored for review. It waits up to 5 s for the vault lock. Review shows `| from <component>`.
- **Daily check:** off by default; enabled in settings; runs from the CLI scheduler now and the Orchestrator later. V-006 (D50): `vault daily` runs one check and exits, started by the user's own cron or systemd timer; it does what `vault sync` does (GitHub: saved ticks plus new public non-forks, skipped with a tip when no checklist was ever confirmed; files: recorded paths whose bytes changed) under a token cap (`[vault.daily] max_tokens`, 100,000) counted on tokens spent. A repo is read again only when its text changes outside the commits line. The last daily report is saved and summarised in `vault review` and `vault show`. One vault run at a time (a lock in `data/`). Measured: a batch of one repo costs about 63K tokens on the pinned model, so the cap covers about one GitHub batch a day; evidence on confirmed facts may grow, their status, text and details never change.

### 4.1 Agent shape (D42)

- **Deep agent core.** `create_deep_agent` builds the vault agent in `agent.py`. Plain-Python `api.py` handles connectors, storage, review, the reader and the report, and runs one agent run per `SourceDocument`, each on its own thread. Model role `main`.
- **Subagents:** none in V-001 to V-004; the skills do the work. V-005 adds a `repo-reader` subagent (with the `read-github-repo` skill) so each repo is summarised in its own context; it is added only to GitHub runs and returns a structured summary, and the main agent proposes (D49). The general-purpose subagent is off.
- **Backend** (`CompositeBackend`):
  - `/sources/`: `FilesystemBackend(root_dir=data/vault/sources, virtual_mode=True)`. It holds each document's extracted text (`<doc_id>.txt`) and the original images, so the agent can read certificates with vision. Writes are denied with `FilesystemPermission`. The agent can grep past sources when checking conflicts, and the user can open the same files.
  - `/memories/`: `StoreBackend` in the Foundation LangGraph store, namespaced by `user_id` (added in V-002 with the memory flow, D43).
  - Everything else: `StateBackend` (scratch for one run).
- **Tools** (the only way the agent changes anything):
  - `propose_fact` stores a `proposed` fact after checking it in code: the kind is valid, the evidence quote occurs in the source text, and it is not an exact duplicate.
  - `ask_question` stores an `open` `VaultQuestion`.
  - `classify_document` sets the document type (`cv`, `certificate`, `transcript`, `project_doc`, `notes`, `other`) and, for a certificate or transcript, the holder's name, which code compares with the stored contact name: all words shared is the user's, some shared asks a question, none shared ignores the whole document; it must come first (V-001, V-004, D48).
  - **Images** are transcribed by vault code with the `vision` model role before the run (one call; the image kept in `/sources/`, the transcript as `<doc_id>.txt`); quotes are checked against the transcript and evidence says `vision transcript, line N`. Scanned PDFs are skipped with a reason (V-004, D48).
  - `ignore_item` records an "ignored, because..." line for the `IngestReport`.
  - `find_facts(kind, query)` returns existing facts so the agent can spot conflicts and duplicates.
  - `suggest_memory(note, reason)` stores a pending memory suggestion (see Memory; V-002, D43).
  - `propose_contact` saves the contact from a CV header when none is stored, never overwriting (V-001, D43).
  - `propose_entry` stores an education, experience or project entry and all its bullets in one call; code sets each bullet's `part_of`, and a bad bullet quote refuses only that bullet (V-001b, D45).
  - `propose_skills` stores every item of one skills line as a `skill` fact; each item must occur in the line's quote (V-001b, D45).
  - `propose_fact` stays for single facts (certificates, interests, achievements, non-CV files). When any of the three meets a stored fact of the same kind and text, code adds the quote as evidence instead of refusing (V-001b, D45).
  - The model sees only `read_file` and `grep` of the harness tools: `ls`, `write_file`, `edit_file`, `delete` and `glob` are hidden through the harness profile's `excluded_tools`. `FilesystemPermission` stays the guard (V-001b, D45).

  The agent can never confirm a fact.
- **Human in the loop:** the user confirms, edits or rejects facts after the run (`vault review`) and answers questions in `vault questions`. There is no `interrupt_on`, because nothing leaves the machine.
  - Review is plain Python (V-002, D46). A bullet is confirmed only after its entry. `ProfileReader` returns only confirmed facts whose parent is confirmed, with `proven_by` cut to confirmed ids.
  - Rejecting an entry never loses a bullet silently: a bullet with the same text elsewhere is rejected with its evidence moved; a similar one (rapidfuzz >= 85) or a unique one waits for the user (move, merge as duplicate, reject on purpose, or cancel). Orphans from imports are shown in `vault review` and `vault show`.
  - A user edit keeps the document wording in `Fact.original_text` (v2), so a re-ingest does not bring it back.
- **Memory** (built in V-002, D43, D46): deepagents' `MemoryMiddleware` loads `/memories/AGENTS.md` with a short read-only template passed in `middleware=`, not `create_deep_agent(memory=...)` (its stock prompt says to save with `edit_file`). A user rule wins over a skill instruction. It holds how-to-work notes only (for example what not to propose, or how to word facts), never facts about the user.
  - The agent only reads it: writes to `/memories/` are denied, so an ingested document cannot plant a lasting instruction.
  - The agent may call `suggest_memory`. At the end of an interactive `vault ingest`, the CLI asks the user y / n / edit for each suggestion. Suggestions from unattended runs (daily check) wait for `vault review`.
  - Vault code also writes a note when the user says "save as rule" after rejecting a fact with a reason (V-002) or after answering a question (V-003), or runs `vault remember "..."`. `vault memory` lists rules and `vault forget <n>` removes one.
  - Code refuses a rule over 300 characters, one that contains an email, phone or CNIC, and any write past 4,000 characters. Suggestions are `MemorySuggestion` contracts listed per document in `IngestReport` v3.
  - Only vault code writes `AGENTS.md`. Tests enforce this and the no-facts rule in the first spec that touches memory.
- **Limits:** `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` on every run. Tokens are logged with `llm.track_usage("vault")` and reported in the `IngestReport`. `IngestReport` v2 reports model calls, tool calls and input and output tokens per document. Budgets on the pinned eval model: a `.tex` CV ingest <= 80K tokens, a PDF <= 78K (hard eval gate `tokens_ok`; 60K until V-008, which measured up to 73,719 in 18 runs, D52), the vault eval (5 CV cases) <= 380K per run and 3 runs per eval (V-008), a planted note (`.md`, V-003) <= 70K, the files eval (V-004, D48) per file 15K to 75K and <= 235K in total, and a fixed prompt (system + tool schemas + the memory template) <= 4,600 tokens (measured 4,499 in V-004 and 4,233 in V-003 with an empty AGENTS.md; 3,922 in V-002; 3,800 in V-001b) (D45, D46, D47).
  - **GitHub runs (V-005, D49):** the repo-reader has its own limits (10 model calls, 20 tool calls) with `exit_behavior="end"`, so a limit ends that subagent, not the run: the limit text becomes the `task` reply and the main agent ignores that repo with the reply as the reason. The main agent's call limits do not see the subagent's calls, but `RunCounter` and token tracking do, so the report's calls and tokens include it. GitHub fixed-prompt ceilings with an empty AGENTS.md: main agent <= 5,000 (measured 4,864), repo-reader <= 2,000 (measured 1,868); file and CV runs keep 4,600. The GitHub eval (13 repos, two batches) <= 350,000 tokens (manual run 278,360 x 1.25); the checklist's cost line uses 21,500 tokens per repo.

## 5. Functional requirements

- PV-1 Must accept PDF, .tex, .docx, .md, .txt and images (vision model) through the file connector.
- PV-2 Must classify each source and produce an `IngestReport`: facts proposed, facts unchanged, conflicts, questions, items ignored with reasons.
- PV-3 Must never mark a fact confirmed without the user. Contact details are not facts: those the user typed in `prefs`, or the header of the user's own CV (saved only when no contact exists, never overwritten, D43), need no confirmation.
- PV-4 Must keep `Evidence` for every fact.
- PV-5 Must turn contradictions and ambiguities into `VaultQuestion`s.
- PV-6 Must read GitHub repos the user allows, through a token with read scope (or a GitHub MCP server via `MCPAdapter`). V-005 uses a read-only `GITHUB_TOKEN`, falling back to the `gh` login behind a GET-only client; the MCP server is deferred (D49).
- PV-7 Must support on-demand sync and an optional daily check that only proposes.
- PV-8 Must accept `proposed` facts from other components and show their origin.
- PV-9 Must expose `ProfileReader`, including semantic search over confirmed facts.
- PV-10 Must store preferences: target roles, cities (default from the profile, e.g. Lahore), remote OK, experience level (from the profile), salary floor (unset by default), daily send cap.
- PV-11 Must export and import the profile in the shared JSON format. (V-009: an import proposes every non-rejected fact and never overwrites the contact, D53.)
- PV-12 Should support LinkedIn data export (zip/CSV) and Google Drive files.

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `V-001-cv-ingest` | Ingest the CV (PDF + .tex) into proposed facts with evidence | On bitbyte's CV fixture: facts extracted match a hand-checked list (precision and recall thresholds below) |
| `V-001b-vault-cost` | Cut the vault agent's token cost before more specs build on it (D44): entry-level proposal tools, hide unused harness tools, CV text in the first message, turns and tokens per document in the report | Measured token budgets per CV ingest and per eval, with V-001's recall, precision and hard gates still passing |
| `V-002-review-flow` | Confirm, edit, reject facts in the CLI; preferences; the memory flow (`suggest_memory`, `AGENTS.md`, "save as rule", `vault remember`, D43) | Only confirmed facts are returned by `ProfileReader` (test) |
| `V-003-questions` | Conflict and ambiguity detection, question queue, answering updates facts, "save as rule" after an answer (moved from V-002, D46) | Planted contradictions in a fixture produce questions, not overwrites |
| `V-004-any-file` | Reason about arbitrary files (certificate image, transcript, project doc, notes) | Each fixture file yields the expected kinds of facts or an "ignored, because..." line: `vault eval --dataset files` (7 cases, own budget, D48) |
| `V-005-github` | GitHub connector (repos ticked in a checklist, GET only), repo-to-project reasoning with a `repo-reader` subagent (D49) | On saved API fixtures: correct project facts, forks and tutorial repos handled sensibly: `vault eval --dataset github` with the GitHub judge |
| `V-006-sync-and-daily` | On-demand sync and optional daily check producing proposals only | A new repo in the fixture produces one proposal and no confirmed change |
| `V-007-reader-and-search` | `ProfileReader` API, embeddings, cross-component proposals (D51) | On bitbyte's real profile, "Python backend API job", "C++ game developer" and "SQL database design role" rank Text to Scene, Space Invaders and Inventory Management first (the PRD's React query had nothing to find, D51) |
| `V-008-eval` | Vault eval dataset and evaluators, including the second sample CV (a classmate's, with consent), repeated runs (CV cases 3x), and a meaning-based second matching pass for unmatched bullets (nomic, cosine >= 0.82), all run by `vault eval --all` (D52) | Every section 7 row met with the pinned model: `research/notes/2026-12-06_v008_live_eval.md` |
| `V-009-vault-gaps` | Gaps found writing `docs/vault-guide.md`: `vault export` / `vault import` (PV-11), `vault connect github` chooses repos, a pointer for a reworded entry at a stored organisation, `HIRELIGHT_CONFIG` from `.env`, one-line missing-key errors, `eval --case` (D53) | Offline tests; the planted case 3x still finds >= 0.9 of its conflicts; a `.tex` smoke ingest keeps recall and precision 1.00 |

## 7. Judgment criteria and thresholds

- **No unconfirmed fact leaks:** 100% (hard rule, unit test).
- **CV extraction:** recall >= 0.9 and precision >= 0.95 against a hand-checked fact list for bitbyte's CV and one other sample CV (Abdullah's, D52), on every one of 3 runs.
- **Conflict detection:** planted contradictions produce questions (>= 0.9 found over all runs of the eval set, D52), no silent overwrite (100%).
- **GitHub summaries:** an LLM judge (pinned model) rates "accurate description of the repo and the user's role" >= 4/5 on average over 10 repos.
- **Question quality:** no more than 1 unnecessary question per source on the eval set.

## 8. Out of scope

Writing resumes or portfolios; job search; any UI (the Orchestrator adds one).

## 9. Open questions

- None blocking. The V-004 eval file types are settled (D48).
