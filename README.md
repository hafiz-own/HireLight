# HireLight

HireLight is a personal AI job-hunting copilot. It knows the user's verified profile, finds and triages jobs, writes honest tailored resumes and applications, and sends nothing without approval. It is built as independent components on a shared foundation and combined by an orchestrator with a web UI.

- Product: [`PRD.md`](PRD.md) and the component PRDs in [`prd/`](prd/)
- How we build: [`CLAUDE.md`](CLAUDE.md)
- Decisions: [`research/DECISIONS.md`](research/DECISIONS.md)

## Setup

Requires [uv](https://docs.astral.sh/uv/). Python 3.14 is installed by uv.

```bash
uv sync                        # create .venv and install dependencies
uv run pre-commit install      # lint, format and private-file checks on every commit
cp .env.example .env           # then fill in real values
```

## Commands

```bash
uv run hirelight --help          # CLI
uv run pytest                  # offline tests
uv run pytest -m live          # tests that call real services
uv run ruff check . && uv run ruff format .
uv run pre-commit run --all-files
```
