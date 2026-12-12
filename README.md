# CampusIQ – AI Placement Analytics

**CampusIQ** is a complete end-to-end campus placement management, analytics, machine learning prediction, hybrid student search, institutional RAG, and LangGraph agentic AI platform built with **FastAPI**, **Streamlit**, **MySQL**, **Scikit-learn / XGBoost / SHAP**, **FAISS**, **Sentence Transformers (`all-MiniLM-L6-v2`)**, **Ollama / Hugging Face LLM**, and **LangGraph**.

---

## 1. Prerequisites

- Python 3.11+ (`campusiq\.venv` included locally, ignored by Git)
- Running MySQL 8.x+ server with database `campusiq_db`
- **LLM Provider (choose one):**
  - **Local Ollama (`OLLAMA_MODEL=qwen2.5:3b` or `llama3.2:latest`)** running at `http://127.0.0.1:11434`, **or**
  - **Hugging Face Hub (`HF_TOKEN`)** for hosted `Qwen/Qwen3-4B-Instruct-2507` (or `HF_LOCAL_FALLBACK_MODEL`)

---

## 2. Environment Setup (Windows PowerShell)

```powershell
git clone https://github.com/VydLabs/CampusIQ-AI-Placement-Analytics.git
cd CampusIQ-AI-Placement-Analytics

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# Fill in: DB_USER, DB_PASSWORD, JWT_SECRET_KEY, and either OLLAMA_MODEL=qwen2.5:3b or HF_TOKEN
```

---

## 3. Database Inspection & Safe Migrations

```powershell
python scripts/check_db_connection.py
alembic upgrade head
python backend/auth/bootstrap.py
# Optional synthetic [DEMO] records:
python database/seed_demo.py
```

---

## 4. Machine Learning Pipeline (`surya5678/Campus_Recruitment_CSV`)

Trained strictly on Hugging Face [`surya5678/Campus_Recruitment_CSV`](https://huggingface.co/datasets/surya5678/Campus_Recruitment_CSV) (`7,225` train / `1,275` validation / `1,500` test preserved splits; kept strictly separate from operational MySQL student records):

```powershell
python ml/ingest.py
python ml/quality_check.py
python ml/eda.py
python ml/train.py
```

- **Selected Model:** `LogisticRegression` (Test Accuracy `0.7840`, Precision `0.7167`, Recall `0.8032`, F1 `0.7575`, ROC-AUC `0.8683`) with SHAP `LinearExplainer` attribution (`models/metrics.json`).
- **Disclaimer:** Dataset-based predictions are statistical estimates for decision support and are not guaranteed placement outcomes.

---

## 5. Run the Application (Local & LAN)

**Two-terminal manual launch:**
```powershell
# Terminal 1 — FastAPI Backend
uvicorn backend.main:app --reload

# Terminal 2 — Streamlit Frontend (local + LAN)
streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```

**Or single-command PowerShell launcher:**
```powershell
.\scripts\start_campusiq.ps1 -Network
```

---

## 6. Automated Tests & Documentation

```powershell
pytest -v
```

- [System Design, Schema, API, ML, Search, RAG & Agents Reference](docs/SYSTEM_DESIGN.md)
- [Installation, Configuration, Operations & Testing Guide](docs/OPERATIONS_AND_TESTING_GUIDE.md)
- [Requirements Document](Requiremnts_document_Vidya_khairnar_421.pdf) | [Design Document](CampusIQ_Vidya_khr_design_document.pdf)

---

**Project:** CampusIQ – AI Placement Analytics  
**GitHub:** [VydLabs](https://github.com/VydLabs)
