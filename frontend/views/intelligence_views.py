"""Pages 13, 15, 16, 17, 18, 19, and 20: Search, ML Prediction, AI Assistant, Agent History, Knowledge Base, Reports, Settings."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import ApiClientError, CampusIQClient
from frontend.theme import apply_plotly_theme, render_kpi_card, render_page_header

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[2]


def _safe_get(client: CampusIQClient, path: str, params: dict[str, Any] | None = None, **kwargs: Any) -> Any | None:
    try:
        return client.request("GET", path, params=params, **kwargs)
    except ApiClientError as exc:
        st.error(f"Request failed ({exc.status_code}): {exc.detail}")
        return None


def page_student_search(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header(
        "Hybrid Student Search Engine",
        "Exact SQL filtering combined with local Sentence-Transformer + FAISS semantic retrieval.",
        badge="SQL + Local FAISS",
    )

    c_top1, c_top2, c_top3 = st.columns([3, 1, 1])
    query = c_top1.text_input(
        "Natural-Language or Keyword Query",
        placeholder="e.g., AIML students with Python, SQL and data analytics internship experience",
    )
    mode = c_top2.selectbox("Search Mode", ["hybrid", "structured", "semantic"])
    sort_by = c_top3.selectbox("Sort By", ["relevance", "cgpa_desc", "cgpa_asc", "name_asc"])

    with st.expander("Advanced Structured Filters", expanded=True):
        f1, f2, f3, f4 = st.columns(4)
        branch = f1.text_input("Branch Code/Name", placeholder="AIML")
        min_cgpa = f2.number_input("Min CGPA", 0.0, 10.0, 0.0, 0.1)
        grad_year = f3.number_input("Graduation Year (0 = any)", 0, 2035, 0)
        placement_status = f4.selectbox("Placement Status", ["Any", "Unplaced", "Eligible", "Placed", "Opted Out", "Ineligible"])

        f5, f6, f7, f8 = st.columns(4)
        skills_raw = f5.text_input("Required Skills (comma separated)", placeholder="Python, SQL")
        internship_opt = f6.selectbox("Internship Experience", ["Any", "Has Internship", "No Internship"])
        company_q = f7.text_input("Company Applied/Offered")
        role_q = f8.text_input("Job Role")

    b_col1, b_col2 = st.columns([1.8, 3.2])
    page_num = st.number_input("Page", min_value=1, value=1, step=1)
    if user["role_name"] in {"Administrator", "Placement Officer"}:
        if b_col1.button("Rebuild FAISS Index"):
            try:
                res = client.request("POST", "/api/v1/search/reindex")
                st.success(f"Re-indexed {res['indexed_students']} student profiles locally.")
            except ApiClientError as exc:
                st.error(exc.detail)

    payload: dict[str, Any] = {
        "query": query or None,
        "mode": mode,
        "branch": branch or None,
        "min_cgpa": float(min_cgpa) if min_cgpa > 0 else None,
        "graduation_year": int(grad_year) if grad_year > 0 else None,
        "placement_status": None if placement_status == "Any" else placement_status,
        "skills": [s.strip() for s in skills_raw.split(",") if s.strip()] or None,
        "has_internship": True if internship_opt == "Has Internship" else (False if internship_opt == "No Internship" else None),
        "company_query": company_q or None,
        "job_role_query": role_q or None,
        "sort_by": sort_by,
        "page": int(page_num),
        "page_size": 10,
    }

    try:
        res = client.request("POST", "/api/v1/search/students", json_body=payload)
    except ApiClientError as exc:
        st.error(f"Search failed: {exc.detail}")
        return

    st.caption(f"Matched **{res['total']}** student(s) | Page {res['page']} of {max(1, res['total_pages'])} | Local FAISS Index: {'Ready' if res['index_ready'] else 'Auto-build pending'}")

    items = res.get("items", [])
    if not items:
        st.info("No students match the selected structured + semantic criteria.")
        return

    for s in items:
        demo_badge = '<span class="ciq-badge ciq-badge-amber">DEMO</span>' if s.get("is_demo") else ""
        skills_text = html.escape(", ".join(s["skills"]) or "None")
        card_html = (
            '<div class="ciq-card">'
            f"{demo_badge}<strong>{html.escape(s['full_name'])}</strong> &nbsp;·&nbsp; "
            f"<code>{html.escape(s['registration_number'])}</code>"
            f" &nbsp;·&nbsp; Branch: <b>{html.escape(str(s['branch_code']))}</b>"
            f" &nbsp;·&nbsp; CGPA: <b>{s['current_cgpa']:.2f}</b>"
            f" &nbsp;·&nbsp; Status: <b>{html.escape(s['placement_status'])}</b>"
            f'<br><span style="color:#475569;font-size:0.88rem;">'
            f"Skills: {skills_text} | Internships: {s['internship_count']} | "
            f"Projects: {s['project_count']} | Certs: {s['certification_count']}"
            "</span>"
            f'<br><span style="color:#2563EB;font-size:0.84rem;">'
            f"Relevance ({s['relevance_score']:.3f}): {html.escape(s['relevance_explanation'])}"
            "</span>"
            "</div>"
        )
        st.markdown(card_html, unsafe_allow_html=True)

    with st.expander("Inspect Matched Student Full Profile"):
        st_choice_map = {f"{s['registration_number']} — {s['full_name']}": s["student_id"] for s in items}
        sel_label = st.selectbox("Select Student", list(st_choice_map.keys()), key="search_profile_sel")
        sel_sid = st_choice_map[sel_label]
        st_detail = _safe_get(client, f"/api/v1/students/{sel_sid}")
        if st_detail:
            st.write(
                f"**Email:** {st_detail['email']} | **Semester:** {st_detail['current_semester']} | "
                f"**Backlogs:** {st_detail['active_backlogs']} | **Eligible:** {st_detail['is_eligible']}"
            )
            if st_detail.get("bio"):
                st.write(f"**Bio:** {st_detail['bio']}")
            p_rows = _safe_get(client, f"/api/v1/students/{sel_sid}/projects") or []
            i_rows = _safe_get(client, f"/api/v1/students/{sel_sid}/internships") or []
            if p_rows:
                st.write("**Projects:**", ", ".join(p["title"] for p in p_rows))
            if i_rows:
                st.write("**Internships:**", ", ".join(f"{i['role_title']} @ {i['company_name']}" for i in i_rows))


def page_placement_prediction(client: CampusIQClient) -> None:
    render_page_header(
        "ML Placement Prediction",
        "Predict placement likelihood using the persisted Scikit-learn / XGBoost pipeline trained on surya5678/Campus_Recruitment_CSV.",
        badge="ML + Explainability",
    )

    info = _safe_get(client, "/api/v1/ml/info")
    if info is None:
        return
    if not info.get("ready"):
        st.warning("ML model artifacts are not trained yet. Run `python ml/ingest.py` and `python ml/train.py` first.")
        return

    splits = info.get("training_metadata", {}).get("split_sizes") or {}
    split_str = (
        f"Train: {splits.get('train', 0):,} | Validation: {splits.get('validation', 0):,} | Test: {splits.get('test', 0):,}"
        if splits
        else "N/A"
    )
    st.caption(f"Active Model: **{info.get('selected_model')}** | Dataset Splits: {split_str}")

    with st.expander("Model Evaluation Metrics, Explainability & EDA"):
        val_m = info.get("validation_metrics") or {}
        test_m = info.get("test_metrics") or {}
        if test_m:
            comp_rows = [
                {
                    "model": m_name,
                    "accuracy": m_vals.get("accuracy"),
                    "precision": m_vals.get("precision"),
                    "recall": m_vals.get("recall"),
                    "f1_score": m_vals.get("f1_score"),
                    "roc_auc": m_vals.get("roc_auc"),
                }
                for m_name, m_vals in test_m.items()
            ]
            st.subheader("Test Split Model Comparison")
            st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)
        elif val_m:
            st.json(val_m)

        glob = info.get("global_importance") or []
        if glob:
            fig_g = px.bar(
                pd.DataFrame(glob[:10]),
                x="importance",
                y="feature",
                orientation="h",
                title="Global Feature Importance (SHAP / Model)",
            )
            st.plotly_chart(apply_plotly_theme(fig_g, height=300), use_container_width=True)

        img_cols = st.columns(3)
        for col, fname, cap in [
            (img_cols[0], CAMPUSIQ_ROOT / "models" / "roc_curve.png", "Test ROC Curves"),
            (img_cols[1], CAMPUSIQ_ROOT / "models" / "pr_curve.png", "Precision-Recall Curves"),
            (img_cols[2], CAMPUSIQ_ROOT / "models" / "shap_summary.png", "SHAP Global Summary"),
        ]:
            if fname.exists():
                col.image(str(fname), caption=cap, use_container_width=True)

    with st.form("ml_predict_form"):
        c1, c2, c3, c4 = st.columns(4)
        cgpa = c1.number_input("CGPA", 0.0, 10.0, 8.4, 0.1)
        internships = c2.number_input("Internships", 0, 10, 1)
        projects = c3.number_input("Projects", 0, 20, 2)
        workshops = c4.number_input("Certifications / Workshops", 0, 20, 2)

        c5, c6, c7, c8 = st.columns(4)
        aptitude = c5.number_input("Aptitude Test Score", 0.0, 100.0, 82.0, 1.0)
        soft_skills = c6.number_input("Soft Skills Rating", 0.0, 5.0, 4.2, 0.1)
        extra = c7.selectbox("Extracurricular Activities", ["Yes", "No"])
        training = c8.selectbox("Placement Training", ["Yes", "No"])

        c9, c10 = st.columns(2)
        ssc = c9.number_input("SSC Marks (%)", 0.0, 100.0, 85.0, 0.5)
        hsc = c10.number_input("HSC Marks (%)", 0.0, 100.0, 84.0, 0.5)
        submitted = st.form_submit_button("Run Placement Prediction", type="primary")

    if submitted:
        try:
            res = client.request(
                "POST",
                "/api/v1/ml/predict",
                json_body={
                    "CGPA": float(cgpa),
                    "Internships": int(internships),
                    "Projects": int(projects),
                    "Workshops/Certifications": int(workshops),
                    "AptitudeTestScore": float(aptitude),
                    "SoftSkillsRating": float(soft_skills),
                    "ExtracurricularActivities": extra,
                    "PlacementTraining": training,
                    "SSC_Marks": float(ssc),
                    "HSC_Marks": float(hsc),
                },
            )
            m1, m2, m3 = st.columns(3)
            prob = f"{res['placement_probability'] * 100:.1f}%" if res["placement_probability"] is not None else "N/A"
            with m1:
                render_kpi_card("Predicted Outcome", res["predicted_class"], "Statistical ML estimate")
            with m2:
                render_kpi_card("Estimated Probability", prob, "Class 1 (Placed) probability")
            with m3:
                render_kpi_card("Model Used", res["model_used"], "Persisted scikit-learn pipeline")
            st.write(f"**Explanation:** {res['explanation']}")
            if res["contributing_features"]:
                df_c = pd.DataFrame(res["contributing_features"])
                fig = px.bar(df_c, x="impact", y="feature", color="direction", orientation="h", title="Top Contributing Features")
                st.plotly_chart(apply_plotly_theme(fig, height=280), use_container_width=True)
            st.info(res["disclaimer"])
        except ApiClientError as exc:
            st.error(exc.detail)


def page_ai_assistant(client: CampusIQClient) -> None:
    render_page_header(
        "CampusIQ LangGraph AI Assistant",
        "Supervisor + Specialist multi-agent workflow backed by Ollama / Hugging Face LLM, MySQL analytics, FAISS hybrid search, RAG, and ML.",
        badge="LangGraph Agents",
    )

    if "assistant_thread_id" not in st.session_state:
        st.session_state["assistant_thread_id"] = None
    if "assistant_messages" not in st.session_state:
        st.session_state["assistant_messages"] = []
    if "last_agent_trace" not in st.session_state:
        st.session_state["last_agent_trace"] = None

    top_c1, top_c2 = st.columns([3, 1])
    convs = _safe_get(client, "/api/v1/agents/conversations") or []
    if convs:
        conv_map = {"(Current / New Thread)": None, **{f"{c['title']} ({c['thread_id']})": c["thread_id"] for c in convs[:20]}}
        chosen_conv = top_c1.selectbox("Resume Saved Conversation", list(conv_map.keys()), key="conv_resume_sel")
        chosen_tid = conv_map[chosen_conv]
        if chosen_tid and chosen_tid != st.session_state.get("assistant_thread_id"):
            if top_c1.button("Load Selected Thread"):
                msgs = _safe_get(client, f"/api/v1/agents/conversations/{chosen_tid}")
                if msgs is not None:
                    st.session_state["assistant_thread_id"] = chosen_tid
                    st.session_state["assistant_messages"] = [
                        {"role": m["role"], "content": m["content"]} for m in msgs
                    ]
                    st.session_state["last_agent_trace"] = None
                    st.rerun()
    if top_c2.button("New Chat", use_container_width=True):
        st.session_state["assistant_thread_id"] = None
        st.session_state["assistant_messages"] = []
        st.session_state["last_agent_trace"] = None
        st.rerun()

    suggestions = [
        "Find AIML students with CGPA above 8.0 who know Python and SQL.",
        "Compare placement percentages across branches.",
        "What are the eligibility criteria for the current placement policy?",
        "Find eligible unplaced AIML students and summarize their skills.",
    ]
    with st.expander("Suggested Queries", expanded=True):
        selected_prompt = None
        for idx, q_text in enumerate(suggestions):
            if st.button(q_text, key=f"sugg_{idx}", use_container_width=True):
                selected_prompt = q_text

    chat_col, trace_col = st.columns([1.45, 1])
    with chat_col:
        for msg in st.session_state["assistant_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        user_input = st.chat_input("Ask CampusIQ about students, placement analytics, policies, or predictions...")
        query_to_run = selected_prompt or user_input
        if query_to_run:
            st.session_state["assistant_messages"].append({"role": "user", "content": query_to_run})
            with st.spinner("LangGraph Supervisor routing & executing tools..."):
                try:
                    res = client.request(
                        "POST",
                        "/api/v1/agents/chat",
                        json_body={"query": query_to_run, "thread_id": st.session_state["assistant_thread_id"]},
                        timeout=90.0,
                    )
                    st.session_state["assistant_thread_id"] = res["thread_id"]
                    st.session_state["last_agent_trace"] = res
                    answer = res.get("final_answer") or res.get("error") or "No response returned."
                    st.session_state["assistant_messages"].append({"role": "assistant", "content": answer})
                    st.rerun()
                except ApiClientError as exc:
                    st.error(f"Assistant error: {exc.detail}")

    with trace_col:
        st.subheader("Agent Execution Transparency")
        trace = st.session_state.get("last_agent_trace")
        if not trace:
            st.info("Submit a query to inspect live LangGraph routing, tools called, sources, and execution timeline.")
        else:
            st.write(f"**Status:** `{trace.get('status')}` | **Duration:** `{trace.get('duration_ms')} ms`")
            st.write(f"**Selected Agent:** `{trace.get('selected_agent')}`")
            st.write(f"**Plan:** `{trace.get('plan')}`")
            st.write(f"**Routing Reason:** {trace.get('routing_reason')}")
            if trace.get("error"):
                st.error(trace["error"])
            with st.expander("Tools Called & Results", expanded=True):
                st.json(trace.get("tool_calls", []))
            with st.expander("Verified Sources"):
                st.json(trace.get("sources", []))
            with st.expander("Execution Timeline"):
                st.json(trace.get("trace_events", []))


def page_agent_history(client: CampusIQClient) -> None:
    render_page_header("Agent Execution History", "Audit trail of LangGraph agent runs, routing decisions, tools, and latency.")
    logs = _safe_get(client, "/api/v1/agents/executions", params={"limit": 50})
    if logs is None:
        return
    if not logs:
        st.info("No agent executions logged yet for your account.")
        return
    df = pd.DataFrame(
        [
            {
                "id": l["id"],
                "query": l["user_query"],
                "agent": l["selected_agent"],
                "status": l["status"],
                "duration_ms": l["duration_ms"],
                "created_at": l["created_at"],
            }
            for l in logs
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)
    sel_id = st.selectbox("Inspect Execution ID", [l["id"] for l in logs])
    chosen = next(l for l in logs if l["id"] == sel_id)
    st.json(chosen)


def page_knowledge_base(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Institutional Knowledge Base & RAG", "Upload placement policy PDF/DOCX documents and test grounded retrieval.")
    if user["role_name"] in {"Administrator", "Placement Officer", "Faculty"}:
        with st.form("upload_rag_doc"):
            up_file = st.file_uploader("Upload Policy / Guideline (PDF or DOCX)", type=["pdf", "docx"])
            category = st.selectbox("Category", ["Placement Policy", "Eligibility Criteria", "Recruitment Guidelines", "FAQ", "Placement Report"])
            if st.form_submit_button("Upload & Index Document", type="primary"):
                if up_file is None:
                    st.warning("Select a PDF or DOCX file first.")
                else:
                    try:
                        res = client.request(
                            "POST",
                            "/api/v1/rag/documents",
                            files={"file": (up_file.name, up_file.getvalue(), up_file.type or "application/octet-stream")},
                            data={"category": category},
                            timeout=60.0,
                        )
                        st.success(f"Indexed '{res['filename']}' ({res['chunk_count']} chunks).")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

    docs = _safe_get(client, "/api/v1/rag/documents")
    if docs:
        st.subheader("Indexed Institutional Documents")
        st.dataframe(pd.DataFrame(docs), use_container_width=True, hide_index=True)
    elif docs is not None:
        st.info("No institutional documents indexed yet.")

    st.subheader("Direct RAG Question Test")
    q = st.text_input("Ask a policy question")
    if st.button("Query Documents"):
        if q.strip():
            try:
                ans = client.request("POST", "/api/v1/rag/query", json_body={"question": q}, timeout=90.0)
                st.write(ans["answer"])
                if ans.get("sources"):
                    st.json(ans["sources"])
            except ApiClientError as exc:
                st.error(exc.detail)


def page_reports(client: CampusIQClient) -> None:
    render_page_header("Reports & Exports", "Generate and download CSV and PDF placement reports from live MySQL records.")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Placement Analytics Summary")
        if st.button("Prepare Placement CSV"):
            data = _safe_get(client, "/api/v1/reports/placement-summary", params={"fmt": "csv"}, raw_bytes=True)
            if data is not None:
                st.download_button("Download Placement CSV", data=data, file_name="campusiq_placement_report.csv", mime="text/csv")
        if st.button("Prepare Placement PDF"):
            data = _safe_get(client, "/api/v1/reports/placement-summary", params={"fmt": "pdf"}, raw_bytes=True)
            if data is not None:
                st.download_button("Download Placement PDF", data=data, file_name="campusiq_placement_report.pdf", mime="application/pdf")

    with c2:
        st.subheader("Student Directory Export")
        if st.button("Prepare Student Directory CSV"):
            data = _safe_get(client, "/api/v1/reports/students-export", params={"fmt": "csv"}, raw_bytes=True)
            if data is not None:
                st.download_button("Download Students CSV", data=data, file_name="campusiq_students_report.csv", mime="text/csv")
        if st.button("Prepare Student Directory PDF"):
            data = _safe_get(client, "/api/v1/reports/students-export", params={"fmt": "pdf"}, raw_bytes=True)
            if data is not None:
                st.download_button("Download Students PDF", data=data, file_name="campusiq_students_report.pdf", mime="application/pdf")


def page_settings_admin(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Settings & Administration", "Live component diagnostics, LLM status, and user RBAC administration.")
    try:
        health = client.health()
    except ApiClientError as exc:
        st.error(f"Health check failed ({exc.status_code}): {exc.detail}")
        return
    st.subheader("Component Diagnostics")
    for comp in health.get("components", []):
        detail = comp.get("detail") or ""
        st.markdown(f"{'✅' if comp['healthy'] else '⚠️'} **{comp['name']}**: `{comp['status']}` — `{detail}`" if detail else f"{'✅' if comp['healthy'] else '⚠️'} **{comp['name']}**: `{comp['status']}`")

    if st.button("Probe Hugging Face LLM Provider"):
        llm_status = _safe_get(client, "/api/v1/rag/llm-health", params={"probe_remote": True})
        if llm_status is not None:
            st.json(llm_status)

    if user["role_name"] == "Administrator":
        st.subheader("User Accounts & Roles")
        users = _safe_get(client, "/api/v1/auth/users")
        if users:
            st.dataframe(pd.DataFrame(users), use_container_width=True, hide_index=True)

            with st.expander("Update User Role / Active Status"):
                u_map = {f"#{u['id']} {u['email']} ({u['role_name']})": u for u in users}
                sel_u_lbl = st.selectbox("Select User", list(u_map.keys()), key="upd_user_role_sel")
                sel_u = u_map[sel_u_lbl]
                roles_list = ["Student", "Faculty", "Placement Officer", "Administrator"]
                r_idx = roles_list.index(sel_u["role_name"]) if sel_u["role_name"] in roles_list else 0
                with st.form("upd_user_role_form"):
                    new_role = st.selectbox("Role", roles_list, index=r_idx)
                    new_active = st.checkbox("Account Active", value=bool(sel_u["is_active"]))
                    if st.form_submit_button("Update User Role"):
                        try:
                            client.request(
                                "PATCH",
                                f"/api/v1/auth/users/{sel_u['id']}/role",
                                json_body={"role_name": new_role, "is_active": bool(new_active)},
                            )
                            st.success("User role updated.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)

        with st.expander("Create User"):
            with st.form("create_user_form"):
                u_email = st.text_input("Email")
                u_name = st.text_input("Full Name")
                u_pw = st.text_input("Initial Password (min 8 chars)", type="password")
                u_role = st.selectbox("Role", ["Student", "Faculty", "Placement Officer", "Administrator"])
                if st.form_submit_button("Create User", type="primary"):
                    try:
                        client.request(
                            "POST",
                            "/api/v1/auth/users",
                            json_body={"email": u_email, "full_name": u_name, "password": u_pw, "role_name": u_role},
                        )
                        st.success("User created.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)
