"""Pages 3, 4, 5, 6, and 7: Student Management, Profiles, Academics, Skills/Certs, Internships/Projects."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, CampusIQClient
from frontend.theme import render_kpi_card, render_page_header


def _safe_get(client: CampusIQClient, path: str, params: dict[str, Any] | None = None) -> Any | None:
    try:
        return client.request("GET", path, params=params)
    except ApiClientError as exc:
        st.error(f"Request failed ({exc.status_code}): {exc.detail}")
        return None


def _select_student(client: CampusIQClient, user: dict[str, Any], key: str) -> dict[str, Any] | None:
    if user["role_name"] == "Student":
        sid = user.get("student_id")
        if not sid:
            st.warning("No student profile linked to your account.")
            return None
        return _safe_get(client, f"/api/v1/students/{sid}")

    res = _safe_get(client, "/api/v1/students", params={"page_size": 100})
    if res is None:
        return None
    items = res.get("items", [])
    if not items:
        st.info("No student records exist yet. Add a student on the Student Management page.")
        return None
    mapping = {f"{s['registration_number']} — {s['full_name']} ({s['branch_code']})": s for s in items}
    choice = st.selectbox("Select Student", list(mapping.keys()), key=key)
    return mapping[choice]


def page_student_management(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Student Management", "Create, filter, update, and manage student directory and branches.", badge="Directory")

    branches = _safe_get(client, "/api/v1/branches")
    if branches is None:
        return
    can_write = user["role_name"] in {"Administrator", "Placement Officer"}
    can_update = user["role_name"] in {"Administrator", "Placement Officer", "Faculty"}

    if can_write:
        with st.expander("Add Branch"):
            with st.form("add_branch_form"):
                c1, c2, c3 = st.columns(3)
                b_code = c1.text_input("Branch Code", placeholder="CSE")
                b_name = c2.text_input("Branch Name", placeholder="Computer Science & Engineering")
                b_deg = c3.text_input("Degree", value="B.Tech")
                if st.form_submit_button("Create Branch"):
                    try:
                        client.request("POST", "/api/v1/branches", json_body={"code": b_code, "name": b_name, "degree": b_deg})
                        st.success("Branch created.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

        with st.expander("Register New Student"):
            if not branches:
                st.warning("Create a branch first before adding students.")
            else:
                with st.form("add_student_form"):
                    c1, c2, c3 = st.columns(3)
                    branch_map = {f"{b['code']} — {b['name']}": b["id"] for b in branches}
                    b_choice = c1.selectbox("Branch", list(branch_map.keys()))
                    reg = c2.text_input("Registration Number")
                    full_name = c3.text_input("Full Name")
                    c4, c5, c6 = st.columns(3)
                    email = c4.text_input("Email")
                    grad_yr = c5.number_input("Graduation Year", 2020, 2035, 2026)
                    cgpa = c6.number_input("Current CGPA", 0.0, 10.0, 8.0, 0.05)
                    c7, c8, c9 = st.columns(3)
                    sem = c7.number_input("Semester", 1, 12, 8)
                    backlogs = c8.number_input("Active Backlogs", 0, 20, 0)
                    pstat = c9.selectbox("Placement Status", ["Unplaced", "Eligible", "Placed", "Opted Out", "Ineligible"])
                    is_demo = st.checkbox("Mark as Synthetic Demo Record", value=False)
                    if st.form_submit_button("Save Student", type="primary"):
                        try:
                            client.request(
                                "POST",
                                "/api/v1/students",
                                json_body={
                                    "branch_id": branch_map[b_choice],
                                    "registration_number": reg,
                                    "full_name": full_name,
                                    "email": email,
                                    "graduation_year": int(grad_yr),
                                    "current_semester": int(sem),
                                    "current_cgpa": float(cgpa),
                                    "active_backlogs": int(backlogs),
                                    "placement_status": pstat,
                                    "is_eligible": backlogs == 0 and pstat != "Opted Out",
                                    "is_demo": is_demo,
                                },
                            )
                            st.success("Student saved successfully.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)

    q = st.text_input("Filter by name, registration number, or email")
    resp = _safe_get(client, "/api/v1/students", params={"q": q, "page_size": 50})
    if resp is None:
        return
    items = resp.get("items", [])
    if items:
        st.dataframe(
            pd.DataFrame(items)[
                [
                    "id",
                    "registration_number",
                    "full_name",
                    "branch_code",
                    "graduation_year",
                    "current_cgpa",
                    "active_backlogs",
                    "placement_status",
                    "is_demo",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
        if can_update:
            with st.expander("Update Existing Student"):
                st_map = {f"{s['registration_number']} — {s['full_name']}": s for s in items}
                sel_label = st.selectbox("Select Student to Update", list(st_map.keys()), key="upd_student_sel")
                sel_st = st_map[sel_label]
                statuses = ["Unplaced", "Eligible", "Placed", "Opted Out", "Ineligible"]
                st_idx = statuses.index(sel_st["placement_status"]) if sel_st["placement_status"] in statuses else 0
                with st.form("update_student_form"):
                    u1, u2, u3, u4 = st.columns(4)
                    u_cgpa = u1.number_input("CGPA", 0.0, 10.0, float(sel_st["current_cgpa"]), 0.05)
                    u_sem = u2.number_input("Semester", 1, 12, int(sel_st["current_semester"]))
                    u_bl = u3.number_input("Active Backlogs", 0, 20, int(sel_st["active_backlogs"]))
                    u_stat = u4.selectbox("Placement Status", statuses, index=st_idx)
                    u_elig = st.checkbox("Eligible for Placement Drives", value=bool(sel_st["is_eligible"]))
                    if st.form_submit_button("Update Student", type="primary"):
                        try:
                            client.request(
                                "PATCH",
                                f"/api/v1/students/{sel_st['id']}",
                                json_body={
                                    "current_cgpa": float(u_cgpa),
                                    "current_semester": int(u_sem),
                                    "active_backlogs": int(u_bl),
                                    "placement_status": u_stat,
                                    "is_eligible": bool(u_elig),
                                },
                            )
                            st.success("Student updated successfully.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)
    else:
        st.info("No students found.")


def page_student_profiles(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Student Profiles", "Complete 360-degree view of academics, skills, projects, internships, and certifications.")
    student = _select_student(client, user, "prof_student")
    if not student:
        return
    sid = student["id"]
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("CGPA", f"{student['current_cgpa']:.2f}", f"Semester {student['current_semester']}")
    with c2:
        render_kpi_card("Branch", student.get("branch_code") or "N/A", student.get("branch_name") or "")
    with c3:
        render_kpi_card("Graduation", student["graduation_year"], f"Backlogs: {student['active_backlogs']}")
    with c4:
        render_kpi_card("Status", student["placement_status"], f"Eligible: {'Yes' if student['is_eligible'] else 'No'}")
    if student.get("is_demo"):
        st.warning("Labeled Synthetic Demo Profile")

    st.write(f"**Email:** {student['email']} | **Backlogs:** {student['active_backlogs']} | **Eligible:** {student['is_eligible']}")
    if student.get("bio"):
        st.write(f"**Bio:** {student['bio']}")

    t1, t2, t3, t4, t5 = st.tabs(["Academics", "Skills", "Projects", "Internships", "Certifications"])
    tab_specs = [
        (t1, f"/api/v1/students/{sid}/academics", "No academic records recorded yet."),
        (t2, f"/api/v1/students/{sid}/skills", "No skills assigned yet."),
        (t3, f"/api/v1/students/{sid}/projects", "No projects recorded yet."),
        (t4, f"/api/v1/students/{sid}/internships", "No internships recorded yet."),
        (t5, f"/api/v1/students/{sid}/certifications", "No certifications recorded yet."),
    ]
    for tab, endpoint, empty_msg in tab_specs:
        with tab:
            rows = _safe_get(client, endpoint)
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            elif rows is not None:
                st.info(empty_msg)


def page_academic_records(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Academic Records", "Track semester-wise SGPA, cumulative CGPA, credits, and backlogs.")
    student = _select_student(client, user, "acad_student")
    if not student:
        return
    sid = student["id"]

    if user["role_name"] in {"Administrator", "Placement Officer", "Faculty"}:
        with st.form("add_acad_form"):
            c1, c2, c3, c4 = st.columns(4)
            sem = c1.number_input("Semester", 1, 12, 1)
            sgpa = c2.number_input("SGPA", 0.0, 10.0, 8.0, 0.05)
            cgpa = c3.number_input("CGPA", 0.0, 10.0, 8.0, 0.05)
            backlogs = c4.number_input("Backlogs", 0, 20, 0)
            ayear = st.text_input("Academic Year", value="2025-26")
            if st.form_submit_button("Add Semester Record", type="primary"):
                try:
                    client.request(
                        "POST",
                        f"/api/v1/students/{sid}/academics",
                        json_body={
                            "semester": int(sem),
                            "sgpa": float(sgpa),
                            "cgpa": float(cgpa),
                            "backlogs": int(backlogs),
                            "academic_year": ayear,
                        },
                    )
                    st.success("Academic record added.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)

    records = _safe_get(client, f"/api/v1/students/{sid}/academics")
    if records:
        st.dataframe(pd.DataFrame(records), use_container_width=True, hide_index=True)
    elif records is not None:
        st.info("No semester records added for this student yet.")


def page_skills_certifications(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Skills & Certifications", "Manage technical skills, proficiency levels, and verified certifications.")
    student = _select_student(client, user, "skill_student")
    if not student:
        return
    sid = student["id"]

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Assign Skill")
        with st.form("assign_skill_form"):
            sname = st.text_input("Skill Name", placeholder="Python")
            scat = st.text_input("Category", placeholder="Programming")
            prof = st.selectbox("Proficiency", ["Beginner", "Intermediate", "Advanced", "Expert"])
            yrs = st.number_input("Years Experience", 0.0, 15.0, 1.0, 0.5)
            if st.form_submit_button("Save Skill", type="primary"):
                try:
                    client.request(
                        "POST",
                        f"/api/v1/students/{sid}/skills",
                        json_body={
                            "skill_name": sname,
                            "category": scat or None,
                            "proficiency_level": prof,
                            "years_experience": float(yrs),
                        },
                    )
                    st.success("Skill assigned.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)
        skills_rows = _safe_get(client, f"/api/v1/students/{sid}/skills")
        if skills_rows:
            st.dataframe(pd.DataFrame(skills_rows), use_container_width=True, hide_index=True)
        elif skills_rows is not None:
            st.info("No skills assigned yet.")

    with c2:
        st.subheader("Add Certification")
        with st.form("add_cert_form"):
            title = st.text_input("Certification Title")
            issuer = st.text_input("Issuing Organization")
            cred = st.text_input("Credential ID (optional)")
            area = st.text_input("Skill Area", placeholder="Cloud / AI / Data")
            if st.form_submit_button("Save Certification", type="primary"):
                try:
                    client.request(
                        "POST",
                        f"/api/v1/students/{sid}/certifications",
                        json_body={
                            "title": title,
                            "issuing_organization": issuer,
                            "credential_id": cred or None,
                            "skill_area": area or None,
                        },
                    )
                    st.success("Certification added.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)
        cert_rows = _safe_get(client, f"/api/v1/students/{sid}/certifications")
        if cert_rows:
            st.dataframe(pd.DataFrame(cert_rows), use_container_width=True, hide_index=True)
        elif cert_rows is not None:
            st.info("No certifications added yet.")


def page_internships_projects(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Internships & Projects", "Record industry internships and academic/capstone projects.")
    student = _select_student(client, user, "int_proj_student")
    if not student:
        return
    sid = student["id"]

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Add Internship")
        with st.form("add_intern_form"):
            comp = st.text_input("Company Name")
            role = st.text_input("Role Title")
            dom = st.text_input("Domain", placeholder="Data Analytics")
            dur = st.number_input("Duration (months)", 0.5, 24.0, 3.0, 0.5)
            desc = st.text_area("Description")
            if st.form_submit_button("Save Internship", type="primary"):
                try:
                    client.request(
                        "POST",
                        f"/api/v1/students/{sid}/internships",
                        json_body={
                            "company_name": comp,
                            "role_title": role,
                            "domain": dom or None,
                            "duration_months": float(dur),
                            "description": desc or None,
                        },
                    )
                    st.success("Internship added.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)
        intern_rows = _safe_get(client, f"/api/v1/students/{sid}/internships")
        if intern_rows:
            st.dataframe(pd.DataFrame(intern_rows), use_container_width=True, hide_index=True)
        elif intern_rows is not None:
            st.info("No internships recorded yet.")

    with c2:
        st.subheader("Add Project")
        with st.form("add_proj_form"):
            ptitle = st.text_input("Project Title")
            pdom = st.text_input("Domain", placeholder="Machine Learning")
            stack = st.text_input("Tech Stack", placeholder="Python, FastAPI, FAISS")
            pdesc = st.text_area("Project Summary")
            if st.form_submit_button("Save Project", type="primary"):
                try:
                    client.request(
                        "POST",
                        f"/api/v1/students/{sid}/projects",
                        json_body={
                            "title": ptitle,
                            "domain": pdom or None,
                            "tech_stack": stack or None,
                            "description": pdesc or None,
                        },
                    )
                    st.success("Project added.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)
        proj_rows = _safe_get(client, f"/api/v1/students/{sid}/projects")
        if proj_rows:
            st.dataframe(pd.DataFrame(proj_rows), use_container_width=True, hide_index=True)
        elif proj_rows is not None:
            st.info("No projects recorded yet.")
