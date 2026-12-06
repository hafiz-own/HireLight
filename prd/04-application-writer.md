# Component 4: Application writer

| | |
|---|---|
| Status | Draft v1.0 for review (3 Dec 2026) |
| Build step | 5 |
| Depends on | Foundation, Profile vault; uses the Resume tailor's output when present, otherwise the master resume |
| Agent shape | Recommended: `create_agent` or a small deep agent with writing skills. Decide at the start of the cycle |

## 1. Purpose

Write everything an application needs besides the resume: cover letter, application email, and answers to screening questions, under the same honesty rules as the resume.

## 2. Outputs (`ApplicationPack`)

- Cover letter (PDF and text; short, specific to the job and company, 250 to 350 words by default).
- Application email (subject + body) for "send your CV to" jobs, with the tailored resume attached.
- Screening answers for common and job-specific questions (why this company, notice period, expected salary, relocation, work authorisation).
- Short "message to recruiter" variant for LinkedIn or WhatsApp posts (the user sends it).
- Every claim tagged with `source_fact_ids`; questions it cannot answer from facts or preferences are marked "you must answer this", never guessed.

## 3. Standalone interface

```bash
uv run hirelight writer run --job <job_id>           # or --jd job.txt
uv run hirelight writer run --job <job_id> --only cover-letter
uv run hirelight writer answer --question "Why do you want to join us?" --job <job_id>
uv run hirelight writer show <pack_id>
uv run hirelight writer eval
```

Python API: `write_pack(job, resume: TailorResult | None = None, parts=None) -> ApplicationPack`, `answer(question, job) -> Answer`.

## 4. Design notes

- Company context: from the job post itself and, when allowed, a short web search on the company (Tavily) with sources kept.
- Same deterministic validator as the Tailor (shared code in Foundation or a shared `honesty` module), plus a judge for tone and specificity.
- Skills: `cover-letter`, `application-email`, `screening-answers`, with Pakistani-market norms (formal but not stiff, no "Respected Sir/Madam" unless the user wants it).
- Sensitive answers (salary, visa, notice period) only from confirmed preferences.

## 5. Functional requirements

- AW-1 Must produce a cover letter, email and screening answers for a job.
- AW-2 Must tag every claim with existing confirmed fact ids and pass the validator.
- AW-3 Must never guess sensitive answers; mark them for the user.
- AW-4 Must use the tailored resume if present, otherwise the master resume.
- AW-5 Must keep length and tone settings (config).
- AW-6 Should research the company briefly with sources, when web search is enabled.

## 6. Specs

| Spec | Goal | Acceptance (summary) |
|---|---|---|
| `W-001-cover-letter` | Cover letter with tagging and validator | Trap JD: trap skill never appears |
| `W-002-email` | Application email draft + attachment reference | Subject and body follow the rules; attachment path set |
| `W-003-screening` | Screening answers with "you must answer" rule | Salary question with no preference set is marked for the user |
| `W-004-company-context` | Optional company research with sources | Sources listed; works offline with search disabled |
| `W-005-eval` | Eval dataset + judges | Thresholds below |

`ApplicationPack` is added to `src/hirelight/contracts/` at version 1 by `W-001` or the first Writer spec that needs it (D31).

## 7. Judgment criteria and thresholds

- Fabrication: 0 (hard fail).
- Sensitive answers guessed: 0 (hard fail).
- Judge (pinned): specificity to the job and company >= 4/5; tone >= 4/5.
- Length within settings: 100%.

## 8. Out of scope

Sending (Apply and track), the resume itself, any UI.

## 9. Open questions

None blocking.
