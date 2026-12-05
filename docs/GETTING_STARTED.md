# Getting Started (Local Development Setup)

IntelliBid currently runs locally on a developer workstation using Python, Node.js, PostgreSQL (Docker Compose), and Ollama.

## 1. Prerequisites

- **Python:** `3.11+` (tested on Python `3.13`)
- **Node.js:** `18+` / `20+` with `npm`
- **Docker & Docker Compose:** For local PostgreSQL 16
- **Ollama:** Local LLM runtime ([ollama.com](https://ollama.com))
- **Tesseract OCR (optional, recommended):** Required only for scanned PDF pages (`TESSERACT_CMD` in `.env` if not on `PATH`)
- **Hardware Note:** Local `qwen3:4b` inference was benchmarked on a laptop with ~16 GB RAM and an NVIDIA RTX 3050 (6 GB VRAM). CPU-only execution is slower.

## 2. Windows PowerShell Setup (Verified)

```powershell
# 1. Clone repository
git clone https://github.com/satvik151/Intellibid.git
cd Intellibid

# 2. Python virtual environment & dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Environment configuration
Copy-Item .env.example .env

# 4. Start PostgreSQL 16
docker compose up -d
docker compose exec -T postgres pg_isready -U intellibid -d intellibid

# 5. Pull local LLM model (first run downloads weights)
ollama pull qwen3:4b

# 6. Start FastAPI backend (Terminal 1)
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 7. Install & start React frontend (Terminal 2)
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173** in your browser. Interactive FastAPI OpenAPI docs are available at **http://127.0.0.1:8000/docs**.

## 3. Linux / macOS Equivalent Commands *(Unverified on non-Windows hosts)*

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt
cp .env.example .env
docker compose up -d
ollama pull qwen3:4b
uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
cd frontend && npm ci && npm run dev
```

## 4. Troubleshooting

- **`pg_isready` fails:** Ensure Docker Desktop is running and port `5432` is free.
- **Ollama connection error:** Verify Ollama is running (`Invoke-RestMethod http://127.0.0.1:11434/api/tags`) and `qwen3:4b` is pulled.
- **Tesseract not found:** Install Tesseract OCR and set `TESSERACT_CMD` in `.env`.
