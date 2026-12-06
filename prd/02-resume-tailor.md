# Component 2: Resume tailor

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 3 |
| Depends on | Foundation, Profile vault (or `fixtures/contracts/profile.json`) |
| Agent shape | Recommended: deep agent with a Reviewer subagent and a LaTeX skill. Decide at the start of the cycle |

## 1. Purpose

Its only job: given a job, produce the best honest, tailored, one-page resume for it, in the user's own Jake's Resume LaTeX template, plus a clear list of what changed and what is missing.

## 2. Inputs and outputs

**Inputs** (all three supported):
- pasted job description text,
- a job URL (fetched with the shared fetcher; if blocked, ask for the text),
- a `JobPosting` from the Job scout.
Optional: the user's notes for this job ("stress backend", "mention my FYP").

**Outputs** (`TailorResult`):
- `ResumeDocument` (structured content, every bullet with `source_fact_ids`),
- `resume.tex` (the master template filled in) and `resume.pdf`,
- change list: what was added, removed, reordered or reworded versus the master resume, and why,
- gaps: job requirements the profile cannot support (shown to the user, never written in),
- scores: keyword coverage, judge score, page count, compile status, tokens used.

## 3. Standalone interface

```bash
uv run hirelight tailor run --jd job.txt            # or --url <link> or --job <job_id>
uv run hirelight tailor run --jd job.txt --notes "stress backend"
uv run hirelight tailor show <run_id>               # change list, gaps, scores, paths
uv run hirelight tailor master import cv.tex        # register the master Jake's template
uv run hirelight tailor eval                        # run the component eval
```

Python API: `tailor(job: JobInput, notes: str | None = None) -> TailorResult`, `import_master(tex_path) -> MasterResume`.

## 4. Design notes

- **Template, not free LaTeX:** the user's Overleaf `.tex` (Jake's Resume) is the master. Its preamble and macros (`\resumeSubheading`, `\resumeItem`, `\resumeProjectHeading`, skills block) stay fixed. The LLM produces a `ResumeDocument`; a renderer writes it into the template with proper LaTeX escaping. This keeps compiles reliable and ATS-safe.
- **Not limiting the LLM:** the `ResumeDocument` model is flexible: any number of sections in any order, entries of any of the template's kinds, free custom sections (e.g. "Achievements", "Publications"), renamed skill groups, new projects pulled from the vault. The LLM decides what to add, cut, reorder and reword; only the layout macros are fixed. If a needed layout is missing from the template, the change list says so and suggests a template addition (a separate, user-approved change).
- **Steps:** (1) understand the job (`JobRequirements`, or reuse the scout's); (2) retrieve relevant confirmed facts from the vault (semantic search + required skills); (3) plan the resume (which sections, entries and order, what to cut to fit one page); (4) write bullets tagged with `source_fact_ids`; (5) validate; (6) Reviewer judges; (7) render and compile; (8) page-fit loop (if over one page, cut the lowest-value bullets and recompile, at most 3 rounds); (9) change list and gaps.
- **Deterministic validator:** rejects untagged bullets and any number, organisation, date, title or skill not present in the cited facts; rejects any trap requirement present in the JD but not in the profile.
- **Reviewer subagent:** LLM judge (cheaper pinned model allowed) for faithfulness and recruiter quality; can reject the draft with reasons; at most 2 rewrite rounds.
- **Deep-agent skills:** `jakes-resume-latex` (template rules, escaping, what each macro holds, one-page tactics), `tailoring-rules` (honesty, action verbs, quantified impact only when a fact has the number, ATS keywords naturally), `pakistan-cv-norms` (no photo, CNIC or father's name by default).
- **Compile:** Tectonic by default; TeX Live if the user chooses it in settings. Page count checked with pypdf; text extraction round-trip checks name, email, phone and section headings.
- **Cost:** send only retrieved facts and the parsed requirements, never the whole profile; log tokens.

## 5. Functional requirements

- RT-1 Must accept JD text, URL or `JobPosting`.
- RT-2 Must import the user's Jake's Resume `.tex` as the master and render tailored content into it.
- RT-3 Must use only confirmed facts; every bullet carries non-empty `source_fact_ids` that exist.
- RT-4 Must run the deterministic validator and the Reviewer before rendering.
- RT-5 Must compile to PDF with Tectonic or TeX Live (setting) and fit one page by default (setting allows two).
- RT-6 Must output the change list and gaps.
- RT-7 Must never write a gap into the resume.
- RT-8 Must file new information the user gives during tailoring as `proposed` facts in the vault.
- RT-9 Must save each run (inputs, outputs, scores) for later comparison.
- RT-10 Should accept per-job notes from the user.

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `T-001-master-template` | Import and parse the Jake's `.tex`; `ResumeDocument` model; render back to identical-looking PDF | Round trip: master `.tex` to `ResumeDocument` to `.tex` compiles and the PDF text matches the original |
| `T-002-job-understanding` | JD text, URL or JobPosting to `JobRequirements` | On 10 saved JDs, must-haves match hand labels (>= 0.85 F1) |
| `T-003-fact-selection` | Retrieve and rank relevant confirmed facts. D58: one requirement at a time (each requirement -> supporting facts or a gap), skill aliases, hits with their entry; the reader API (`facts`, `fact`, `facts_for_skill`, `search`) grows here; an entry-title index for the model is compared against search alone | Relevant projects ranked in the top 5 on fixtures; recall per requirement measured on 10+ real JDs labelled by hand |
| `T-004-write-and-validate` | Tagged bullets + deterministic validator | Planted fabrications are always rejected (unit tests) |
| `T-005-reviewer` | Reviewer subagent, reject-and-rewrite loop | A seeded fabricated bullet is caught; loop stops after 2 rounds |
| `T-006-render-compile-fit` | Escaping, Tectonic/TeX Live, page-fit loop, round-trip check | Long profile fixture ends at exactly one page and compiles |
| `T-007-change-list-gaps` | Change list versus master, gaps list | Output lists every added, removed and reworded bullet |
| `T-008-eval` | Eval dataset (JDs with traps) + evaluators | Thresholds below met with the pinned model |
| `T-009-master-update` (proposed, D33; order to be decided at the Tailor's cycle) | Help the user bring the master resume up to date: find what the vault knows that the master `.tex` is missing (new roles, projects, skills, certificates) and propose additions for approval | Every proposed addition cites confirmed facts; nothing changes in the master without approval |

`ResumeDocument` and `TailorResult` are added to `src/hirelight/contracts/` at version 1 by `T-001` (D31).

## 7. Judgment criteria and thresholds

- **Fabrication:** 0 trap skills or unsupported claims across the eval set (hard fail).
- **Compiles:** 100% of eval runs.
- **Page limit:** 100% within the configured pages.
- **Keyword coverage:** reported per JD (share of must-haves the profile supports that appear in the resume); target >= 0.8 of supportable must-haves.
- **Recruiter judge:** average >= 4/5 on relevance and clarity (pinned judge model).
- **Tokens:** median under 20K per resume.

## 8. Out of scope

Cover letters and emails (Application writer); sending (Apply and track); finding jobs (Job scout); a UI.

## 9. Decided

- ~~The real master `.tex` lives in `data/master/` (git-ignored); the repo holds a dummy Jake's Resume sample with fake data (D26).~~ Superseded by D32 (4 Dec 2026): fixtures, including the master `.tex` in `fixtures/master/`, use bitbyte's real CV and are committed. The working copy still lives in `data/`.
