# Demonstration Guide

IntelliBid includes two reproducible **synthetic** demonstration datasets under `data/demo/`:

1. **`data/demo/live_mini/`** — Compact quick-upload demo (`6`-page tender PDF, `12`-item BOQ, `2` contractors: `M1_primebuild` & `M2_valuecraft`) ideal for fast live walkthroughs.
2. **`data/demo/hospital_flagship/`** — Full-scale synthetic scenario (`Integrated Multispeciality Hospital & Research Centre, Pune`, `INR 120 Cr`, `24 months`, `150` BOQ items across `10` disciplines, `5` contractors: Vertex, ApexBuild, Meridian, TerraSpan, Crestline).

> **Note:** All datasets in `data/demo/` are **synthetic academic demonstration fixtures** and keep expected ground-truth files (`expected/`) strictly separate from application inputs. Never upload `expected/` files as tender or contractor bids.

## Step-by-Step Live Evaluation Walkthrough

1. Start PostgreSQL, Ollama (`qwen3:4b`), FastAPI (`:8000`), and Vite (`:5173`).
2. Open **http://127.0.0.1:5173** and create a new tender project.
3. Upload the tender PDF and employer BOQ `.xlsx` from `data/demo/live_mini/tender/` (or `hospital_flagship/tender/`).
4. Run **Tender Extraction** and review/approve extracted criteria in **Criteria Review**.
5. Register each contractor and upload their priced BOQ `.xlsx` and proposal PDFs.
6. Open **Evaluation Hub** and click **Start Contractor Evaluation**.
7. Inspect **Financial Analysis**, **BOQ Comparison Matrix**, **Technical Compliance**, **Eligibility & Bid Capacity**, **Risk Register**, and click **Evidence & Review** on any finding to trace exact source quotes and page numbers.
