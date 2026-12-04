# Tasks V-001b: Vault cost

- [x] 0. Plan copied, spec Approved (D45 addendum folded in), this file.
- [x] 1. `uv add --dev tiktoken`; `IngestReport` v2 (base, vault, schema export, fixture); contract tests.
- [x] 2. `tools.py`: `_same_fact`, `_record`, `propose_fact` adds evidence; duplicate tests changed.
- [x] 3. `tools.py`: `Bullet`, `SkillItem`, `propose_entry`, `propose_skills` and their tools; new tool tests.
- [x] 4. `agent.py` (profile with `excluded_tools`, prompt, `task_message`), `read-cv` SKILL.md; `recording_model` fixture; agent tests incl. the ceiling.
- [x] 5. `api.py` `RunCounter` and counts; API tests. `cli.py` columns; CLI test.
- [x] 6. `evals/spec.py` `tokens_ok`; matcher test.
- [x] 7. Full verification (pytest, ruff, format, pre-commit).
- [x] 8. Manual ingest and show (scratch data folder): PDF 35.8K, `.tex` 46.5K tokens, 6 model calls each.
- [x] 9. Live eval, once: all thresholds and gates pass, 179,774 tokens; notes; D45 outcome.
- [ ] 10. Commits, fast-forward `main`, handoff.
