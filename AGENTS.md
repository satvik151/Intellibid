# AGENTS.md — IntelliBid Binding Development Rules

This file defines the mandatory engineering, architecture, data-governance, and domain rules for all work in the IntelliBid repository.

## 1. Binding Development Rules

1. **Source of truth:** The *IntelliBid Master Build Context Document v1.0* is the authoritative source of truth for requirements, contracts, and milestones.
2. **Bounded sessions:** Complete one bounded task/milestone per session. Do not implement future milestones ahead of scope.
3. **Plan before editing:** Inspect the workspace and present a clear implementation plan before making code or configuration edits.
4. **Tests first:** Write tests before writing implementation code, observe initial expected failures, and verify passing tests after implementation.
5. **Docstrings and coverage:** Every implemented function must have a clear docstring and corresponding `pytest` coverage.
6. **Package boundary:** `core/` must never import from `backend/`.
7. **Centralized configuration:** Configuration belongs in one `config.py` or `.env` (never scattered across modules).
8. **Versioned prompts:** LLM prompts must be stored in versioned files under `prompts/` rather than hardcoded inline in application code.
9. **Protected dataset assets:** Never edit, create, or regenerate `data/gold/`, `data/splits.json`, or the frozen test split.
10. **Frozen data contracts:** Never change the frozen data contracts in Sections 6 and 7 of the Master Build Context Document without an approved document update.
11. **Evaluation hygiene:** Never tune prompts, thresholds, or confidence weights using the test set.
12. **Approved stack only:** Do not introduce additional libraries or architectural components (such as Alembic, Celery, Redis, ChromaDB, TanStack Query, Playwright, mypy, or CI pipelines) without explicit approval.
13. **Commit discipline:** Commit after each verified green step using conventional commit messages (e.g., `chore: ...`, `feat: ...`, `fix: ...`, `test: ...`).
14. **Secrets hygiene:** Never commit API keys, database passwords, `.env`, or other credentials.

## 2. Binding Scope Coverage Status Definitions

Every scope-item evaluation must use these exact status definitions:

- **Included**: clearly covered, with no limiting qualification.
- **Partial**: reduced quantity or area, a subset of sub-items, an allowance instead of a firm price, or conditional coverage.
- **Excluded**: explicitly excluded or assigned to others.
- **Not Found**: no relevant statement exists in the bid.
- **Unclear**: relevant text exists but is ambiguous or contradictory.

## 3. Status Precedence

When multiple signals or statements apply to a scope item, resolve the status using the strict precedence order:

```text
Excluded > Partial > Unclear > Included
```

Never assign **Not Found** when relevant text exists in the bid.
