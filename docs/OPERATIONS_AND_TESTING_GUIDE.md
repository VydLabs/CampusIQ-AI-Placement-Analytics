# CampusIQ — Installation, Configuration, Operations & Testing Guide

## 1. Prerequisites

- Python 3.11+ (`campusiq\.venv` is already provisioned)
- MySQL 8.x server with database `campusiq_db`
- Hugging Face token (`HF_TOKEN`) for hosted `Qwen/Qwen3-4B-Instruct-2507` inference (or configure `HF_LOCAL_FALLBACK_MODEL=HuggingFaceTB/SmolLM2-1.7B-Instruct`)

---

## 2. Installation & Environment Configuration (`.env`)

Inside `C:\Users\NTC\Documents\antigravity\resilient-davinci\campusiq`:

```powershell
.\.venv\Scripts\Activate.ps1
# If creating a fresh venv:
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1
# pip install -r requirements.txt

Copy-Item .env.example .env   # if .env does not already exist
```

Configure the following keys in `campusiq\.env` (never commit `.env`):

| Variable | Purpose |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME=campusiq_db` | MySQL connection settings (or set `DATABASE_URL`) |
| `JWT_SECRET_KEY` | Signing key (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` | Initial Administrator credentials (or enter interactively via CLI) |
| `HF_TOKEN` | Hugging Face token for `Qwen/Qwen3-4B-Instruct-2507` |
| `HF_PROVIDER` | `auto` (default) or explicit Inference Provider |
| `HF_BASE_URL` | Optional dedicated Inference Endpoint URL |
| `HF_LOCAL_FALLBACK_MODEL` | Optional local Transformers fallback (e.g. `HuggingFaceTB/SmolLM2-1.7B-Instruct`) |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` (local only; never sends student PII externally) |

---

## 3. Database Inspection, Safe Migrations & Admin Bootstrap

```powershell
cd C:\Users\NTC\Documents\antigravity\resilient-davinci\campusiq
.\.venv\Scripts\Activate.ps1

# 1. Read-only MySQL inspection (never alters or drops existing tables)
python scripts/check_db_connection.py

# 2. Non-destructive incremental Alembic migrations
alembic upgrade head

# 3. Initialize 4 RBAC roles + Administrator account safely
python backend/auth/bootstrap.py

# 4. (Optional) Seed clearly labeled [DEMO] synthetic records
python database/seed_demo.py
```

---

## 4. Machine Learning Pipeline (`ml/`)

1. `python ml/ingest.py` — Downloads `surya5678/Campus_Recruitment_CSV` (`7,225 / 1,275 / 1,500` preserved splits).
2. `python ml/quality_check.py` — Generates `data/processed/data_quality_report.json` and `.md`.
3. `python ml/eda.py` — Generates 9 training-split EDA plots in `models/eda/`.
4. `python ml/train.py` — Compares Logistic Regression, Random Forest, and XGBoost; saves `models/placement_model.joblib`, `models/metrics.json`, `models/feature_schema.json`, `models/training_metadata.json`, `roc_curve.png`, `pr_curve.png`, and `shap_summary.png`.

---

## 5. Starting CampusIQ (Local & Network)

### Standard Two-Terminal Startup (against MySQL `campusiq_db`)

**Terminal 1 — FastAPI Backend:**
```powershell
cd C:\Users\NTC\Documents\antigravity\resilient-davinci\campusiq
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload
```

**Terminal 2 — Streamlit Frontend (local + LAN network):**
```powershell
cd C:\Users\NTC\Documents\antigravity\resilient-davinci\campusiq
.\.venv\Scripts\Activate.ps1
streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```

### Single-Command Windows Launcher Script

```powershell
# Standard MySQL mode (default ports 8000 / 8501, LAN-accessible)
.\scripts\start_campusiq.ps1 -Network

# Isolated offline SQLite demo mode (if MySQL credentials are not configured yet)
.\scripts\start_campusiq.ps1 -DemoMode -Network
```

---

## 6. Automated Testing Guide

```powershell
cd C:\Users\NTC\Documents\antigravity\resilient-davinci\campusiq
.\.venv\Scripts\Activate.ps1
pytest -v
```

| Test File | Scope |
|---|---|
| `tests/test_database_and_migrations.py` | Non-destructive Alembic upgrades over pre-existing tables + ORM relationships |
| `tests/test_api_crud_and_auth.py` | FastAPI health, JWT auth, RBAC, student isolation, offer permissions, CRUD & duplicates |
| `tests/test_analytics.py` | Empty-state honesty + exact KPI, salary, branch, company, and drive calculations |
| `tests/test_ml_pipeline.py` | Quality audit, 9 EDA plots, training/persistence, prediction, missing-model 503 |
| `tests/test_search_engine.py` | SQL hard filters + FAISS semantic ranking + student RBAC |
| `tests/test_llm_and_rag.py` | Unconfigured/provider errors + DOCX upload, chunking, FAISS citations & not-found |
| `tests/test_agents_and_reports.py` | All 5 LangGraph workflows, multi-step routing, thread isolation, CSV/PDF exports |
| `tests/test_e2e_user_journeys.py` | Full end-to-end API journey from login to analytics, search, ML, RAG, agents & reports |
| `tests/test_frontend_smoke.py` | Role-gated 20-page configuration & theme smoke checks |
