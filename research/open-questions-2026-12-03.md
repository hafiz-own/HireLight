# HireLight: open questions before finalizing the PRD and CLAUDE.md

Asked 3 Dec 2026. Each question has my **default** in brackets. Reply "defaults OK except 4, 12, 25" or answer by number. Nothing in the PRD or CLAUDE.md changes until you answer.

## A. Flags first (rules that clash with the new plan)

1. **GitHub read-only** uses your personal account, against the "never use personal accounts" rule. Allow it as an exception? [Yes: fine-grained token, read-only, your chosen repos only, never writes]
2. **Sending email from your Gmail** (Apply component) also uses a personal account. Keep it as a second exception, or only create Gmail drafts / a ready pack you send yourself? [Keep sending, only after you approve each one, with a daily cap]

## B. Product and scope

3. Who is the final product for: only you (single user, no login), or any student (accounts, login)? [Single user for v1, built so multi-user can come later]
4. Where does it run: your laptop only, or deployed online? Scraping works best from a home connection. [Laptop first; deployment in Lab 11 is optional]
5. What should the Lab 10 demo on Monday 7 Dec show, given we now build step by step? [Profile vault + Resume tailor, plus the component map and the orchestrator plan]
6. Own git repo? Private or public? [Own private repo, `hirelight`]
7. Will students get this repo or build parts of it? This decides how simple the code must stay. [Yes, shown in class; code readable by a third-year student]
8. Keep the name HireLight? [Yes]

## C. Components and building order

9. Component list: Profile vault, Resume tailor, Job scout, Application writer (cover letter, email, screening answers), Apply and track, Interview prep, Orchestrator. Add, drop or merge anything? [Keep all; Interview prep last and optional]
10. Telegram bot: still wanted as a second channel next to the web UI, or dropped? [Keep as an optional orchestrator channel after the web UI]
11. How is each component run and tested on its own, with no UI? [A CLI command and a Python function each, offline tests with saved fixtures and fake models, plus its own small LangSmith eval]
12. Is every component a deep agent, or only where the LLM must plan or decide? [Deep agent for Resume tailor, Job scout and the Orchestrator; plain pipelines with LLM calls where steps are fixed, e.g. Profile ingest]
13. When a component needs another one that is not built yet (Tailor needs the Profile), is it OK to read a hand-written JSON/YAML file in the shared format instead? [Yes, this is how we avoid strict backward dependence]

## D. Profile vault (shared memory)

14. Sources besides your CV PDF and GitHub: LinkedIn data export file, portfolio site, certificates, transcript, Google Drive docs, anything else? [CV + GitHub in v1, LinkedIn export file and certificates next]
15. "Updates regularly": on a schedule or when you ask? [On demand plus a daily GitHub check]
16. Do new facts go straight into memory, or wait for your confirmation? [Proposed first, you confirm; only confirmed facts can be used in a CV]
17. Private GitHub repos included? [Only repos you allowlist]

## E. Resume tailor

18. Do you have a LaTeX template you want (e.g. your current Overleaf CV, Jake's Resume), or should I pick one? [Your template if you have one, otherwise Jake's Resume]
19. LaTeX approach: the LLM fills a fixed template from structured data (safer, always compiles) or writes LaTeX directly? [Fill a fixed template]
20. Compiling LaTeX locally: OK to depend on Tectonic or a TeX Live install? [Tectonic, single binary]
21. Inputs: job description as pasted text, URL, or a job from the scout? [All three; text first]
22. Outputs: PDF only, or also .tex and a change list? One page strict? [PDF + .tex + a "what changed and why" list + gaps list; one page for fresh grads]
23. Judgment criteria: zero invented claims (tested with planted trap skills), keyword coverage vs the JD, compiles, page limit, an LLM recruiter judge score. Any threshold you want? [Zero fabrication is a hard fail; coverage reported, not a hard gate]

## F. Job scout

24. Is triage tuned for you (your roles, cities, level) or for students in general? [Driven by the profile and preferences, so it works for anyone]
25. Your preferences for triage: roles, cities, remote, experience level, salary floor? [I need these from you]
26. Sources in its first version? [Pasted jobs, JobSpy, Mustakbil RSS, Himalayas/Remotive; Rozee via Playwright and WhatsApp export later]

## G. Orchestrator and web UI

27. Web stack for a "proper product": (a) Next.js frontend + FastAPI backend, (b) Streamlit, (c) LangGraph server + LangChain's agent chat UI. [(a): looks and feels like a real product; Claude Code builds it well; (b) is faster but looks like a demo]
28. Main interaction: chat with the orchestrator, or pages with buttons and forms? [Both: pages for jobs, profile, approvals, settings; a chat panel for anything else]
29. Pages you expect? [Dashboard, Jobs (triaged list), Tailor (JD in, CV out, diff), Profile/memory editor, Approvals queue, Tracker, Settings with component on/off toggles]
30. When a component is switched off, should the orchestrator hide it, or let you do that step by hand (e.g. paste your own CV)? [Hide it and offer the manual path]

## H. Models, data, process

31. Models: everything through OmniRoute, free tiers only, local Ollama embeddings? [Yes]
32. Storage: SQLite + LangGraph store locally, Postgres only if deployed? [Yes]
33. Who builds: you with Claude Code, one spec per component step (interview, spec, plan, implement, test, commit), with my PRD and CLAUDE.md as the base? [Yes]
34. PRD shape: one main PRD plus one short file per component (`components/<name>.md`), or a single big PRD? [Main PRD + one file per component]
