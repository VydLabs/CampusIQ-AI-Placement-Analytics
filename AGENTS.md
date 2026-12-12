# CampusIQ — Project Instructions & Engineering Rules (`AGENTS.md`)

## 1. Project Identity & Scope

- **Project:** CampusIQ – AI Placement Analytics
- **Project Root:** `campusiq/`
- **Goal:** Full-stack, database-backed, ML-powered, hybrid-search, RAG, and LangGraph agentic AI campus placement management and intelligence platform.
- **No Prototypes:** Every major screen and feature must connect to a working FastAPI endpoint, MySQL database query, trained ML model, FAISS/SQL search engine, Hugging Face LLM service, or LangGraph workflow.

---

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| Frontend | Streamlit (`campusiq/frontend/`) |
| Backend / API | FastAPI + Uvicorn (`campusiq/backend/`) |
| Database | MySQL (`campusiq_db`) via SQLAlchemy 2.x + PyMySQL |
| Migrations | Alembic (`campusiq/database/migrations/`) |
| Data & Analytics | Pandas, NumPy, Plotly, Matplotlib, Seaborn |
| ML & Explainability | Scikit-learn, XGBoost (if compatible), SHAP, joblib |
| LLM & Inference | Hugging Face `InferenceClient` (`Qwen/Qwen3-4B-Instruct-2507` primary; configurable provider/base URL) |
| Agent Orchestration | LangGraph (`StateGraph`) + LangChain abstractions where helpful |
| Embeddings & Vector Store | `sentence-transformers/all-MiniLM-L6-v2` (local) + FAISS |
| Testing | Pytest |

---

## 3. Architecture & Security Rules

1. **Strict Layer Separation:**
   - **Streamlit** is the sole user-facing UI and communicates with **FastAPI** over HTTP (never direct DB writes or bypassing FastAPI auth from UI pages).
   - **FastAPI** owns business logic, authentication, RBAC authorization, validation, and database access.
   - **MySQL (`campusiq_db`)** is the single source of truth for structured institutional records.
   - **Reusable Services:** Analytics, ML inference, hybrid search, RAG, and report generation live in dedicated service/module layers—never inline in Streamlit pages.
2. **MySQL Safety Rules (CRITICAL):**
   - **Never** reset MySQL passwords.
   - **Never** drop, delete, recreate, or overwrite `campusiq_db` or existing tables.
   - **Never** assume `campusiq_db` is empty; inspect existing tables/columns first and use safe, incremental Alembic migrations.
   - **Never** allow the LLM or agents to execute arbitrary/raw SQL. Only approved parameterized SQLAlchemy queries or read-only query templates are permitted.
3. **Secrets & Credentials:**
   - **Never** hardcode database passwords, JWT secrets, default admin passwords, or `HF_TOKEN` in source code, tests, or docs.
   - Load all secrets and environment settings from `.env` / environment variables via Pydantic Settings.
   - Admin initialization must run via explicit CLI / environment configuration, never hardcoded default credentials in UI/code.
4. **Dataset & Synthetic Data Separation:**
   - ML training dataset: `surya5678/Campus_Recruitment_CSV` (10,000 rows; splits: 7,225 train / 1,275 validation / 1,500 test; features: `CGPA`, `Internships`, `Projects`, `Workshops/Certifications`, `AptitudeTestScore`, `SoftSkillsRating`, `ExtracurricularActivities`, `PlacementTraining`, `SSC_Marks`, `HSC_Marks`, `PlacementStatus`).
   - Preserve original train/validation/test splits; fit preprocessing only on training data; never apply resampling (e.g., SMOTE) to validation or test splits.
   - **Never** invent names, registration numbers, branches, companies, salaries, or placement years from the ML dataset. Keep ML datasets separate from institutional MySQL tables.
   - Any demo records seeded into MySQL must live in an explicit, separate seed script and be clearly labeled synthetic/demo data.
5. **Privacy, Grounding & Honest Diagnostics:**
   - Do not send private student records to external embedding APIs—use local `sentence-transformers` + FAISS.
   - Enforce RBAC (`Administrator`, `Placement Officer`, `Faculty`, `Student`) across FastAPI routes, student search, AI tools, and conversation memory.
   - Distinguish application lifecycle states accurately (`Applied`, `Shortlisted`, `Interviewing`, `Selected`, `Offer received`, `Offer accepted`, `Offer rejected`, `Joined`). Selection != Joining.
   - Never fabricate placement statistics, salaries, LLM responses, agent traces, or health checks. When a dependency (MySQL, `HF_TOKEN`, ML artifact, FAISS index) is unavailable, report a clear diagnostic error.

---

## 4. Development & Testing Requirements

- Develop and verify **module by module** (do not skip validation gates):
  1. Audit & Planning (Prompt 0)
  2. MySQL inspection + Alembic migrations + FastAPI foundation + Auth/RBAC + tests (Prompt 1)
  3. ML pipeline + EDA + evaluation + SHAP + prediction service + tests (Prompt 2)
  4. Placement management CRUD + DB-backed Plotly analytics + tests (Prompt 3)
  5. Structured, semantic (FAISS), and hybrid student search + RBAC tests (Prompt 4)
  6. Hugging Face `InferenceClient` LLM service + PDF/DOCX RAG + tests (Prompt 5)
  7. LangGraph multi-agent system + tools + memory + trace UI + tests (Prompt 6)
  8. Complete 20-page Streamlit app + cohesive theme + RBAC navigation (Prompt 7)
  9. End-to-end QA & browser/UI verification (Prompt 8)
  10. Final documentation, `.env.example`, startup guides, and verification report (Prompt 9)
- Every module requires automated `pytest` coverage covering happy paths, invalid inputs, edge cases, and RBAC/authorization.
- Use a dedicated virtual environment inside `campusiq\.venv` to isolate dependencies cleanly from sibling projects.
