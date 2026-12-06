# Component 5: Apply and track

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 6 |
| Depends on | Foundation; uses Resume tailor and Application writer outputs when present (any `ApplicationPack` works) |
| Agent shape | Recommended: plain pipeline with human-in-the-loop approval; a small agent only to classify employer replies. Decide at the start of the cycle |

## 1. Purpose

Get applications out the door safely and keep a record of everything: send email applications after the user approves them, prepare handoff packs for every other channel, track status, and pick up employer replies.

## 2. What it does

1. **Choose the channel** from the job's apply method: email, ATS form, job board, LinkedIn/Indeed, WhatsApp/Facebook post, government portal (see Appendix A).
2. **Email:** builds the message (from the Writer's pack, or a minimal default), creates an `ApprovalRequest` showing recipient, subject, body and attachments, and sends through Gmail **only on approve**. Edit lets the user change it first; reject records why.
3. **Everything else:** a handoff pack (tailored PDF, cover letter, answers, apply link, checklist) and "Applied?" follow-up.
4. **Track:** one record per job and application with status (`new`, `shortlisted`, `tailored`, `ready`, `sent`, `handed_off`, `applied`, `interview`, `rejected`, `offer`, `withdrawn`), dates, channel, file paths and notes.
5. **Replies:** reads replies to threads HireLight sent (Gmail read scope limited to those threads by query), classifies them (interview, rejection, offer, other) and proposes a status change for the user to confirm.
6. **Reminders:** deadlines for shortlisted jobs and follow-up nudges (for example 7 days after sending).

## 3. Standalone interface

```bash
uv run hirelight apply connect gmail                   # OAuth, scopes: send + read
uv run hirelight apply send --job <job_id> [--dry-run] # shows the approval prompt
uv run hirelight apply handoff --job <job_id>          # builds the pack folder
uv run hirelight apply status [--state sent]
uv run hirelight apply set <job_id> interview
uv run hirelight apply replies                         # check replies, propose status changes
uv run hirelight apply export tracker.csv
```

Python API: `prepare(job, pack) -> ApprovalRequest`, `execute(approval_id, decision)`, `handoff(job, pack) -> Path`, `tracker()`, `check_replies() -> list[StatusProposal]`.

## 4. Design notes

- Gmail API with OAuth (app in Testing mode, the user as test user). Scopes: `gmail.send` and `gmail.readonly` (reply checks query only HireLight's own threads).
- Approval is enforced in code, not only by the agent: `execute()` refuses without an approve decision for that exact `ApprovalRequest` (hash of recipient, subject, body and attachments). When the Orchestrator wraps this as a tool, `interrupt_on` adds the agent-level pause on top.
- Daily send cap (default 5) and one send per job.
- Dry-run mode writes the `.eml` to `data/outbox/` so the whole flow is testable without Gmail.
- Optional later: Playwright helper that opens an ATS form on the laptop and pre-fills it; the user clicks Submit.

## 5. Functional requirements

- AT-1 Must never send without an approve decision for that exact message (test).
- AT-2 Must enforce the daily cap and never send the same job twice.
- AT-3 Must build handoff packs for non-email channels.
- AT-4 Must track every job and application with status history.
- AT-5 Must read replies only from HireLight's own threads and propose, not apply, status changes.
- AT-6 Must support dry-run with no Gmail.
- AT-7 Should remind about deadlines and follow-ups.
- AT-8 Should export the tracker to CSV.

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `A-001-tracker` | Application records, status history, CLI | Status changes are stored with timestamps |
| `A-002-approval-and-dry-run` | `ApprovalRequest` flow and `.eml` dry-run | Without approval nothing is written or sent (test) |
| `A-003-gmail-send` | Gmail OAuth connector, send, cap | Live test (marked) sends to the user's own address |
| `A-004-handoff` | Handoff pack per channel | Pack folder has PDF, letter, answers, link, checklist |
| `A-005-replies` | Reply reading and classification | Saved reply fixtures classified correctly; proposals only |
| `A-006-reminders` | Deadline and follow-up reminders | Due reminders listed on the right dates |
| `A-007-eval` | Reply-classifier eval | Thresholds below |

`Application` is added to `src/hirelight/contracts/` at version 1 by `A-001-tracker`; `ApprovalRequest` comes from Foundation `F-007` (D31).

## 7. Judgment criteria and thresholds

- Unapproved sends: 0 (hard fail, test).
- Duplicate sends: 0 (hard fail, test).
- Reply classification accuracy >= 0.9 on 20 saved replies.

## 8. Out of scope

Writing content (Writer), tailoring (Tailor), any UI.

## 9. Decided

- Government portals (NJP, FPSC, PPSC, NTS): no automation; discover, remind and give a checklist only (bitbyte, 3 Dec 2026, D26).

---

## Appendix A. Apply channels (carried over from PRD v0.11 section 7b)

| Channel | Apply button does | Human step left | Why |
|---|---|---|---|
| Email ("send CV to ...") | Sends from the user's Gmail (`gmail.send`) with the tailored PDF | None after the tap | The only channel a job seeker can automate legally end to end |
| ATS forms (Greenhouse, Lever, Workable, JazzHR, SuccessFactors, Hirestream) | Sends the handoff pack and the apply link; later, a local Playwright helper pre-fills the form | User checks the form, solves any CAPTCHA, clicks the employer's Submit | Submitting through ATS APIs needs the employer's secret key |
| Job boards (Rozee, Mustakbil, BrightSpyre) | Handoff pack + link | User logs in and applies | Login required; no candidate API |
| LinkedIn, Indeed, Glassdoor | Handoff pack + link | User applies on the site | Applying needs the user's personal account |
| WhatsApp / Facebook "DM me your CV" | Drafts the message and attaches the PDF for the user to send | User sends from their own WhatsApp | No legal sending API for personal chats |
| Government (NJP, FPSC, PPSC, NTS) | Checklist, deadline reminder, link | Everything on the portal | CNIC, PAK-ID, fee payment |
