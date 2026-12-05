# Contributing to IntelliBid

Thank you for your interest in contributing to **IntelliBid**. Please review the rules below to keep the codebase clean, testable, and compliant with procurement data governance.

## 1. Local Setup

1. Clone the repository and create a feature branch:
   ```bash
   git checkout -b feat/your-feature-name
   ```
2. Follow the setup steps in [README.md](README.md#getting-started) or [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) to set up `.venv`, PostgreSQL (`docker compose up -d`), Ollama (`qwen3:4b`), and `frontend/` (`npm ci`).

## 2. Engineering Conventions

- **Package Boundary:** `core/` must **never** import from `backend/`. Keep domain, parsing, retrieval, and evaluation logic framework-agnostic.
- **Configuration:** All environment settings belong in `config.py` / `.env` (never scattered across modules).
- **Versioned Prompts:** Store LLM prompts as versioned files under `prompts/` rather than hardcoding them inline.
- **Tests First (TDD):** Add or update `pytest` / `Vitest` coverage for every new function or fix.
- **Conventional Commits:** Use clear prefixes (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).

## 3. Verification Before Opening a Pull Request

Run all checks locally:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
cd frontend ; npm test ; npm run build
```

## 4. Protected Datasets & Sensitive Files

- **Never** modify, regenerate, or tune thresholds/prompts against `data/gold/` or `data/splits.json`.
- **Never** commit `.env`, API keys, database credentials, or confidential contractor/government bid documents.
- Use synthetic or properly sanitized fixtures for tests and demonstrations.

## 5. Reporting Issues & Proposing Features

- Use the GitHub **Bug Report** or **Feature Request** issue templates under `.github/ISSUE_TEMPLATE/`.
- Never attach sensitive tender PDFs or proprietary contractor quotes to public issues.
