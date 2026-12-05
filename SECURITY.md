# Security Policy

## 1. Deployment Scope & Current Limitations

IntelliBid is an **academic capstone decision-support prototype** designed for **local single-user execution** (`React + FastAPI + PostgreSQL + local Ollama`).

- **No Built-in Authentication / RBAC:** The current version does not implement user login, JWT/OAuth2, or multi-tenant Role-Based Access Control.
- **Do Not Expose Publicly Without Hardening:** Do not deploy IntelliBid directly to the public internet without adding TLS termination, authentication, authorization, rate limiting, and isolated object storage.

## 2. Implemented Safeguards

- **Local AI Execution:** Inference runs locally via Ollama (`127.0.0.1:11434`); tender documents are not transmitted to external cloud LLM APIs.
- **Magic-Byte & Extension Validation:** Uploaded files are checked against allowed extensions (`.pdf`, `.xlsx`, `.xls`, `.csv`), signature checks, and configurable size limits.
- **Macro-Free Spreadsheet Parsing:** `openpyxl` and `xlrd` read workbook values only and never execute Excel VBA macros.
- **Safe Formula Evaluation:** Bid Capacity expressions (`A * N * 2 - B`) are evaluated using a restricted Python `ast.parse` whitelist rather than `eval()`.
- **Secrets Hygiene:** Environment variables are loaded via `.env` (gitignored) with placeholder values in `.env.example`.

## 3. Handling Sensitive Procurement Documents

- Never commit real confidential contractor submissions, financial certificates, or restricted government tender packages to this repository.
- Use synthetic fixtures (`data/demo/`) for public testing and demonstrations.

## 4. Reporting a Vulnerability

If you discover a security issue in IntelliBid, please open a private security advisory on GitHub (if enabled on the repository) or contact the maintainers through GitHub without posting exploit details or sensitive files in public issues.
