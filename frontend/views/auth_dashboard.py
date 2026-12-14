"""Pages 1, 2, and 14: Login, Main Dashboard, and Placement Analytics."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import ApiClientError, CampusIQClient
from frontend.theme import apply_plotly_theme, render_kpi_card, render_page_header



def page_login(client: CampusIQClient) -> None:
    render_page_header(
        "CampusIQ – AI Placement Analytics",
        "Create an account or sign in to access CampusIQ placement analytics and AI tools.",
        badge="Secure Portal",
    )

    col1, col2 = st.columns([1.2, 1])

    with col1:
        with st.container(border=True):
            mode = st.radio(
                "Account",
                ["Sign In", "Create Account"],
                horizontal=True,
                key="auth_mode",
            )

            if mode == "Sign In":
                st.subheader("Account Sign In")

                with st.form("login_form"):
                    email = st.text_input(
                        "Email Address",
                        placeholder="you@example.com",
                    )
                    password = st.text_input(
                        "Password",
                        type="password",
                    )
                    api_url = st.text_input(
                        "FastAPI Backend URL",
                        value=client.base_url,
                    )
                    submitted = st.form_submit_button(
                        "Sign In",
                        type="primary",
                        use_container_width=True,
                    )

                if submitted:
                    if not email.strip() or not password:
                        st.error("Please enter your email and password.")
                    elif not api_url.strip():
                        st.error("Please enter the backend URL.")
                    else:
                        st.session_state["api_base_url"] = (
                            api_url.strip().rstrip("/")
                        )
                        try:
                            auth_client = CampusIQClient(
                                base_url=st.session_state["api_base_url"],
                                token=None,
                            )
                            res = auth_client.login(
                                email=email.strip(),
                                password=password,
                            )
                            st.session_state["auth_token"] = res["access_token"]
                            st.session_state["current_user"] = res["user"]
                            st.success(
                                f"Welcome, {res['user']['full_name']}!"
                            )
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(
                                f"Sign-in failed ({exc.status_code}): {exc.detail}"
                            )

            else:
                st.subheader("Create Your Student Account")

                with st.form("register_form"):
                    full_name = st.text_input(
                        "Full Name",
                        placeholder="Enter your full name",
                    )
                    email = st.text_input(
                        "Email Address",
                        placeholder="you@example.com",
                    )
                    password = st.text_input(
                        "Create Password",
                        type="password",
                        help="Minimum 8 characters.",
                    )
                    confirm_password = st.text_input(
                        "Confirm Password",
                        type="password",
                    )
                    api_url = st.text_input(
                        "FastAPI Backend URL",
                        value=client.base_url,
                    )

                    submitted = st.form_submit_button(
                        "Create Account",
                        type="primary",
                        use_container_width=True,
                    )

                if submitted:
                    if not full_name.strip() or not email.strip():
                        st.error("Please fill in your name and email.")
                    elif len(full_name.strip()) < 2:
                        st.error("Name must contain at least 2 characters.")
                    elif len(password) < 8:
                        st.error("Password must contain at least 8 characters.")
                    elif password != confirm_password:
                        st.error("Passwords do not match.")
                    elif not api_url.strip():
                        st.error("Please enter the backend URL.")
                    else:
                        st.session_state["api_base_url"] = (
                            api_url.strip().rstrip("/")
                        )

                        auth_client = CampusIQClient(
                            base_url=st.session_state["api_base_url"],
                            token=None,
                        )

                        try:
                            auth_client.register(
                                full_name=full_name.strip(),
                                email=email.strip(),
                                password=password,
                            )

                            st.success(
                                "Account created successfully! Signing you in..."
                            )

                            res = auth_client.login(
                                email=email.strip(),
                                password=password,
                            )
                            st.session_state["auth_token"] = res["access_token"]
                            st.session_state["current_user"] = res["user"]
                            st.rerun()

                        except ApiClientError as exc:
                            st.error(
                                f"Registration/sign-in failed "
                                f"({exc.status_code}): {exc.detail}"
                            )

    with col2:
        with st.container(border=True):
            st.subheader("Live System Readiness")

            try:
                health = client.health()
                st.info(
                    f"API Status: **{health['status'].upper()}** "
                    f"({health['environment']})"
                )

                for comp in health.get("components", []):
                    icon = "✅" if comp["healthy"] else "⚠️"
                    detail = comp.get("detail") or ""

                    if detail:
                        st.markdown(
                            f"{icon} **{comp['name']}**: "
                            f"`{comp['status']}` — `{detail}`"
                        )
                    else:
                        st.markdown(
                            f"{icon} **{comp['name']}**: "
                            f"`{comp['status']}`"
                        )

            except ApiClientError as exc:
                st.warning(f"Backend unreachable: {exc.detail}")



def _render_analytics_filters(client: CampusIQClient, key_prefix: str) -> dict[str, Any]:
    branches = client.request("GET", "/api/v1/branches") or []
    companies_resp = client.request("GET", "/api/v1/companies", params={"page_size": 100}) or {"items": []}
    companies = companies_resp.get("items", [])

    c1, c2, c3, c4 = st.columns(4)
    branch_options = {"All Branches": None, **{f"{b['code']} — {b['name']}": b["id"] for b in branches}}
    sel_branch = c1.selectbox("Branch", list(branch_options.keys()), key=f"{key_prefix}_branch")

    grad_year_opt = c2.selectbox("Graduation Year", ["All Years", 2024, 2025, 2026, 2027], key=f"{key_prefix}_year")
    comp_options = {"All Companies": None, **{c["name"]: c["id"] for c in companies}}
    sel_comp = c3.selectbox("Company", list(comp_options.keys()), key=f"{key_prefix}_comp")

    status_opt = c4.selectbox(
        "Placement Status",
        ["All Statuses", "Unplaced", "Eligible", "Placed", "Opted Out", "Ineligible"],
        key=f"{key_prefix}_status",
    )

    return {
        "branch_id": branch_options[sel_branch],
        "graduation_year": None if grad_year_opt == "All Years" else int(grad_year_opt),
        "company_id": comp_options[sel_comp],
        "placement_status": None if status_opt == "All Statuses" else status_opt,
    }


def page_main_dashboard(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header(
        "Placement Command Dashboard",
        "Real-time institutional metrics calculated directly from MySQL placement records.",
        badge=f"Role: {user['role_name']}",
    )

    if user["role_name"] == "Student":
        st.info("Showing your personal placement summary. Use the sidebar to view your profile, applications, offers, and prediction tools.")
        sid = user.get("student_id")
        if not sid:
            st.warning("Your user account is not linked to a student profile yet. Contact your Placement Officer.")
            return
        student = client.request("GET", f"/api/v1/students/{sid}")
        apps = client.request("GET", "/api/v1/applications", params={"student_id": sid, "page_size": 50})
        offers = client.request("GET", "/api/v1/offers", params={"student_id": sid, "page_size": 50})
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Current CGPA", f"{student['current_cgpa']:.2f}", f"Backlogs: {student['active_backlogs']}")
        with k2:
            render_kpi_card("Status", student["placement_status"], f"Eligible: {'Yes' if student['is_eligible'] else 'No'}")
        with k3:
            render_kpi_card("Applications", apps["total"], "Active drive applications")
        with k4:
            render_kpi_card("Offers", offers["total"], "Recorded offer letters")
        return

    try:
        filters = _render_analytics_filters(client, "dash")
        data = client.request("GET", "/api/v1/analytics/overview", params=filters)
    except ApiClientError as exc:
        st.error(f"Could not load dashboard analytics: {exc.detail}")
        return

    if data.get("demo_records_present"):
        st.warning("Dataset Notice: Database contains synthetic records explicitly marked `[DEMO]` for demonstration.")

    if not data.get("has_sufficient_data"):
        st.info(data.get("empty_state_message") or "No student records available yet.")
        return

    kpis = data["kpis"]
    r1 = st.columns(4)
    with r1[0]:
        render_kpi_card("Total Students", kpis["total_students"], f"Eligible: {kpis['eligible_students']}")
    with r1[1]:
        render_kpi_card("Placed Students", kpis["placed_students"], f"Unplaced: {kpis['unplaced_students']}")
    with r1[2]:
        pct = f"{kpis['placement_percentage']}%" if kpis["placement_percentage"] is not None else "N/A"
        render_kpi_card("Placement Rate", pct, "Placed / Eligible students")
    with r1[3]:
        avg_s = f"{kpis['average_salary_lpa']} LPA" if kpis["average_salary_lpa"] is not None else "N/A"
        max_s = f"Highest: {kpis['highest_salary_lpa']} LPA" if kpis["highest_salary_lpa"] is not None else "No accepted salary offers"
        render_kpi_card("Average CTC", avg_s, max_s)

    c1, c2 = st.columns(2)
    with c1:
        bw = data.get("branch_wise", [])
        if bw:
            fig = px.bar(
                pd.DataFrame(bw),
                x="branch_code",
                y="placement_percentage",
                color="branch_code",
                text="placed",
                title="Branch-wise Placement Rate (%)",
                labels={"branch_code": "Branch", "placement_percentage": "Placement Rate (%)", "placed": "Placed"},
            )
            st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)
    with c2:
        cw = data.get("company_wise", [])
        if cw:
            df_cw = pd.DataFrame(cw).rename(
                columns={
                    "company_name": "Company",
                    "offers_made": "Offers Made",
                    "offers_accepted": "Offers Accepted",
                    "joined_count": "Joined",
                }
            )
            fig = px.bar(
                df_cw,
                x="Company",
                y=["Offers Made", "Offers Accepted", "Joined"],
                barmode="group",
                title="Company-wise Offers vs Joining",
                labels={"value": "Students", "variable": "Stage"},
            )
            st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)
        else:
            st.info("No placement offers recorded yet for company-wise visualization.")


def page_placement_analytics(client: CampusIQClient) -> None:
    render_page_header(
        "Placement Analytics Deep-Dive",
        "All 15 institutional KPIs and breakdowns computed strictly from MySQL records.",
        badge="Live SQL Analytics",
    )
    try:
        filters = _render_analytics_filters(client, "ana")
        data = client.request("GET", "/api/v1/analytics/overview", params=filters)
    except ApiClientError as exc:
        st.error(f"Analytics error: {exc.detail}")
        return

    if not data.get("has_sufficient_data"):
        st.info(data.get("empty_state_message") or "Insufficient records for analytics.")
        return

    kpis = data["kpis"]
    cols = st.columns(4)
    metrics = [
        ("Total Students", kpis["total_students"], ""),
        ("Eligible Students", kpis["eligible_students"], ""),
        ("Placed Students", kpis["placed_students"], ""),
        ("Unplaced Students", kpis["unplaced_students"], ""),
        ("Placement % (Eligible)", f"{kpis['placement_percentage']}%" if kpis["placement_percentage"] is not None else "N/A", ""),
        ("Average Salary (LPA)", kpis["average_salary_lpa"], f"Offers: {kpis['salary_offer_count']}"),
        ("Median Salary (LPA)", kpis["median_salary_lpa"], ""),
        ("Highest Salary (LPA)", kpis["highest_salary_lpa"], ""),
    ]
    for i, (lbl, val, sub) in enumerate(metrics):
        with cols[i % 4]:
            render_kpi_card(lbl, val, sub)

    with st.expander("Metric Definitions"):
        for k, v in data.get("definitions", {}).items():
            st.write(f"- **{k}**: {v}")

    tab1, tab2, tab3, tab4 = st.tabs(["Branch & Year Trends", "CGPA & Internships", "Skills Impact", "Companies & Drives"])
    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            if data["branch_wise"]:
                fig = px.bar(pd.DataFrame(data["branch_wise"]), x="branch_code", y=["placed", "total"], barmode="group", title="Branch-wise Placed vs Total")
                st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)
        with c2:
            if data["year_wise"]:
                fig = px.line(pd.DataFrame(data["year_wise"]), x="graduation_year", y="placement_percentage", markers=True, title="Year-wise Placement Rate (%)")
                st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)

    with tab2:
        c1, c2 = st.columns(2)
        with c1:
            if data["cgpa_vs_placement"]:
                fig = px.bar(pd.DataFrame(data["cgpa_vs_placement"]), x="cgpa_band", y="placement_percentage", title="CGPA Band vs Placement Rate (%)")
                st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)
        with c2:
            if data["internship_vs_placement"]:
                fig = px.bar(pd.DataFrame(data["internship_vs_placement"]), x="bucket", y="placement_percentage", title="Internship Count vs Placement Rate (%)")
                st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)

    with tab3:
        if data["skills_vs_placement"]:
            df_sk = pd.DataFrame(data["skills_vs_placement"])
            fig = px.bar(df_sk, x="skill_name", y="placement_percentage", hover_data=["total_students", "placed_students"], title="Top Skills vs Placement Rate (%)")
            st.plotly_chart(apply_plotly_theme(fig), use_container_width=True)
            st.dataframe(df_sk, use_container_width=True, hide_index=True)
        else:
            st.info("No student skill records available yet.")

    with tab4:
        if data["company_wise"]:
            st.subheader("Company-wise Placement Statistics")
            st.dataframe(pd.DataFrame(data["company_wise"]), use_container_width=True, hide_index=True)
        if data["drive_outcomes"]:
            st.subheader("Recruitment Drive Funnel Outcomes")
            st.dataframe(pd.DataFrame(data["drive_outcomes"]), use_container_width=True, hide_index=True)
