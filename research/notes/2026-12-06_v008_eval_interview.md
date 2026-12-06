# V-008 interview: the vault eval (6 Dec 2026)

Findings and measurements behind D52 and `specs/vault/V-008-eval/spec.md`.

## The second sample CV

- `fixtures/master/Abdullah-Zulfiqar-resume.pdf`, a classmate's real CV, given by bitbyte with
  his consent to commit it (contact details included) and use it in evals in this repo (D52).
- One page, 115,669 bytes, sha256 `7d3e4bf102b9344b95a8e0e2759d41d8f485f4a01085cd7346e8b1b0795b9df7`.
- Not Jake's template: a Word-style layout with bullet glyphs, a role with two sub-headings
  (Android Reverse Engineering; ERPNext & FBR Integration), an "Activities and certifications"
  section, and link labels ("LinkedIn: AbdullahZulfiqar", "Github: Bus-tracking-system",
  "Research Paper") whose URLs live only in PDF link annotations.
- Verified with `FilesConnector().fetch(...)` (pypdf): the text has the labels but no URLs.
  `propose_contact` drops a link whose bare URL is not in the text (`tools.py` line 567), so
  the expected contact is name, email and phone with no links.
- Gold list: `src/hirelight/components/vault/evals/abdullah_gold.json`, 48 facts drafted by
  Claude from the extracted text by hand (no model) for bitbyte to check line by line:
  1 education entry + 1 coursework bullet; 1 experience entry + 5 bullets (sub-headings folded
  away: `token_set_ratio` gives 100 when one token set contains the other, so a bullet with or
  without "Android Reverse Engineering:" matches); 5 project entries (OWASP ZAP & Haiku OS with
  2 bullets, Fair Market Value Predictor 1, Bus Tracking System 2, HomeServe 1, Arch Linux
  Dotfiles none); 1 achievement (LeetCode); 3 certificates (Kaggle); 25 skills. `proven_by`
  links follow bitbyte's list: a skill links to the entry whose text or bullets name it.
- Link-label lines are not facts (bitbyte), as on bitbyte's CV, where project links went into
  `details.link` and the gold list has no link facts.

## nomic cosine: where an embedding match is safe

Script: session scratchpad `cosine.py` (not kept). Ollama `nomic-embed-text` through
`llm.get_embeddings()` (`search_document:` prefix on both sides), both gold lists.

Distinct facts that must not match (highest pairs of the same kind; bullets under one parent):

| group | highest distinct pair | cosine |
|---|---|---|
| entries (bitbyte) | TA Data Structures vs TA Discrete Structures | 0.958 |
| entries (Abdullah) | Bus Tracking System vs HomeServe Mobile App | 0.703 |
| bullets (bitbyte) | two Dots and Boxes bullets | 0.773 |
| bullets (Abdullah) | two Android reverse-engineering bullets | 0.749 |
| skills (bitbyte) | SQL vs PL/SQL; Java vs JavaScript | 0.858; 0.850 |
| skills (Abdullah) | Java vs Javascript; MySQL vs PostgreSQL | 0.850; 0.832 |
| certificates | Kaggle Intro to ML vs Kaggle Intermediate ML | 0.881 |

Paraphrases that should match:

| pair | cosine |
|---|---|
| Al-Hadi bullet vs the V-003 note's restatement | 0.845 |
| Inventory schema bullet vs the V-003 note's restatement | 0.898 |
| TA header vs "Teaching Assistant (Data Structures), PUCIT, ..." (hand-written) | 0.970 |
| degree header vs "BS Computer Science, PUCIT, ..." (hand-written) | 0.973 |
| Text to Scene header vs a parenthesised tech list (hand-written) | 0.970 |
| Freelance header vs header with both sub-headings (hand-written) | 0.764 |
| OWASP header vs "Open source contributions to ..." (hand-written) | 0.888 |
| "Kaggle Intro to ML" vs "Intro to Machine Learning - Kaggle" (hand-written) | 0.932 |

Conclusion: only bullets (compared under their matched parent) have a gap: distinct at most
0.773, paraphrases from 0.845. Entries, skills and certificates have near-twins above real
paraphrases, so cosine would pair wrong facts. bitbyte chose: second pass on bullets only,
cosine >= 0.82, mutual best pair. Only two real paraphrase pairs exist; the hand-written ones
are weaker evidence.

## Eval harness facts checked

- `src/hirelight/evals/harness.py` runs `langsmith.evaluate(..., max_concurrency=1)` once per
  example and saves only the summary report (`data/evals/<component>/<ts>.json`); per-case
  outputs are lost (V-004 note: the extra turns "could not be inspected").
- The vault CV eval has per-document token budgets (`tokens_ok`) but no total gate; the
  latest full run (4 cases) cost 281,680 tokens on `cx/gpt-5.6-luna`.
- Whether the installed `langsmith` `evaluate()` has `num_repetitions` is a plan-step check.
