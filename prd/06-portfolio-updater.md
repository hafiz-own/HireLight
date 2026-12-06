# Component 6: Portfolio updater

| | |
|---|---|
| Status | **v2** (moved out of v1 by bitbyte, 3 Dec 2026, D26). Kept here so the design is not lost |
| Build step | after v1 |
| Depends on | Foundation, Profile vault |
| Agent shape | Recommended: deep agent (reads the portfolio codebase, plans edits, writes files in a sandboxed clone). Decide at the start of the cycle |

## 1. Purpose

Keep the user's portfolio in step with what the Profile vault knows: new projects, skills, roles, certificates and links. It proposes changes, the user approves, and only then are they published.

## 2. What it does

1. **Understand the portfolio**: reads the portfolio repo (structure, framework, where projects, skills and experience live: Markdown, JSON/YAML data files, or components).
2. **Diff against the vault**: finds confirmed facts missing from the portfolio, outdated entries, and portfolio claims with no supporting fact.
3. **Propose changes** as a `PortfolioChange`: a diff in a local clone on a new branch, with the source facts for every added line and screenshots or text previews where possible.
4. **Check the build**: runs the site's build command (if any) and refuses to propose a change that breaks it.
5. **Publish after approval**: opens a pull request (default) or pushes to the branch the user chose, through the GitHub connector with write access limited to the portfolio repo.

## 3. Standalone interface

```bash
uv run hirelight portfolio connect --repo <owner/name> [--build "npm run build"]
uv run hirelight portfolio check            # what is missing, outdated or unsupported
uv run hirelight portfolio propose          # creates the branch + diff locally, shows the approval prompt
uv run hirelight portfolio publish <change_id>
uv run hirelight portfolio eval
```

Python API: `analyse() -> PortfolioReport`, `propose() -> PortfolioChange`, `publish(change_id, decision)`.

## 4. Design notes

- Works on a local clone under `data/portfolio/`; the agent's file tools are limited to that folder (deep-agent `FilesystemBackend` with `virtual_mode=True`, or a sandbox).
- Writing style follows the existing site; no redesigns, only content changes, unless the user asks.
- Honesty rules as the Tailor: every added statement traces to confirmed facts.
- Build check runs in a subprocess with a timeout.

## 5. Functional requirements

- PU-1 Must map where content lives in the portfolio repo and explain it in the report.
- PU-2 Must propose additions, updates and removals with source facts.
- PU-3 Must never publish without approval; PR by default.
- PU-4 Must run the build check when a build command is set.
- PU-5 Must limit file access to the portfolio clone and GitHub write access to that one repo.
- PU-6 Should trigger a check after the vault confirms new facts (Orchestrator later).

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `P-001-connect-and-map` | Connect the repo, clone, map content locations | On a fixture static site, the report lists projects and skills sections |
| `P-002-diff-vs-vault` | Missing, outdated, unsupported content | Fixture vault with one new project yields one addition |
| `P-003-propose-and-build` | Branch, edits, build check, approval request | Broken edit is refused; good edit produces a diff |
| `P-004-publish` | PR or push after approval | Live test (marked) opens a PR on a test repo |
| `P-005-eval` | Eval on fixture sites | Thresholds below |

`PortfolioChange` is added to `src/hirelight/contracts/` at version 1 by the first Portfolio spec (v2, D31).

## 7. Judgment criteria and thresholds

- Unsupported statements added: 0 (hard fail).
- Publishes without approval: 0 (hard fail).
- Build still passes after accepted changes: 100%.
- Judge (pinned): fits the site's existing style >= 4/5.

## 8. Out of scope

Redesigning the site, hosting or deploying it, any UI.

## 9. Decided

- The user must connect GitHub and point HireLight at the relevant portfolio repo (and give its build command, if any). Framework is detected, not assumed.
- Changes land as a pull request by default.
