# CampusIQ – AI Placement Analytics

> **End-to-End Agentic AI Campus Placement Management, Analytics, Hybrid Search, Institutional RAG & ML Prediction Platform**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-20--Page%20App-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![MySQL](https://img.shields.io/badge/MySQL-19%20Tables%20%2B%20Alembic-4479A1?logo=mysql&logoColor=white)](https://www.mysql.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent%20AI-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![Tests](https://img.shields.io/badge/Pytest-Institutional-2EA44F)](tests/)

**CampusIQ** unifies institutional placement operations, live MySQL analytics, ML placement prediction (`scikit-learn` + `XGBoost` + `SHAP`), local FAISS semantic/hybrid student search (`all-MiniLM-L6-v2`), PDF/DOCX Retrieval-Augmented Generation (RAG), and a **LangGraph Supervisor + 5 Specialist Agents** workflow powered by **Ollama (`qwen2.5:3b`)** or **Hugging Face (`Qwen/Qwen3-4B-Instruct-2507`)**.

---

## Public placement studio

[**Open CampusIQ on Streamlit**](https://campusiq-ai-placement-analytics-t8zz8juvbbgnd2rkehdggg.streamlit.app/)

No sign-in or API key is needed. Start with **Overview** and filter the cohort. In **Search**, try `CGPA >= 8 with 2 internships`, or search interview guides and your own session notes. **Scenario lab** compares hypothetical inputs one at a time. In **Ask CampusIQ**, try “Compare placement rates by training”, “Explain my profile” or “What is a SQL join?”. **Methods** shows held-out results.

The public path uses Streamlit, HTTPX in-process HTTP transport and a separate read-only FastAPI service. A LangGraph supervisor coordinates cohort analysis, profile comparisons, search and response writing. Search combines structured conditions and word/character TF-IDF ranking over the preparation guide and pasted notes. It does not crawl the web. Only recognized filters affect calculations. The public service does not expose the institutional MySQL database, JWT routes or private student profiles.

### Running the public version

Use Linux x86-64 with Python 3.12 and a separate environment. From the repository root run

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r public_demo/requirements.txt pytest
python -m pytest -q public_demo/test_public.py
streamlit run public_demo/app.py
```

For other platforms use a compatible llama-cpp-python build instead of the Linux wheel. The first open-ended question downloads the [Qwen2.5 0.5B Instruct model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) (Q4_K_M, about 469 MiB, Apache 2.0) to temporary storage and checks the SHA-256. CPU inference is serialized. Model errors show a retrieval-only state. Generated answers may be wrong. Use the calculated figures for data questions. Session history keeps eight exchanges and uses the last exchange as context. Avoid entering personal or confidential information.

The [CC0 Campus Recruitment CSV](https://huggingface.co/datasets/surya5678/Campus_Recruitment_CSV/tree/ac94e87c75224424d5410e497302bb4fae335f00/raw_datasets) is included unchanged under public_demo/snapshot. The app checks all three hashes, uses ml/ingest.py, and removes 16 conflicting rows and 72 duplicates. Of 9,912 retained records, 4,119 are placed (41.56%). No company, date, branch or salary is available. Class-weighted model scores are for exploring patterns only and must never be used to screen applicants.

## Institutional application

The remaining architecture and setup refer to the separate, authenticated local platform.

## System Architecture

```mermaid
flowchart LR
    UI["Streamlit 20-Page UI (frontend/)"] -->|HTTP + JWT Bearer| API["FastAPI REST API & 4-Role RBAC (backend/)"]
    API --> DB[("MySQL campusiq_db (19 Tables + Alembic)")]
    API --> ML["ML Prediction & SHAP (ml/)"]
    API --> Search["Hybrid Student Search (search_engine/)"]
    API --> RAG["PDF/DOCX RAG + Cited Synthesis (llm/)"]
    API --> Agents["LangGraph Supervisor + 5 Specialists (agents/)"]
    Search --> FAISS_S[("Local FAISS: students.index (384-dim)")]
    RAG --> FAISS_R[("Local FAISS: rag_docs.index (384-dim)")]
    RAG --> LLM["Ollama (qwen2.5:3b) / Hugging Face (Qwen3-4B-Instruct)"]
    Agents --> Search
    Agents --> ML
    Agents --> RAG
    Agents --> DB
```

---

## Key Capabilities

| Layer | Implemented Features |
|---|---|
| **Operations & RBAC (`backend/`, `database/`)** | 19 normalized MySQL tables (`0001_initial`, `0002_rag_agents`), `bcrypt` password hashing, JWT auth, and 4 roles (`Administrator`, `Placement Officer`, `Faculty`, `Student`). Strictly separates `Applied`, `Shortlisted`, `Interviewing`, `Selected`, `Offer received`, `Offer accepted`, `Offer rejected`, and `Joined`. |
| **Interactive 20-Page UI (`frontend/`)** | Login, Dashboard, Student Profiles, Academics, Skills & Certifications, Internships & Projects, Companies, Drives, Applications, Interviews, Offers, Hybrid Search, Analytics, ML Prediction, AI Assistant, Agent History, Knowledge Base, Reports (CSV/PDF), and Admin Settings. |
| **Placement Analytics (`backend/services/`)** | Real SQL-backed KPIs (total, eligible, placed, unplaced, placement %, average/median/highest CTC LPA), branch & year trends, company stats, and honest empty states (synthetic demo rows are explicitly tagged `[DEMO]` / `is_demo=True`). |
| **Hybrid Student Search (`search_engine/`)** | Enforces exact SQL filters (`branch`, `min_cgpa`, `skills`, `graduation_year`, `has_internship`, `placement_status`, `company`, `job_role`) first, then ranks eligible profiles via local `sentence-transformers/all-MiniLM-L6-v2` + FAISS cosine similarity (student PII never leaves localhost). |
| **ML Prediction & XAI (`ml/`)** | Trained on [`surya5678/Campus_Recruitment_CSV`](https://huggingface.co/datasets/surya5678/Campus_Recruitment_CSV) (`7,171 / 1,258 / 1,483` after cleaning; kept separate from MySQL records), comparing Logistic Regression, Random Forest, and XGBoost with SHAP attribution and non-guarantee disclaimers. |
| **LLM & Document RAG (`llm/`)** | Shared service supporting local **Ollama (`qwen2.5:3b` / `llama3.2`)** and **Hugging Face `InferenceClient` (`Qwen/Qwen3-4B-Instruct-2507`)**. Extracts PDF/DOCX documents with page/section citations and refuses unsupported answers. |
| **LangGraph Agents (`agents/`)** | Compiled `StateGraph` (`supervisor` → `student_search`, `placement_analytics`, `ml_prediction`, `knowledge_retrieval`, `report_generation` → `final_response`) with `MemorySaver`, per-user thread isolation, validated read-only tools, and full execution trace logs. |

---

## Machine Learning Evaluation & Visual Analysis

Evaluated on the cleaned held-out test split (`1,483` records) of [`surya5678/Campus_Recruitment_CSV`](https://huggingface.co/datasets/surya5678/Campus_Recruitment_CSV) ([metrics.json](models/metrics.json)):

| Model | Test Accuracy | Test Precision | Test Recall | Test F1 | Test ROC-AUC |
|---|---:|---:|---:|---:|---:|
| **Logistic Regression (Selected)** | **0.7829** | **0.7110** | **0.8013** | **0.7534** | **0.8658** |

Only the selected model was evaluated on the held-out test set. Model selection used the validation split.

| CGPA vs. Placement | Feature Correlations | Training Class Distribution |
|---|---|---|
| ![CGPA vs Placement](models/eda/cgpa_vs_placement.png) | ![Correlation Matrix](models/eda/correlation_matrix.png) | ![Class Distribution](models/eda/class_distribution.png) |

---

## Quick Start (Windows PowerShell)

### 1. Clone & Install Dependencies
```powershell
git clone https://github.com/VydLabs/CampusIQ-AI-Placement-Analytics.git
cd CampusIQ-AI-Placement-Analytics

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)
```powershell
Copy-Item .env.example .env
```
Set your local values inside `.env` (never commit `.env`):
- **MySQL:** `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME=campusiq_db`
- **Security:** `JWT_SECRET_KEY` (generate via `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- **LLM:** either `LLM_PROVIDER=ollama` + `OLLAMA_MODEL=qwen2.5:3b` (with Ollama running at `http://127.0.0.1:11434`) **or** `HF_TOKEN` for Hugging Face `Qwen/Qwen3-4B-Instruct-2507`

### 3. Migrate Database, Train ML & Launch
```powershell
# Inspect MySQL & run non-destructive Alembic migrations
python scripts/check_db_connection.py
alembic upgrade head
python backend/auth/bootstrap.py

# Optional: seed clearly labeled [DEMO] synthetic records
python database/seed_demo.py

# Train & persist the ML pipeline from surya5678/Campus_Recruitment_CSV
python ml/ingest.py
python ml/quality_check.py
python ml/eda.py
python ml/train.py

# Launch FastAPI (port 8000) + network-accessible Streamlit (port 8501)
.\scripts\start_campusiq.ps1 -Network
```

Manual two-terminal startup:
```powershell
# Terminal 1 — FastAPI Backend
uvicorn backend.main:app --reload

# Terminal 2 — Streamlit UI (local + LAN)
streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```

---

## Automated Tests

```powershell
pytest -v
```
The institutional test suite covers database migrations, CRUD & RBAC, placement analytics, ML pipeline, hybrid search, LLM/Ollama/RAG citations, LangGraph multi-agent workflows, reports, and E2E journeys.

---

## Project Documentation

- [System Design, Schema, API, ML, Search, RAG & Agents Reference](docs/SYSTEM_DESIGN.md)
- [Installation, Configuration, Operations & Testing Guide](docs/OPERATIONS_AND_TESTING_GUIDE.md)
- [Requirements Document](Requiremnts_document_Vidya_khairnar_421.pdf)
- [Design Document](CampusIQ_Vidya_khr_design_document.pdf)

---

**Project:** CampusIQ – AI Placement Analytics  
**Author / GitHub:** [VydLabs](https://github.com/VydLabs)
