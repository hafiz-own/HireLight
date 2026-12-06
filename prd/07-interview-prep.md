# Component 7: Interview prep (optional, last)

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 8 (optional) |
| Depends on | Foundation, Profile vault; uses the job and the tailored resume when present |
| Agent shape | Recommended: agent with web search and a mock-interview loop. Decide at the start of the cycle |

## 1. Purpose

Help the user prepare for an interview on a shortlisted job: what to expect, what to revise, and a practice run.

## 2. What it does

1. **Brief:** company summary (with sources), role summary, likely interview format.
2. **Likely questions:** technical (from the JD's must-haves), project deep-dives (from the facts the resume uses), behavioural, and Pakistan-market HR questions.
3. **Revision list:** gaps between the JD and the profile, with short study pointers.
4. **Mock interview:** text-based question and answer loop with feedback per answer and a final summary. (Voice can come later, building on the Lab 11 voice material.)

## 3. Standalone interface

```bash
uv run hirelight prep brief --job <job_id>
uv run hirelight prep questions --job <job_id>
uv run hirelight prep mock --job <job_id> [--rounds 5]
```

## 4. Functional requirements

- IP-1 Must ground questions in the JD and the user's facts.
- IP-2 Must cite sources for company information.
- IP-3 Must give actionable feedback per mock answer and a summary.
- IP-4 Must save sessions for later review.

## 5. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `I-001-brief-and-questions` | Brief + likely questions | Questions reference JD must-haves and the user's projects |
| `I-002-mock` | Mock interview loop with feedback | A scripted fake-model session completes and saves |
| `I-003-eval` | Judge question relevance and feedback quality | Thresholds below |

## 6. Judgment criteria and thresholds

- Judge (pinned): question relevance >= 4/5; feedback usefulness >= 4/5 on 5 saved sessions.

## 7. Out of scope

Voice (later), scheduling interviews, any UI.
