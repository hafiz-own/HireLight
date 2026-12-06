# Building HireLight with Claude Code: a step-by-step guide

For bitbyte. How to build HireLight one component at a time, understand every step, and keep the core decisions in your hands. Written 3 Dec 2026.

## 1. Models

| Work | Model | Why |
|---|---|---|
| Choosing the agent shape, interviews, specs, plans, contract changes, reviews, hard debugging | **Opus** | Better at catching design mistakes and inconsistencies early, which is where the cost of a wrong decision is highest |
| Implementing tasks from an approved plan, writing tests, small fixes, refactors inside a spec | **Sonnet** | Fast and strong once the work is clearly specified |

The easiest way to get exactly this split is Claude Code's **`opusplan`** model setting: it uses Opus while you are in plan mode and Sonnet when it executes. Run `/model` in Claude Code and pick it (check the list, names change between versions).

Switch to Opus by hand (`/model opus`) when Sonnet:
- fails at the same fix twice,
- starts guessing LangChain or Deep Agents APIs,
- needs to change a shared contract or something across components.

Switch back afterwards. If your plan's usage limits allow it, Opus for everything is also fine; the split mainly saves usage.

## 2. One-time setup

1. You create the private GitHub repo `hirelight` and run `git init` in `LABS/Lab10/hirelight` (this folder is the repo root).
2. Open Claude Code in that folder. **Do not run `/init`**: `CLAUDE.md` already exists and `/init` would rewrite it.
3. Add the LangChain docs MCP server so Claude checks current APIs instead of memory (see the LangChain docs site for the MCP URL; `claude mcp add ...`).
4. Start in the default permission mode (Claude asks before edits and commands) for the Foundation, so you see everything it does. Once you trust the rhythm, accept edits automatically but keep commands on ask.
5. Keep `docs/journal.md`: a short entry per spec (what was built, decisions, course concepts used). It helps you understand the build and gives you material for class.

## 3. Who decides what

| You decide | Claude may decide (and must tell you in the plan) | Claude must stop and ask |
|---|---|---|
| Agent shape of each component | Internal function and file names | Any shared contract change |
| Shared contracts and their fields | Test structure and fixtures | Any new dependency |
| Judgment criteria and thresholds | Small refactors inside the current spec | Anything outside the current spec |
| Scope: what is in or out of a spec | Error messages, logging details | A plan step that turns out wrong |
| Connectors and their permissions | | Skipping or weakening a test |
| UX of the Orchestrator | | Anything that sends, publishes or deletes |

`CLAUDE.md` already tells Claude this. The prompts below repeat it where it matters.

## 4. The loop for each component

Use `/clear` before each new spec so the context is clean. Use `/compact` if a spec runs long. Press `Shift+Tab` to enter plan mode. Press `Esc` to interrupt Claude if it goes the wrong way.

### Step 0. Start the component and decide its shape (plan mode, Opus)

```
We are starting component <N: name>. Read PRD.md and prd/<NN-name>.md. Do not write code.
Help me decide the agent shape: give 2 or 3 options (deep agent, create_agent, LangGraph
workflow, plain Python, or a mix), with the tradeoffs for quality, testability, cost and
how well each teaches the course concepts. Recommend one and say why. Also propose the
subagents, skills, tools and memory it would need. Wait for my decision, then record it
in research/DECISIONS.md and in the component PRD.
```

### Step 1. Interview (Opus)

```
Next spec: <ID-name> from prd/<NN-name>.md. Interview me until you can write the spec.
Ask about behaviour, inputs and outputs, edge cases, judgment criteria and what is out
of scope. Ask 3 to 5 questions at a time. Where you have a sensible default, propose it
so I can just say yes.
```

### Step 2. Spec (Opus)

```
Write specs/<component>/<ID-name>/spec.md from specs/TEMPLATE-spec.md using my answers.
Acceptance checks must be exact commands or tests. List open questions at the end. Stop
for my approval.
```

Read it fully. Push back on anything vague. Approve with "spec approved".

### Step 3. Plan (plan mode, Opus or opusplan)

```
Plan this spec in plan mode and write plan.md next to the spec: files to add or change,
functions and models, contracts touched, test list, new dependencies with reasons.
Then explain the plan to me like a lesson: the data flow in a small diagram, what each
file does, and where course concepts appear (tools, middleware, HITL, memory, RAG,
subagents, evals). Finish with two lists: decisions you made yourself, and decisions you
need from me.
```

Answer the second list. Approve with "plan approved".

### Step 4. Tasks

```
Break plan.md into small tasks in tasks.md (each one testable on its own). Show me the
list before starting.
```

### Step 5. Implement one task at a time (Sonnet)

```
Implement task 1 only. Tests first where practical. When done, stop and show: the files
changed, a 5-line summary of what the code does, and the test output.
```

Then `continue with task 2`, and so on. Read the diff of core files yourself (contracts, `agent.py`, anything with approvals or honesty checks). Ask freely:

```
Walk me through <file> as if teaching it: what each function does and why.
What did you assume that is not in the spec?
What would break if <X> happened?
```

### Step 6. Verify

```
Run every acceptance check in the spec, plus uv run pytest and uv run ruff check .
Show me the full output, including failures. Then compare what was built with the spec
and CLAUDE.md, and list any deviations.
```

### Step 7. Commit and journal

```
Commit this spec as one commit (or a short series) on a branch named after the spec.
Then add an entry to docs/journal.md: what was built, decisions made, course concepts
used, anything students could learn from it. Do not start the next spec.
```

### Step 8. Close the component (after its last spec)

```
Run the component eval (uv run hirelight <component> eval) with the pinned model and show
the results against the thresholds in its PRD. If anything fails, propose fixes as new
specs; do not patch silently.
```

## 5. Useful prompts at any time

**Stuck or debugging** (switch to Opus first):
```
Stop changing code. List 3 likely causes, check the current docs (LangChain docs MCP) for
the APIs involved, then propose one fix and how we will know it worked.
```

**Research** (keeps the "save everything" rule):
```
Research <topic>. Save full findings to research/notes/<date>_<topic>.md, add resources
to RESOURCES.md, and tell me at the top of your reply anything you would exclude or defer
and why. Do not change the PRDs until I decide.
```

**Drift check** (every few specs):
```
Check the codebase against CLAUDE.md and the PRDs: contracts defined outside contracts/,
models created outside llm.py, outward actions without approval, untested adapters.
List what you find; do not fix yet.
```

**Change of mind:**
```
I want to change <decision>. Show me every PRD section, spec, contract and file it
affects before changing anything.
```

## 6. Order and the Monday demo

Follow `PRD.md` section 9: Foundation (F-001 to F-008), then Profile vault, then Resume tailor, then Job scout, Application writer, Apply and track, Interview prep (optional), then the Orchestrator and web UI. Portfolio updater is v2.

For Lab 10 on Monday 7 Dec, show what is built and solid. Realistically that is the Foundation and part or all of the Profile vault, possibly the start of the Tailor. A working vault already shows deep agents, skills, memory, structured output, questions back to the user and evals. Quality over reach.
