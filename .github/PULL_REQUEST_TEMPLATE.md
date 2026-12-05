## Summary

<!-- Describe what this pull request changes and why. -->

## Changes Made

- [ ] Backend (`backend/` or `core/`)
- [ ] Frontend (`frontend/`)
- [ ] Prompts (`prompts/`)
- [ ] Documentation (`docs/` or `README.md`)

## Testing & Verification

- [ ] Backend unit/integration suite passes (`.\.venv\Scripts\python.exe -m pytest`)
- [ ] Ruff formatting/linting passes (`.\.venv\Scripts\python.exe -m ruff check .`)
- [ ] Frontend tests pass (`cd frontend && npm test`)
- [ ] Frontend production build passes (`cd frontend && npm run build`)

## Security & Data Governance

- [ ] No `.env`, API keys, passwords, or personal data included
- [ ] No confidential contractor documents or restricted government files added
- [ ] Protected evaluation datasets (`data/gold/`, `data/splits.json`) were NOT modified or used for tuning
- [ ] Package boundary preserved (`core/` does not import from `backend/`)
