# Resume tailoring techniques and a buildable architecture for a student AI job agent (late 2026)

Scope note: researched 2026-11-22. LangChain facts come from the official docs (docs.langchain.com, read through the LangChain docs MCP server). Model names in LangChain code samples (e.g. "gpt-6.1-sol") are copied from the docs and are placeholders. Several sub-questions (JSON Resume schema details, pdfplumber/pypdf, Ollama embedding model names, Pakistan-specific CV norms) could not be verified this session and are listed under Gaps rather than asserted.

## 1. ATS reality: parsing, ranking, the "75% rejected" myth, formatting, PDF vs DOCX

### Takeaway
There is no evidence that ATSs silently reject about 75% of resumes. Rejections are driven by recruiter-configured knockout questions (work authorization, degree, location) and by applicant volume. Parsing failures are real but come from layout (multi-column, tables, text in headers or footers, images). A single-column, text-based PDF or DOCX with standard headings is the safe target.

### Cited Findings
- Recruiter interviews by Enhancv (reported July 2026) found knockout questions are used "universally" for hard requirements (work authorization, clearance, degree, certifications, location). Apart from those, nearly all decisions are made by humans. Only two interviewed recruiters had systems set to auto-reject on content or match score. The article gives no sample size. — [ClearanceJobs](https://news.clearancejobs.com/2026/07/29/recruiters-reveal-ats-doesnt-kill-your-resume-its-overwhelming-volume/)
- Same source: 68% of recruiters traced the 75% myth to viral social posts, and about a fifth blamed resume-writing services selling "ATS-optimized" templates. The real constraint is volume: several hundred applicants for entry-level roles, 1,000+ in a week for remote roles, 2,000+ for some technical roles. Applying within 2 to 3 days of posting "substantially" improves visibility. — [ClearanceJobs](https://news.clearancejobs.com/2026/07/29/recruiters-reveal-ats-doesnt-kill-your-resume-its-overwhelming-volume/). Caveat: this is a vendor (resume-builder) study with an undisclosed methodology. A similar "92% of recruiters say ATS does not auto-reject" press release exists: [WBOC press release](https://www.wboc.com/online_features/press_releases/the-75-ats-rejection-myth-shattered-92-of-recruiters-confirm-applicant-tracking-systems-do-not/article_f141f112-dc9e-5082-9be5-1ea7b6444456.html); also [BetaNews](https://betanews.com/2025/11/10/study-debunks-viral-claim-that-ai-filters-out-most-job-applicants/)
- Greenhouse (vendor docs) lists these causes of unsuccessful resume parses: files over 2.5 MB; resumes uploaded as images; graphics, photos or word art; tables, headers and footers; name or contact details in a header, footer or text box; multi-column layouts; unclear sections; abbreviated job titles ("Sr. Account Exec"); letter-spaced text. — [Greenhouse Support: Unsuccessful resume parse](https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse)
- Greenhouse accepts .doc, .docx, .pdf, .rtf and .txt uploads up to 100 MB. The 2.5 MB limit above applies to parsing, not upload. — [Greenhouse Support: Supported formats](https://support.greenhouse.io/hc/en-us/articles/360052218132)
- Workday parsing-error write-ups exist (multi-column PDFs, etc.), but the ones found are third-party resume-tool blogs, not Workday documentation. — e.g. [atsverification.com](https://atsverification.com/blog/workday-pdf-resume-parsing/), [Enhancv two-column test](https://enhancv.com/blog/two-column-resume-ats-test/)

### Inferences
- For the agent, "ATS optimization" should mean two things. First, a parse-safe template: single column, no tables or images, contact details in the body, standard headings (Experience, Education, Skills, Projects), full job titles. Second, honest coverage of JD keywords the candidate actually has. It should not mean keyword stuffing.
- Since volume and speed matter more than gaming the ATS, a daily search that surfaces new postings fast is a legitimate value driver.
- Knockout fields (location, degree, work authorization) should be extracted from each JD and used as hard filters before spending any LLM tokens on tailoring.

### Gaps
- Lever's help article on parsing could not be loaded (the page returned a CSS error). No primary Lever or Workday documentation on ranking or auto-reject behavior was obtained.
- No peer-reviewed study on ATS rejection rates was found. Evidence is vendor surveys.
- Pakistani employers' ATS usage (Rozee.pk employer tools, in-house HRMS) was not researched here.

## 2. Tailoring with LLMs, anti-fabrication guardrails, cover letters, Pakistan CV conventions

### Takeaway
Use this pipeline: parse the JD into structured requirements, retrieve matching facts from a verified master profile ("career vault"), rewrite only from those facts, check each claim against its source (LLM-as-judge plus a deterministic diff), then require human review. Empirical work from 2026 shows unguarded LLM tailoring fabricates in almost every output. Prompt rules and human checkpoints each help a lot, but neither is enough alone.

### Cited Findings
- Takano (Lemmanode LLC, July 2026) ran 180 runs on a multi-stage hiring pipeline. Baseline: 96.7% of outputs had at least one unsupported claim (6.80 per output). A strict factual-rules prompt cut finding density by 86% (0.92 per output), but 50% of outputs still had a fabrication. Human checkpoints cut density by 59%, item-level fabrication fell to 75%, and invented identities were eliminated. JD "trap" requirements absent from the resume were adopted 47% of the time at baseline, 5% with the guardrail and 2% after human review. A newer model still fabricated in 90% of baseline outputs. Reviewers most often missed subtle errors: dropped qualifiers (55% removed) and altered claims (64% removed). The authors recommend layered controls plus reviewer-support tools that align output text to source claims. The study is small (one model, one reviewer, synthetic resumes). — [arXiv 2608.26171](https://arxiv.org/pdf/2608.26171)
- Abhinav (2026) describes "Resume Tailor", a 12-node LangGraph pipeline. It uses a ChromaDB "career vault" of past resumes and structured records with section and source metadata. Retrieved snippets get a hybrid score (0.6 semantic cosine, 0.4 fuzzy lexical) with a 0.75 threshold. A three-tier fallback runs from vault snippets, to constrained LLM generation, to JD templates, and only vault content may appear under employer entries. No company-name fabrication occurred in 18 runs, but this was a qualitative observation, not validated. Fit scores rose 7.8 points on domain-aligned JDs and fell 8.0 on domain-distant JDs. — [arXiv 2605.05257](https://arxiv.org/pdf/2605.05257)
- Related prior work: ResumeFlow, an LLM pipeline for personalized resume generation and refinement. — [arXiv 2402.06221](https://arxiv.org/pdf/2402.06221). A layered "grounded optimization" framework for reducing hallucination in personal-document rewriting. — [arXiv 2607.01457](https://arxiv.org/pdf/2607.01457) (found in search, not read in full)
- HR concern: SHRM publishes guidance for recruiters on spotting AI-generated lies on resumes, so fabricated claims carry reputational risk for the candidate. — [SHRM](https://www.shrm.org/in/topics-tools/news/technology/how-to-spot-ai-generated-lies-on-a-resume)
- career-ops, a widely used open-source reference, generates tailored CVs and cover letters but "never submits an application -- you always have the final call". Email drafts are draft-only. — [santifer/career-ops](https://github.com/santifer/career-ops)
- Reactive Resume's AI assistant proposes edits that the user accepts or rejects one by one, a diff-style review UX. — [Reactive Resume docs](https://docs.rxresu.me/use-cases/ai-resume-builder)
- General CV advice from a Pakistani outlet: photo is usually unnecessary; write "references available upon request" rather than listing referees; entry-level CVs should not exceed two pages; include name, phone and email; consider omitting home address; exclude marital status and date of birth. It does not cover CNIC or father's name. — [ProPakistani](https://propakistani.pk/how-to/how-to-make-a-cv/)

### Inferences
- Recommended tailoring contract for the lab:
  1. `JobRequirements` Pydantic model from the JD: must-have and nice-to-have skills, years, degree, location, remote flag, knockout items.
  2. Retrieve matching `ProfileFact` items (each with an `id`) from the master profile.
  3. The LLM rewrites bullets, and each output bullet must cite `source_fact_ids`.
  4. Validator: reject bullets with no source ids, or with numbers or org names not present in the cited facts (cheap regex check). Then run an LLM-as-judge faithfulness check.
  5. Show a diff (original vs tailored) and missing-requirements list to the user.
  6. HITL approval before rendering or sending.
- "Missing skills" should be reported to the user as gaps, never written into the CV. That directly addresses the JD-trap failure mode in arXiv 2608.26171.
- Cover letters need the same source-id constraint, since they are free-form and higher risk.
- For Pakistan, make photo, CNIC, father's name, DOB and references optional profile fields that are off by default. Some local and government employers may still expect them; this is unverified, see Gaps.

### Gaps
- No authoritative source (HEC, a university career office, Rozee.pk/Mustakbil guidance) on Pakistani CV conventions for photo, CNIC, father's name or one vs two pages was obtained. Search results were mostly low-quality blogs. Government job applications (FPSC/PPSC) likely have their own forms; not verified.
- No study was found that measures LLM-as-judge accuracy specifically for resume claim verification, beyond the 90% judge-vs-human agreement on 20 items in arXiv 2608.26171.

## 3. CV file generation: JSON Resume, RenderCV/Typst, LaTeX, python-docx, HTML-to-PDF

### Takeaway
RenderCV (YAML to PDF, MIT, `pip install "rendercv[full]"`, Python 3.12+) is the simplest fit for a Python LangChain project. The LLM fills a Pydantic or YAML structure and RenderCV renders a consistent single-column PDF without the model touching layout. HTML-to-PDF via Playwright (career-ops' choice) is the flexible alternative. Offer DOCX (python-docx) as an optional second output.

### Cited Findings
- RenderCV: "Resume builder for academics and engineers". YAML input, `rendercv render` produces a PDF; themes, margins, colors and fonts are configurable; locale support; a JSON Schema provides editor autocompletion; MIT license; about 17.9k stars; install `pip install "rendercv[full]"`; Python 3.12+. The repository is tagged "typst" and "ats-friendly", but the README does not make an explicit ATS claim. — [GitHub rendercv/rendercv](https://github.com/rendercv/rendercv), [PyPI rendercv](https://pypi.org/project/rendercv)
- Older RenderCV versions (1.x) used LaTeX; the current package is described on PyPI as a "Typst-based CV/resume generator". — [PyPI rendercv 1.4](https://pypi.org/project/rendercv/1.4/), [PyPI rendercv](https://pypi.org/project/rendercv)
- A RenderCV Typst package also exists in Typst Universe. — [typst.app/universe/package/rendercv](https://typst.app/universe/package/rendercv)
- career-ops renders PDFs with Playwright from an HTML template. — [santifer/career-ops](https://github.com/santifer/career-ops)
- Greenhouse accepts both PDF and DOCX, and fails on image-based uploads. — [Greenhouse formats](https://support.greenhouse.io/hc/en-us/articles/360052218132), [Greenhouse parse](https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse)

### Inferences
- Store the master profile as a Pydantic model that maps one-to-one onto RenderCV's YAML `cv:` section. The tailoring step emits the same model, so `render_pdf` becomes a deterministic tool: dump YAML, run RenderCV, return the path. It has no LLM in the loop, which makes it easy to unit-test.
- Pick a single-column RenderCV theme and validate the output by re-parsing the PDF text (round-trip test) to confirm that headings and contact details extract cleanly.
- Choose RenderCV over JSON Resume for a Python-only stack. JSON Resume's renderer ecosystem is Node-based (not verified this session).

### Gaps
- JSON Resume schema and tooling details were not fetched this session.
- WeasyPrint vs Playwright trade-offs and python-docx ATS behavior were not researched with primary sources.
- RenderCV's exact current version and whether its default themes are strictly single-column were not confirmed.

## 4. Structured parsing of JDs and existing CVs

### Takeaway
LangChain v1 `create_agent` supports structured output directly through `response_format`, using `ProviderStrategy` (native) or `ToolStrategy` (tool calling, works with any tool-calling model such as Groq or Ollama models). Use Pydantic schemas for `JobPosting` and `CandidateProfile`.

### Cited Findings
- `create_agent(..., response_format=...)` accepts `ToolStrategy[T]` (structured output via tool calling) or `ProviderStrategy[T]` (provider-native). `ProviderStrategy` is chosen when the provider supports native structured output (OpenAI, Anthropic, xAI listed), otherwise `ToolStrategy`. — [LangChain docs: Structured output](https://docs.langchain.com/oss/python/langchain/structured-output)
- Reactive Resume uses an LLM to read PDFs "more faithfully" during import, which suggests that LLM-assisted CV parsing beats plain text extraction for layout-heavy CVs. — [Reactive Resume docs](https://docs.rxresu.me/use-cases/ai-resume-builder)

### Inferences
- Two-step CV ingestion: (a) extract raw text with a PDF library, (b) LLM structured output into `CandidateProfile`, then (c) the user confirms each fact once, so the master profile becomes "verified". That verification is what makes later anti-fabrication checks meaningful.
- Use a standalone model call (`model.with_structured_output(...)`) inside tools for JD parsing, rather than making the whole agent return structured output.

### Gaps
- pypdf vs pdfplumber comparisons were not researched with sources this session.

## 5. Matching and ranking jobs (embeddings, dedupe, filters)

### Takeaway
Hard-filter first (location, remote, experience, knockout items), then rank by embedding similarity between profile and JD, then use an LLM rubric score only on the top-N. Both reference systems do some version of this.

### Cited Findings
- Resume Tailor uses a hybrid of semantic (cosine) and fuzzy-lexical similarity, weighted 0.6 / 0.4, with a 0.75 threshold for evidence retrieval. — [arXiv 2605.05257](https://arxiv.org/pdf/2605.05257)
- career-ops gives each listing a holistic 1-5 score across five dimensions (not an arithmetic formula), advises against applying below 4.0, runs a separate posting-legitimacy check that does not affect the score, and optionally verifies postings are still live with Playwright. — [santifer/career-ops](https://github.com/santifer/career-ops)
- The same vault approach got worse fit scores on domain-distant JDs (-8.0), and arXiv 2608.26171 found more cross-specialty contamination as domains diverge. Ranking should therefore down-weight far-domain jobs, or route them to a stricter review. — [arXiv 2605.05257](https://arxiv.org/pdf/2605.05257), [arXiv 2608.26171](https://arxiv.org/pdf/2608.26171)

### Inferences
- Dedupe: normalize (company, title, city) and hash. Also catch near-duplicates across Rozee/LinkedIn/Indeed reposts with embedding cosine above about 0.95 (threshold to be tuned).
- Add a "scam/legitimacy" flag (career-ops block G idea). This matters in Pakistan, where fake job ads are common (not verified; see the market notes from other researchers).

### Gaps
- Specific local embedding model names and benchmark quality (e.g. via Ollama) were not verified this session. LangChain's Ollama embeddings integration path was not confirmed in the docs filesystem.

## 6. Architecture with LangChain v1 create_agent + middleware

### Takeaway
A single `create_agent` supervisor with deterministic tools is enough for the MVP. Gate `send_application` and `draft_email` (if it auto-sends) with `HumanInTheLoopMiddleware`, which needs a checkpointer. Add `SummarizationMiddleware`, `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware`, `PIIMiddleware` (with custom detectors, e.g. CNIC) and `ModelFallbackMiddleware`. Keep the user profile in the LangGraph store and the application tracker in SQLite. Move to subagents later.

### Cited Findings
- `HumanInTheLoopMiddleware(interrupt_on={"tool_name": {"allowed_decisions": ["approve","edit","reject"]}, "read_tool": False})` pauses before listed tools. It **requires a checkpointer**. It pauses once per model turn by default, and `interrupt_mode="per_call"` pauses per tool call. — [LangChain docs: Built-in middleware, Human-in-the-loop](https://docs.langchain.com/oss/python/langchain/middleware/built-in#human-in-the-loop), [Human-in-the-loop guide](https://docs.langchain.com/oss/python/langchain/human-in-the-loop)
- Per-call mode requires `langchain>=1.5.18`. Batched mode is the default. — [LangChain concepts: HITL (JS page states versions)](https://docs.langchain.com/oss/javascript/concepts/human-in-the-loop)
- Conditional interrupts: a `when` predicate on a tool's interrupt config can auto-approve some calls (e.g. pause only when sending to an external email). Requires `langchain>=1.4.6` (shown on the JS docs page). The predicate must be deterministic, because it is re-evaluated on resume. — [LangChain HITL conditional interrupts (JS)](https://docs.langchain.com/oss/javascript/langchain/human-in-the-loop#conditional-interrupts)
- HITL matches on the tool's `.name`, which for `@tool` functions is the function name. A `create_agent` graph can be embedded as a node in a larger `StateGraph`, and its middleware (HITL, summarization, PII) travels with it. — [LangChain middleware overview](https://docs.langchain.com/oss/python/langchain/middleware/overview#use-middleware-inside-a-langgraph-workflow)
- `SummarizationMiddleware(model=..., trigger=("tokens", 4000), keep=("messages", 20))`. Triggers can be tokens, messages, fractions (`("fraction", 0.8)`) or combinations. — [LangChain built-in middleware: Summarization](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- `ModelCallLimitMiddleware(thread_limit=10, run_limit=5, exit_behavior="end")`; `thread_limit` needs a checkpointer. — [Built-in: Model call limit](https://docs.langchain.com/oss/python/langchain/middleware/built-in#model-call-limit)
- `ToolCallLimitMiddleware(thread_limit=20, run_limit=10)` works globally or per tool (`tool_name="search", run_limit=3`), with `exit_behavior="error"` available. — [Built-in: Tool call limit](https://docs.langchain.com/oss/python/langchain/middleware/built-in); also [Deep Agents fault tolerance](https://docs.langchain.com/oss/python/deepagents/fault-tolerance#call-limits)
- `PIIMiddleware("email", strategy="redact", apply_to_input=True)`. Strategies include redact, mask, hash and block. Custom types use `detector=` (regex string, compiled regex or function returning `PIIMatch`). `apply_to_output=True` also redacts streamed output (`langchain>=1.3.2`). — [Built-in: PII detection](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- `ModelFallbackMiddleware` falls back to alternative models when the primary fails. — [Built-in: Model fallback](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- Other built-ins listed on the same page: Tool retry, Model retry, To-do list, LLM tool selector, Context editing, Subagent (from Deep Agents), Rubric grading (`RubricMiddleware`, `deepagents>=0.6.5`, self-evaluate against a rubric up to `max_iterations`). — [Built-in middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- Long-term memory: tools read and write a `BaseStore` via `runtime.store` (`ToolRuntime`) using namespace/key, e.g. `store.put(("users",), user_id, {...})`. The store is passed to `create_agent(store=...)`. `InMemoryStore` is for development; PostgresStore, MongoDBStore or RedisStore are for production. — [LangChain docs: Tools, Long-term memory](https://docs.langchain.com/oss/python/langchain/tools#long-term-memory-store), [LangGraph add memory](https://docs.langchain.com/oss/python/langgraph/add-memory#add-long-term-memory)
- `create_agent` model strings support providers including OpenRouter (`"openrouter:..."`) and Ollama (`"ollama:..."`). — [LangChain docs: Agents, Steering](https://docs.langchain.com/oss/python/langchain/agents#steering)
- Docs pages also exist for guardrails, long-term memory, short-term memory, observability, multi-agent, deploy and test (directory listing of `oss/python/langchain/`). — e.g. [Guardrails](https://docs.langchain.com/oss/python/langchain/guardrails), [Observability](https://docs.langchain.com/oss/python/langchain/observability), [Multi-agent](https://docs.langchain.com/oss/python/langchain/multi-agent)

### Inferences
- MVP sketch:
  - `agent = create_agent(model, tools=[search_jobs, fetch_job, score_job, tailor_resume, verify_claims, render_pdf, draft_email, send_application, log_application], middleware=[PIIMiddleware("cnic", detector=r"\d{5}-\d{7}-\d", strategy="mask"), SummarizationMiddleware(...), ModelCallLimitMiddleware(run_limit=25), ToolCallLimitMiddleware(tool_name="search_jobs", run_limit=5), ModelFallbackMiddleware(...), HumanInTheLoopMiddleware(interrupt_on={"send_application": {"allowed_decisions": ["approve","edit","reject"]}, "draft_email": False})], checkpointer=SqliteSaver/InMemorySaver, store=store)`
  - The CNIC regex is an illustrative assumption of the 13-digit dashed format.
- Make `tailor_resume` itself a deterministic sub-pipeline inside a tool (parse JD, retrieve facts, rewrite with source ids, verify). Do not leave this sequencing to the agent loop. That keeps it testable for SDD specs.
- Keep `PIIMiddleware` scoped so it does not redact the candidate's own email or phone from the CV being rendered. Apply it to logs and traces, or to third-party text, rather than to the render path.
- A scheduled daily search can be a plain cron or APScheduler job that invokes the agent with a fixed thread id. Unattended runs can never send, because send is HITL-gated.
- Application tracker: SQLite table (job_id, source, url, score, status, cv_path, sent_at), written by `log_application`. The profile lives in the store namespace `("profile", user_id)`.

### Gaps
- LangSmith tracing and evaluation pages were not read in detail (only their existence was confirmed). Free-tier LangSmith limits were not verified.
- Whether a `SqliteStore` exists for the long-term store (vs SqliteSaver for checkpoints) was not confirmed in docs this session.

## 7. Free resources and cost per tailored application

### Takeaway
A free stack is feasible: Groq's free plan (or an OpenAI-compatible router such as OpenRouter's free models) for the LLM, and Ollama locally for embeddings and fallback. Daily token caps (about 200K tokens/day per model on Groq's published table) are the binding constraint, not money.

### Cited Findings
- Groq's rate-limit page lists openai/gpt-oss-120b, openai/gpt-oss-20b and qwen/qwen3.8-27b at 30 RPM, 1K RPD, 8K TPM and 200K TPD. The page labels these base limits and ambiguously calls them Developer-plan values, so free-tier figures should be checked in the account console. — [Groq docs: Rate limits](https://console.groq.com/docs/rate-limits)
- OpenRouter publishes a 2026 comparison of free LLM APIs and their rate limits (not read in full). — [OpenRouter blog](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/)
- LangChain `create_agent` accepts `"openrouter:..."` and `"ollama:..."` model strings directly. — [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents#steering)
- Reactive Resume supports 16 providers, including Groq, OpenRouter, Ollama and any OpenAI-compatible endpoint, with bring-your-own-key. — [Reactive Resume docs](https://docs.rxresu.me/use-cases/ai-resume-builder)

### Inferences
- Rough token budget per tailored application (estimate, not measured): JD parse about 3K, retrieval context plus rewrite about 6K, verification judge about 4K, cover letter about 3K, so roughly 15-20K tokens. On a 200K TPD cap that is about 10 tailored applications per day per model. That is plenty for a student, but a class of 40 sharing one key would hit the cap. Each student should use their own key, or set `ModelFallbackMiddleware` to a local Ollama model.
- The 8K TPM limit means one long tailoring call could hit the per-minute cap. Keep prompts lean (send only retrieved facts, not the whole profile) and add model-retry middleware.

### Gaps
- Groq's free tier for llama-family models was not listed on the page fetched.
- OmniRoute (the instructor's router) was not researched here.
- No measured token counts for an actual tailoring run were available.

## 8. Reference implementations to learn from

### Takeaway
career-ops (MIT, about 69k stars) is the closest blueprint: evaluation rubric, portal scanning, tailored PDF, tracker, and a strict no-auto-submit rule. Reactive Resume shows the accept/reject diff UX and multi-provider BYOK. RenderCV handles rendering. The arXiv Resume Tailor paper is a LangGraph reference for provenance tracking.

### Cited Findings
- career-ops: paste a job URL to get an A-H evaluation (CV match, level, compensation, personalization, interview prep, legitimacy), a tailored ATS-oriented PDF and a tracker entry. It also has cover letters, email drafts (never sent), batch mode, a Go TUI dashboard and follow-up reminders. Portal scanning covers Ashby, Greenhouse, Lever and Wellfound plus 100+ preconfigured companies. Instructions live in `AGENTS.md` and `modes/*.md`. Data is stored as markdown, YAML and TSV. MIT license (the name is trademarked separately). About 69.1k stars. — [santifer/career-ops](https://github.com/santifer/career-ops)
- Reactive Resume: AI assistant with per-edit accept/reject, weak-bullet rewrites, job tailoring (resume copy linked to a saved application), cover-letter drafts and LLM-assisted PDF/DOCX import. ATS checker and job-match checks work without AI. Self-hostable (needs an encryption secret and Redis for AI). — [Reactive Resume docs](https://docs.rxresu.me/use-cases/ai-resume-builder), [GitHub](https://github.com/AmruthPillai/Reactive-Resume)
- ResumeLM (olyaiy/resume-lm), an open-source AI resume builder, was found but not inspected. — [GitHub wiki](https://github.com/olyaiy/resume-lm/wiki)
- Resume Tailor (LangGraph, ChromaDB vault, provenance-aware fallbacks). — [arXiv 2605.05257](https://arxiv.org/pdf/2605.05257)

### Inferences
- Lessons to copy: (1) never auto-submit, (2) score before tailoring and skip low scores, (3) a legitimacy check separate from fit, (4) a file-based or SQLite tracker, (5) per-edit accept/reject review, (6) only verified vault facts go under employer entries.
- Pakistan gap: none of these scan Rozee.pk, Mustakbil, Indeed PK or LinkedIn PK. Local source adapters are the project's differentiator (covered by other researchers).

### Gaps
- No ResumeLM architecture details. No Pakistan-specific open-source job agents were found in this sub-search.

## 9. Phased MVP mapped to an agentic-AI lab sequence

### Takeaway
Build incrementally. Each lab adds one LangChain v1 capability to the same project, and each phase is a self-contained SDD feature (spec, plan, implement, test, commit).

### Cited Findings
- Each capability below is a documented LangChain v1 feature: tools and `runtime.store` ([Tools](https://docs.langchain.com/oss/python/langchain/tools#long-term-memory-store)), structured output ([Structured output](https://docs.langchain.com/oss/python/langchain/structured-output)), middleware and HITL ([Built-in middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in)), subagents and multi-agent ([Multi-agent](https://docs.langchain.com/oss/python/langchain/multi-agent)), deploy ([Deploy](https://docs.langchain.com/oss/python/langchain/deploy)), observability ([Observability](https://docs.langchain.com/oss/python/langchain/observability)).
- Layered guardrails plus human checkpoints are the evidence-backed design for fabrication control. — [arXiv 2608.26171](https://arxiv.org/pdf/2608.26171)

### Inferences
Suggested phases (inference, not sourced):
1. **Tools + structured output:** `parse_cv` (PDF to `CandidateProfile`, user verifies), `parse_jd` (to `JobPosting`), one job source (an RSS or API source, or pasted URL), `create_agent` with 3 tools. Test: Pydantic validation on 5 sample JDs.
2. **Memory:** master profile in the store, checkpointer for threads, SQLite tracker. Test: profile persists across threads.
3. **Tailoring + rendering:** `tailor_resume` with source-id bullets, `verify_claims` (regex plus LLM judge), `render_pdf` via RenderCV, round-trip parse test. Test: zero bullets without source ids; PDF text re-extracts headings.
4. **Middleware/HITL:** `HumanInTheLoopMiddleware` on `send_application`, summarization, call limits, PII (CNIC), model fallback to Ollama. Test: send is impossible without approval; limits stop runaway loops.
5. **RAG/matching:** local embeddings over profile and job corpus, hybrid ranking, dedupe, top-N rubric scoring. Test: ranking eval on a hand-labelled set.
6. **Multi-agent:** supervisor plus subagents (scout, tailor, reviewer), daily scheduled search.
7. **Deployment and evaluation:** LangSmith traces, faithfulness eval dataset, simple UI (Streamlit or Gradio), deploy.

"Apply on our behalf" in the MVP should mean preparing the PDF, cover letter and email draft and logging them, then sending email only after approval. Form-filling on LinkedIn or portals is out of scope: there is ToS risk, and career-ops deliberately avoids it.

### Gaps
- The exact lab numbering and topics of the instructor's course were not available to this researcher. The mapping above is generic.
