# CampusIQ – AI Placement Analytics

**CampusIQ** is an AI-powered campus placement management and analytics project designed to help educational institutions organize student placement information, explore placement trends, and support data-informed placement decisions.

The project is planned as a unified platform combining placement data management, analytics, student search, machine-learning-based placement prediction, and an LLM-powered assistant.

> **Project status:** Under development. Features described as planned or proposed are not represented as completed unless their implementation is present in this repository.

## Project goals

- Organize student profiles, academic records, skills, projects, internships, and certifications.
- Maintain company, recruitment-drive, application, interview, and offer information.
- Analyze placement outcomes across academic and recruitment dimensions.
- Provide searchable student records using structured filters and, where implemented, semantic search.
- Experiment with machine-learning models that estimate placement likelihood.
- Provide natural-language access to approved institutional information through an LLM and retrieval-augmented generation (RAG).
- Explore agent-based orchestration for coordinating search, analytics, prediction, and reporting tasks.

## Planned capabilities

| Module | Purpose |
|---|---|
| Student management | Maintain student profiles and academic information. |
| Placement management | Track companies, drives, applications, interview stages, and offers. |
| Analytics dashboard | Present placement rates, salary statistics, and branch/year trends. |
| Student search | Find students using filters such as skills, CGPA, branch, internships, and placement status. |
| ML prediction | Evaluate classification models for placement-outcome prediction. |
| LLM assistant | Answer questions using approved institutional data and documents. |
| Agent orchestration | Coordinate specialist workflows for search, analytics, prediction, and reports. |

## Dataset

The initial model-development dataset is:

- **Source:** Hugging Face – [surya5678/Campus_Recruitment_CSV](https://huggingface.co/datasets/surya5678/Campus_Recruitment_CSV)
- **Total records:** 10,000
- **Splits:** 7,225 training, 1,275 validation, and 1,500 test records
- **Target:** `PlacementStatus`

Available features include CGPA, internships, projects, workshops/certifications, aptitude-test score, soft-skills rating, extracurricular activities, placement training, SSC marks, and HSC marks.

The dataset does **not** provide real student identities, student IDs, branches, company names, salary packages, admission dates, or placement years. Those fields must come from authorized institutional sources or clearly labelled synthetic demonstration records. They must not be inferred or fabricated from this dataset.

Data-quality checks have identified duplicate feature rows in the training split and a small number of matching feature profiles with conflicting labels across splits. These limitations should be documented during model evaluation. The original train, validation, and test splits should be preserved unless a justified evaluation protocol is documented.

## Proposed technology stack

The intended stack may include:

- **Language:** Python
- **Database:** MySQL
- **Backend:** FastAPI, SQLAlchemy, PyMySQL
- **Frontend/dashboard:** Streamlit
- **Data analysis:** Pandas, NumPy, Plotly, Matplotlib, Seaborn
- **Machine learning:** scikit-learn; optional XGBoost
- **Explainability:** SHAP
- **LLM and agents:** LangChain, LangGraph, Gemini API or Ollama
- **Semantic retrieval:** Sentence Transformers and FAISS
- **Testing and version control:** pytest, Git, GitHub

The final stack will reflect the dependencies and modules actually implemented.

## High-level architecture

1. **Data layer:** MySQL stores structured student, academic, company, recruitment, application, and offer records.
2. **Backend layer:** APIs and services validate requests and enforce access controls.
3. **Analytics layer:** SQL and Python generate placement summaries and visualizations.
4. **ML layer:** Training and evaluation pipelines build and assess placement prediction models.
5. **Search and knowledge layer:** Structured search is combined with semantic retrieval where available.
6. **AI layer:** An LLM and agent workflows coordinate approved tools and retrieve relevant institutional information.
7. **Presentation layer:** A dashboard exposes authorized search, analytics, and assistant functionality.

## Responsible use and data protection

- Use only authorized institutional student data.
- Keep credentials and API keys in environment variables; never commit secrets.
- Do not upload private student records to a public repository.
- Apply authentication, role-based access, and least-privilege database permissions.
- Treat model predictions as decision-support estimates, not guarantees or sole grounds for placement decisions.
- Evaluate class-wise precision, recall, F1-score, ROC-AUC, and the confusion matrix; do not report accuracy alone.
- Prevent data leakage and clearly disclose dataset limitations and evaluation methodology.

## Repository structure

The project workspace is organized around the following areas (some modules may still be placeholders or under development):

```text
CampusIQ/
├── backend/
│   ├── api/
│   ├── auth/
│   └── services/
├── database/
├── data/
│   ├── raw/
│   ├── processed/
│   └── sample/
├── frontend/
│   └── pages/
├── search_engine/
├── ml/
├── llm/
├── agents/
├── models/
├── reports/
├── tests/
├── inspect_dataset.py
├── requirements.txt
└── README.md
```

The exact contents may evolve as development progresses.

## Local setup

### 1. Clone the repository

```bash
git clone https://github.com/VydLabs/Campus_IQ_documents.git
cd Campus_IQ_documents
```

### 2. Create and activate a virtual environment

**Windows PowerShell**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS/Linux**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file for configuration such as database credentials and optional LLM API keys. Do not commit this file. Use the project's environment-variable template if one is provided.

### 5. Configure the database and run the application

Database initialization and application commands will be documented here as the corresponding setup scripts and entry points are finalized.

## Current development notes

- Python virtual environment and initial project structure have been set up.
- Dataset inspection has been performed for the initial placement-prediction dataset.
- MySQL has been installed and the `campusiq_db` database has been created.
- Database schema and application modules are being developed incrementally.

This section should be updated as features are implemented and tested.

## Roadmap

- [ ] Finalize normalized MySQL schema and relationships.
- [ ] Implement student and placement record APIs.
- [ ] Add secure authentication and role-based access.
- [ ] Build placement analytics dashboard.
- [ ] Train and evaluate baseline placement prediction models.
- [ ] Implement student search and filtering.
- [ ] Integrate an LLM with grounded retrieval and controlled database tools.
- [ ] Add agent orchestration and report generation.
- [ ] Add automated tests, deployment configuration, and documentation.

## Disclaimer

CampusIQ is an academic project under active development. Dataset-based predictions are experimental and should not be treated as definitive judgments about an individual student's employability.

---

**Project:** CampusIQ – AI Placement Analytics  
**GitHub:** [VydLabs](https://github.com/VydLabs)
