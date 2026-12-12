# CampusIQ – System Design, Architecture & Technical Reference

## 1. Architecture Overview

CampusIQ separates responsibilities across 6 modular layers inside `campusiq/`:

```mermaid
flowchart LR
    UI["Streamlit 20-Page UI (frontend/)"] -->|HTTP + JWT Bearer| API["FastAPI REST API & RBAC (backend/)"]
    API --> DB[("MySQL campusiq_db (SQLAlchemy + Alembic)")]
    API --> ML["ML Prediction & SHAP (ml/)"]
    API --> Search["Hybrid Student Search (search_engine/)"]
    API --> RAG["PDF/DOCX RAG + HF LLM (llm/)"]
    API --> Agents["LangGraph Multi-Agent Orchestrator (agents/)"]
    Search --> FAISS_S[("Local FAISS Index: students.index")]
    RAG --> FAISS_R[("Local FAISS Index: rag_docs.index")]
    RAG --> HF["Hugging Face InferenceClient (Qwen/Qwen3-4B-Instruct-2507)"]
    Agents --> Search
    Agents --> ML
    Agents --> RAG
    Agents --> DB
```

1. **Presentation Layer (`frontend/`):** 20-page Streamlit app communicating strictly over HTTP + JWT Bearer authentication via [api_client.py](frontend/api_client.py). Centralized design tokens and CSS live in [theme.py](frontend/theme.py).
2. **API & Security Layer (`backend/`):** Modular FastAPI application ([main.py](backend/main.py)) with Pydantic v2 schemas, `bcrypt` password hashing, JWT authentication, 4-role RBAC (`Administrator`, `Placement Officer`, `Faculty`, `Student`), pagination, structured JSON logging, and centralized exception handling.
3. **Database Layer (`database/`):** MySQL (`campusiq_db`) accessed via SQLAlchemy 2.x + PyMySQL with non-destructive, inspector-aware Alembic migrations (`0001_initial`, `0002_rag_agents`).
4. **Machine Learning Layer (`ml/`):** Reproducible Hugging Face dataset ingestion, data quality auditing, training-only EDA, Scikit-learn/XGBoost model training & comparison, SHAP explainability, joblib persistence, and prediction service.
5. **Hybrid Search & RAG Layer (`search_engine/`, `llm/`):**
   - **Student Search:** SQL exact hard filtering followed by local `sentence-transformers/all-MiniLM-L6-v2` + FAISS cosine similarity ranking (student PII never leaves localhost).
   - **Institutional RAG:** Validated PDF (`pymupdf`) and DOCX (`python-docx`) extraction preserving page/section labels, overlapping word chunking, FAISS indexing, and grounded LLM synthesis via `HuggingFaceLLMService`.
6. **Agentic AI Layer (`agents/`):** LangGraph `StateGraph` featuring a Supervisor Agent, 5 Specialist Agents (`student_search`, `placement_analytics`, `ml_prediction`, `knowledge_retrieval`, `report_generation`), validated read-only tools, `MemorySaver` checkpointer, and per-user DB conversation & execution trace persistence.

---

## 2. Database Schema Documentation (19 Tables)

All institutional and operational records live in `campusiq_db`. Migrations inspect existing tables/columns before applying incremental changes.

### Core Auth, Audit & Institutional Tables (`0001_initial`)

| Table | Key Columns & Constraints | Relationships |
|---|---|---|
| `roles` | `id` (PK), `name` (UNIQUE), `description` | `1 -> N` `users` |
| `users` | `id` (PK), `email` (UNIQUE), `password_hash`, `role_id` (FK -> `roles.id`), `is_active`, `is_demo` | `N -> 1` `roles`, `1 -> 0..1` `students`, `1 -> N` `audit_logs` |
| `branches` | `id` (PK), `code` (UNIQUE), `name` (UNIQUE), `degree` | `1 -> N` `students` |
| `students` | `id` (PK), `user_id` (UNIQUE FK -> `users.id`), `branch_id` (FK -> `branches.id`), `registration_number` (UNIQUE), `email` (UNIQUE), `graduation_year`, `current_semester`, `current_cgpa`, `active_backlogs`, `placement_status`, `is_eligible`, `is_demo` | `1 -> N` `academic_records`, `projects`, `internships`, `certifications`, `applications`; `M <-> N` `skills` via `student_skills` |
| `academic_records` | `id` (PK), `student_id` (FK -> `students.id`), `semester`, `sgpa`, `cgpa`, `backlogs`; `UNIQUE(student_id, semester)` | `N -> 1` `students` |
| `skills` | `id` (PK), `name` (UNIQUE), `category` | `M <-> N` `students` via `student_skills` |
| `student_skills` | `id` (PK), `student_id` (FK), `skill_id` (FK), `proficiency_level`, `years_experience`; `UNIQUE(student_id, skill_id)` | Join table for `students` & `skills` |
| `projects` | `id` (PK), `student_id` (FK), `title`, `domain`, `tech_stack`, `description`, `project_url` | `N -> 1` `students` |
| `internships` | `id` (PK), `student_id` (FK), `company_name`, `role_title`, `domain`, `duration_months`, `stipend_monthly` | `N -> 1` `students` |
| `certifications` | `id` (PK), `student_id` (FK), `title`, `issuing_organization`, `credential_id`, `skill_area` | `N -> 1` `students` |
| `companies` | `id` (PK), `name` (UNIQUE), `industry`, `tier`, `location`, `is_demo` | `1 -> N` `placement_drives` |
| `placement_drives` | `id` (PK), `company_id` (FK), `drive_title`, `job_role`, `academic_year`, `min_cgpa`, `max_backlogs`, `eligible_branches`, `package_lpa_min`, `package_lpa_max`, `status`, `is_demo` | `N -> 1` `companies`, `1 -> N` `applications` |
| `applications` | `id` (PK), `student_id` (FK), `drive_id` (FK), `status`, `applied_at`; `UNIQUE(student_id, drive_id)` | `N -> 1` `students`, `N -> 1` `placement_drives`, `1 -> N` `interview_rounds`, `1 -> N` `placement_offers` |
| `interview_rounds` | `id` (PK), `application_id` (FK), `round_number`, `round_name`, `status`, `score`, `feedback`; `UNIQUE(application_id, round_number)` | `N -> 1` `applications` |
| `placement_offers` | `id` (PK), `application_id` (FK), `offered_role`, `ctc_lpa`, `base_salary_lpa`, `offer_status`, `joining_status`, `joining_date`, `is_demo` | `N -> 1` `applications` |
| `audit_logs` | `id` (PK), `user_id` (FK -> `users.id`), `action`, `resource_type`, `resource_id`, `details_json`, `created_at` | `N -> 1` `users` |

### RAG & Agentic AI Tables (`0002_rag_agents`)

| Table | Purpose |
|---|---|
| `rag_documents` | Metadata (`filename`, `category`, `file_path`, `file_size_bytes`, `chunk_count`, `uploaded_by_user_id`) for uploaded institutional PDF/DOCX documents. |
| `agent_conversations` | Per-user conversation threads (`thread_id` UNIQUE, `user_id`, `title`). Cross-user access is blocked (`403`). |
| `agent_messages` | Ordered `user` and `assistant` turns plus JSON metadata linked to `agent_conversations`. |
| `agent_execution_logs` | Persisted LangGraph traces (`user_query`, `selected_agent`, `routing_reason`, `status`, `tools_called_json`, `sources_json`, `trace_json`, `error_message`, `duration_ms`). |

**Application Lifecycle Distinction:** `Applied` → `Shortlisted` → `Interviewing` → `Selected` → `Offer received` → `Offer accepted` / `Offer rejected` → `Joined`. Selection does **not** mark a student `Placed`; only `Offer accepted` or `Joined` updates placement confirmation.

---

## 3. REST API Reference (`/api/v1`)

| Domain | Endpoints | Role Access |
|---|---|---|
| **Health** | `GET /api/v1/health` | Public (honest live DB, ML, FAISS & LLM status) |
| **Auth & Users** | `POST /auth/login`, `POST /auth/token`, `GET /auth/me`, `GET/POST /auth/users`, `PATCH /auth/users/{id}/role` | Public login; Authenticated `/me`; `Administrator` for user management |
| **Branches & Skills** | `GET/POST /branches`, `GET/POST /skills` | Authenticated read; Admin/Officer create branches; Admin/Officer/Faculty create skills |
| **Students & Academics** | `GET/POST /students`, `GET/PATCH/DELETE /students/{id}`, `GET/POST /students/{id}/academics\|skills\|projects\|internships\|certifications` | Staff read/manage; `Student` strictly isolated to own `student_id` (`403` otherwise); `Administrator` delete |
| **Companies & Drives** | `GET/POST/PATCH /companies`, `GET/POST/PATCH /drives` | Authenticated read; Admin/Officer create/update |
| **Applications & Interviews** | `GET/POST /applications`, `PATCH /applications/{id}/status`, `GET/POST /applications/{id}/interviews`, `PATCH /interviews/{id}` | Staff & own-student application create/read; Admin/Officer update status & rounds |
| **Offers** | `GET/POST /offers`, `PATCH /offers/{id}` | Admin/Officer issue & set joining status; `Student` may only `Offer accepted` / `Offer rejected` on own offer (`403` on joining fields) |
| **Analytics** | `GET /analytics/overview` | `Administrator`, `Placement Officer`, `Faculty` |
| **Search** | `POST /search/students`, `POST /search/reindex` | Authenticated search (`Student` scoped to own ID); Admin/Officer reindex |
| **ML Prediction** | `GET /ml/info`, `POST /ml/predict` | Authenticated |
| **LLM & RAG** | `GET /rag/llm-health`, `GET/POST /rag/documents`, `POST /rag/query` | Authenticated read/query; Admin/Officer/Faculty upload |
| **Agents** | `POST /agents/chat`, `GET /agents/conversations`, `GET /agents/conversations/{thread_id}`, `GET /agents/executions` | Authenticated; strictly user-isolated (`403` on foreign `thread_id`) |
| **Reports** | `GET /reports/placement-summary?fmt=csv\|pdf`, `GET /reports/students-export?fmt=csv\|pdf` | `Administrator`, `Placement Officer`, `Faculty` |

---

## 4. Machine Learning Pipeline (`ml/`)

- **Dataset:** Hugging Face `surya5678/Campus_Recruitment_CSV` (10,000 records; preserved splits: `train` = 7,225, `validation` = 1,275, `test` = 1,500; kept strictly separate from MySQL student tables).
- **Quality Audit (`data/processed/data_quality_report.md`):** 43 full duplicates in `train`; cross-split feature overlap (`17` train∩val, `16` train∩test, `2` val∩test) and `8` conflicting-label feature groups documented without silent row deletion.
- **Training (`ml/train.py`):** Median imputation + `StandardScaler` on numeric features and `OneHotEncoder(handle_unknown="ignore")` on categorical features fitted strictly on `train`. Training-only class balancing (`class_weight="balanced"` / `scale_pos_weight`).
- **Selected Model:** `LogisticRegression` (selection score `0.6 * val_roc_auc + 0.4 * val_f1`):
  - **Validation:** Accuracy `0.7922` | Precision `0.7288` | Recall `0.8037` | F1 `0.7644` | ROC-AUC `0.8759`
  - **Test:** Accuracy `0.7840` | Precision `0.7167` | Recall `0.8032` | F1 `0.7575` | ROC-AUC `0.8683`
  - **Comparator Test Metrics:** `RandomForest` (ROC-AUC `0.8615`, F1 `0.7448`), `XGBoost` (ROC-AUC `0.8620`, F1 `0.7358`).
- **Explainability:** SHAP `LinearExplainer` global importance (`models/shap_summary.png`) + per-prediction contributing features and mandatory non-guarantee disclaimer in [predict.py](ml/predict.py).

---

## 5. Search Engine, LLM & RAG, and LangGraph Workflows

- **Hybrid Student Search (`search_engine/hybrid_search.py`):** Enforces exact SQL conditions first (`branch`, `min_cgpa`, `graduation_year`, `skills`, `has_internship`, `placement_status`, `company_query`, `job_role_query`), then ranks eligible candidates using local `sentence-transformers/all-MiniLM-L6-v2` (384-dim) FAISS cosine similarity (`0.65 * semantic + 0.25 * lexical + 0.10 * normalized_cgpa`). Semantic scores never override SQL hard filters.
- **LLM Service (`llm/client.py`):** Uses `huggingface_hub.InferenceClient.chat_completion` for `Qwen/Qwen3-4B-Instruct-2507` (with configurable `HF_PROVIDER`, dedicated `HF_BASE_URL`, optional `HF_LOCAL_FALLBACK_MODEL`, timeouts, and bounded retries). Raises explicit `LLMConfigurationError` / `LLMProviderError` when unconfigured or unreachable—never fabricates answers.
- **Institutional RAG (`llm/rag_service.py`):** Validates PDF/DOCX extensions and size (`MAX_UPLOAD_MB`), extracts text preserving `Page N` / `Section N` / `Table N` provenance and original filename, splits into overlapping word chunks, indexes in `rag_docs.index`, and prompts the LLM to cite sources or explicitly report missing evidence.
- **LangGraph Agentic AI (`agents/graph.py`):** Compiled `StateGraph` with `MemorySaver` checkpointer:
  - `supervisor` → conditional routing (`1..3` ordered specialists) → `[student_search | placement_analytics | ml_prediction | knowledge_retrieval | report_generation]` → `final_response` → `END`.
  - Validated read-only `AgentToolBox` (`search_students`, `get_student_profile`, `get_placement_statistics`, `get_branch_placement_report`, `get_company_placement_report`, `predict_placement`, `search_placement_documents`, `generate_placement_report`) enforces RBAC and zero arbitrary SQL.

---

## 6. Security & Known Limitations

- **No Hardcoded Secrets:** Database passwords, JWT secret keys, initial admin passwords, and `HF_TOKEN` are never stored in code or tests.
- **Known Limitations:**
  - Live MySQL (`campusiq_db`) connectivity and hosted `Qwen/Qwen3-4B-Instruct-2507` inference require valid local `.env` credentials (`DB_PASSWORD`, `HF_TOKEN`).
  - No visual reference image was attached to the session, so [theme.py](frontend/theme.py) implements a neutral, centralized institutional-analytics design system that can be swapped via central color tokens.
  - Automated `pytest` suites run offline against isolated SQLite DBs, deterministic test embedders, and stub LLM doubles; live MySQL and hosted HF token checks require user credentials.
