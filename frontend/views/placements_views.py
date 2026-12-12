"""Pages 8, 9, 10, 11, and 12: Companies, Drives, Applications, Interviews, and Offers."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, CampusIQClient
from frontend.theme import render_page_header


def _safe_get(client: CampusIQClient, path: str, params: dict[str, Any] | None = None) -> Any | None:
    try:
        return client.request("GET", path, params=params)
    except ApiClientError as exc:
        st.error(f"Request failed ({exc.status_code}): {exc.detail}")
        return None


def page_companies(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Companies", "Manage recruiting partners and employer metadata.")
    if user["role_name"] in {"Administrator", "Placement Officer"}:
        with st.expander("Register Recruiting Company"):
            with st.form("add_company_form"):
                c1, c2, c3 = st.columns(3)
                cname = c1.text_input("Company Name")
                ind = c2.text_input("Industry", placeholder="Software / FinTech")
                tier = c3.selectbox("Tier", ["Dream", "Tier 1", "Tier 2", "Core", "Startup"])
                loc = st.text_input("Headquarters / Location")
                web = st.text_input("Website")
                desc = st.text_area("Description")
                is_demo = st.checkbox("Mark as Synthetic Demo Record", value=False)
                if st.form_submit_button("Save Company", type="primary"):
                    try:
                        client.request(
                            "POST",
                            "/api/v1/companies",
                            json_body={
                                "name": cname,
                                "industry": ind or None,
                                "tier": tier,
                                "location": loc or None,
                                "website": web or None,
                                "description": desc or None,
                                "is_demo": is_demo,
                            },
                        )
                        st.success("Company saved.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

    q = st.text_input("Search companies")
    res = _safe_get(client, "/api/v1/companies", params={"q": q, "page_size": 100})
    if res is None:
        return
    items = res.get("items", [])
    if items:
        st.dataframe(pd.DataFrame(items)[["id", "name", "industry", "tier", "location", "is_demo"]], use_container_width=True, hide_index=True)
        if user["role_name"] in {"Administrator", "Placement Officer"}:
            with st.expander("Update Company"):
                comp_map = {c["name"]: c for c in items}
                sel_c = st.selectbox("Select Company", list(comp_map.keys()), key="upd_comp_sel")
                c_obj = comp_map[sel_c]
                tiers = ["Dream", "Tier 1", "Tier 2", "Core", "Startup"]
                t_idx = tiers.index(c_obj["tier"]) if c_obj.get("tier") in tiers else 0
                with st.form("upd_company_form"):
                    u1, u2, u3 = st.columns(3)
                    u_ind = u1.text_input("Industry", value=c_obj.get("industry") or "")
                    u_tier = u2.selectbox("Tier", tiers, index=t_idx)
                    u_loc = u3.text_input("Location", value=c_obj.get("location") or "")
                    if st.form_submit_button("Update Company", type="primary"):
                        try:
                            client.request(
                                "PATCH",
                                f"/api/v1/companies/{c_obj['id']}",
                                json_body={"industry": u_ind or None, "tier": u_tier, "location": u_loc or None},
                            )
                            st.success("Company updated.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)
    else:
        st.info("No companies registered yet.")


def page_placement_drives(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Placement Drives", "Configure campus recruitment drives and eligibility thresholds.")
    companies = client.request("GET", "/api/v1/companies", params={"page_size": 100}).get("items", [])

    if user["role_name"] in {"Administrator", "Placement Officer"}:
        with st.expander("Create Placement Drive"):
            if not companies:
                st.warning("Create a company first.")
            else:
                with st.form("add_drive_form"):
                    comp_map = {c["name"]: c["id"] for c in companies}
                    c1, c2, c3 = st.columns(3)
                    comp_sel = c1.selectbox("Company", list(comp_map.keys()))
                    title = c2.text_input("Drive Title", placeholder="SDE Campus Drive 2026")
                    role = c3.text_input("Job Role", placeholder="Software Engineer")
                    c4, c5, c6 = st.columns(3)
                    ayear = c4.text_input("Academic Year", value="2025-26")
                    min_cgpa = c5.number_input("Minimum CGPA", 0.0, 10.0, 7.0, 0.1)
                    max_bl = c6.number_input("Max Active Backlogs", 0, 10, 0)
                    c7, c8, c9 = st.columns(3)
                    branches = c7.text_input("Eligible Branches (comma codes)", placeholder="CSE,AIML,DS")
                    pmin = c8.number_input("Package Min (LPA)", 0.0, 200.0, 8.0, 0.5)
                    pmax = c9.number_input("Package Max (LPA)", 0.0, 200.0, 12.0, 0.5)
                    status_opt = st.selectbox("Drive Status", ["Open", "Planned", "In Progress", "Closed", "Completed"])
                    is_demo = st.checkbox("Mark as Synthetic Demo Record", value=False)
                    if st.form_submit_button("Create Drive", type="primary"):
                        try:
                            client.request(
                                "POST",
                                "/api/v1/drives",
                                json_body={
                                    "company_id": comp_map[comp_sel],
                                    "drive_title": title,
                                    "job_role": role,
                                    "academic_year": ayear,
                                    "min_cgpa": float(min_cgpa),
                                    "max_backlogs": int(max_bl),
                                    "eligible_branches": branches or None,
                                    "package_lpa_min": float(pmin),
                                    "package_lpa_max": float(pmax),
                                    "status": status_opt,
                                    "is_demo": is_demo,
                                },
                            )
                            st.success("Placement drive created.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)

    drives_resp = _safe_get(client, "/api/v1/drives", params={"page_size": 100})
    if drives_resp is None:
        return
    drives = drives_resp.get("items", [])
    if drives:
        st.dataframe(
            pd.DataFrame(drives)[
                ["id", "company_name", "drive_title", "job_role", "min_cgpa", "max_backlogs", "eligible_branches", "package_lpa_max", "status"]
            ],
            use_container_width=True,
            hide_index=True,
        )
        if user["role_name"] in {"Administrator", "Placement Officer"}:
            with st.expander("Update Placement Drive"):
                dr_map = {f"#{d['id']} {d['company_name']} — {d['drive_title']}": d for d in drives}
                sel_d = st.selectbox("Select Drive", list(dr_map.keys()), key="upd_drive_sel")
                d_obj = dr_map[sel_d]
                d_statuses = ["Open", "Planned", "In Progress", "Closed", "Completed"]
                ds_idx = d_statuses.index(d_obj["status"]) if d_obj["status"] in d_statuses else 0
                with st.form("upd_drive_form"):
                    u1, u2, u3 = st.columns(3)
                    u_cgpa = u1.number_input("Minimum CGPA", 0.0, 10.0, float(d_obj["min_cgpa"]), 0.1)
                    u_bl = u2.number_input("Max Active Backlogs", 0, 10, int(d_obj["max_backlogs"]))
                    u_stat = u3.selectbox("Drive Status", d_statuses, index=ds_idx)
                    u_br = st.text_input("Eligible Branches", value=d_obj.get("eligible_branches") or "")
                    if st.form_submit_button("Update Drive", type="primary"):
                        try:
                            client.request(
                                "PATCH",
                                f"/api/v1/drives/{d_obj['id']}",
                                json_body={
                                    "min_cgpa": float(u_cgpa),
                                    "max_backlogs": int(u_bl),
                                    "status": u_stat,
                                    "eligible_branches": u_br or None,
                                },
                            )
                            st.success("Drive updated.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)
    else:
        st.info("No placement drives available yet.")


def page_applications(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Application Management", "Register eligible applications and manage recruitment funnel stages.")
    drives_resp = _safe_get(client, "/api/v1/drives", params={"page_size": 100})
    students_resp = _safe_get(client, "/api/v1/students", params={"page_size": 100})
    if drives_resp is None or students_resp is None:
        return
    drives = drives_resp.get("items", [])
    students = students_resp.get("items", [])

    if user["role_name"] in {"Administrator", "Placement Officer", "Student"} and drives and students:
        with st.expander("Register Application"):
            with st.form("add_app_form"):
                st_map = {f"{s['registration_number']} — {s['full_name']} (CGPA {s['current_cgpa']})": s["id"] for s in students}
                dr_map = {f"{d['company_name']} — {d['drive_title']} (Min CGPA {d['min_cgpa']})": d["id"] for d in drives}
                s_sel = st.selectbox("Student", list(st_map.keys()))
                d_sel = st.selectbox("Placement Drive", list(dr_map.keys()))
                enforce = st.checkbox("Enforce Drive Eligibility Criteria", value=True)
                remarks = st.text_input("Remarks (optional)")
                if st.form_submit_button("Submit Application", type="primary"):
                    try:
                        client.request(
                            "POST",
                            "/api/v1/applications",
                            params={"enforce_eligibility": enforce},
                            json_body={"student_id": st_map[s_sel], "drive_id": dr_map[d_sel], "remarks": remarks or None},
                        )
                        st.success("Application registered.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

    apps_resp = _safe_get(client, "/api/v1/applications", params={"page_size": 100})
    if apps_resp is None:
        return
    apps = apps_resp.get("items", [])
    if apps:
        st.dataframe(
            pd.DataFrame(apps)[["id", "registration_number", "student_name", "company_name", "drive_title", "job_role", "status", "applied_at"]],
            use_container_width=True,
            hide_index=True,
        )
        if user["role_name"] in {"Administrator", "Placement Officer"}:
            with st.form("update_app_status_form"):
                app_map = {f"#{a['id']} {a['student_name']} @ {a['company_name']} ({a['status']})": a["id"] for a in apps}
                a_sel = st.selectbox("Select Application to Update", list(app_map.keys()))
                new_status = st.selectbox(
                    "New Lifecycle Status",
                    ["Applied", "Shortlisted", "Interviewing", "Selected", "Offer received", "Offer accepted", "Offer rejected", "Joined"],
                )
                if st.form_submit_button("Update Status"):
                    try:
                        client.request("PATCH", f"/api/v1/applications/{app_map[a_sel]}/status", json_body={"status": new_status})
                        st.success("Application status updated.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)
    else:
        st.info("No applications recorded yet.")


def page_interview_tracking(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Interview Tracking", "Schedule interview rounds and record scores and interviewer feedback.")
    apps_resp = _safe_get(client, "/api/v1/applications", params={"page_size": 100})
    if apps_resp is None:
        return
    apps = apps_resp.get("items", [])
    if not apps:
        st.info("No applications available for interview tracking.")
        return

    app_map = {f"#{a['id']} {a['student_name']} — {a['company_name']} ({a['status']})": a["id"] for a in apps}
    sel_app = st.selectbox("Select Application", list(app_map.keys()))
    app_id = app_map[sel_app]

    if user["role_name"] in {"Administrator", "Placement Officer"}:
        with st.expander("Add Interview Round"):
            with st.form("add_round_form"):
                c1, c2, c3 = st.columns(3)
                rnum = c1.number_input("Round Number", 1, 15, 1)
                rname = c2.text_input("Round Name", placeholder="Technical Round 1")
                rtype = c3.text_input("Round Type", placeholder="Technical / Coding / HR")
                c4, c5 = st.columns(2)
                rstat = c4.selectbox("Outcome", ["Scheduled", "Passed", "Failed", "Pending", "Absent"])
                score = c5.number_input("Score (0-100)", 0.0, 100.0, 80.0, 1.0)
                feedback = st.text_area("Interviewer Feedback")
                if st.form_submit_button("Save Interview Round", type="primary"):
                    try:
                        client.request(
                            "POST",
                            f"/api/v1/applications/{app_id}/interviews",
                            json_body={
                                "round_number": int(rnum),
                                "round_name": rname,
                                "round_type": rtype or None,
                                "status": rstat,
                                "score": float(score),
                                "feedback": feedback or None,
                            },
                        )
                        st.success("Interview round saved.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

    rounds = _safe_get(client, f"/api/v1/applications/{app_id}/interviews")
    if rounds:
        st.dataframe(pd.DataFrame(rounds), use_container_width=True, hide_index=True)
        if user["role_name"] in {"Administrator", "Placement Officer"}:
            with st.expander("Update Interview Round"):
                rmap = {f"Round {r['round_number']}: {r['round_name']} ({r['status']})": r for r in rounds}
                sel_r = st.selectbox("Select Round", list(rmap.keys()), key="upd_round_sel")
                r_obj = rmap[sel_r]
                r_statuses = ["Scheduled", "Passed", "Failed", "Pending", "Absent"]
                rs_idx = r_statuses.index(r_obj["status"]) if r_obj["status"] in r_statuses else 0
                with st.form("upd_round_form"):
                    u1, u2 = st.columns(2)
                    u_stat = u1.selectbox("Outcome", r_statuses, index=rs_idx)
                    u_score = u2.number_input("Score (0-100)", 0.0, 100.0, float(r_obj.get("score") or 75.0), 1.0)
                    u_fb = st.text_area("Feedback", value=r_obj.get("feedback") or "")
                    if st.form_submit_button("Update Round", type="primary"):
                        try:
                            client.request(
                                "PATCH",
                                f"/api/v1/interviews/{r_obj['id']}",
                                json_body={"status": u_stat, "score": float(u_score), "feedback": u_fb or None},
                            )
                            st.success("Interview round updated.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.detail)
    elif rounds is not None:
        st.info("No interview rounds recorded for this application yet.")


def page_placement_offers(client: CampusIQClient, user: dict[str, Any]) -> None:
    render_page_header("Placement Offers & Joining Status", "Track offer letters, acceptance/rejection decisions, and joining confirmation.")
    apps_resp = _safe_get(client, "/api/v1/applications", params={"page_size": 100})
    if apps_resp is None:
        return
    apps = apps_resp.get("items", [])

    if user["role_name"] in {"Administrator", "Placement Officer"} and apps:
        with st.expander("Issue / Record Placement Offer"):
            with st.form("add_offer_form"):
                app_map = {f"#{a['id']} {a['student_name']} @ {a['company_name']}": a["id"] for a in apps}
                a_sel = st.selectbox("Application", list(app_map.keys()))
                c1, c2, c3 = st.columns(3)
                role = c1.text_input("Offered Role", value="Software Engineer")
                ctc = c2.number_input("CTC (LPA)", 1.0, 200.0, 10.0, 0.5)
                loc = c3.text_input("Joining Location", value="Bengaluru")
                c4, c5 = st.columns(2)
                o_stat = c4.selectbox("Offer Status", ["Offer received", "Offer accepted", "Offer rejected", "Joined"])
                j_stat = c5.selectbox("Joining Status", ["Pending", "Confirmed", "Joined", "Deferred", "No-Show"])
                if st.form_submit_button("Record Offer", type="primary"):
                    try:
                        client.request(
                            "POST",
                            "/api/v1/offers",
                            json_body={
                                "application_id": app_map[a_sel],
                                "offered_role": role,
                                "ctc_lpa": float(ctc),
                                "joining_location": loc or None,
                                "offer_status": o_stat,
                                "joining_status": j_stat,
                            },
                        )
                        st.success("Placement offer recorded.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.detail)

    offers_resp = _safe_get(client, "/api/v1/offers", params={"page_size": 100})
    if offers_resp is None:
        return
    offers = offers_resp.get("items", [])
    if offers:
        st.dataframe(
            pd.DataFrame(offers)[["id", "student_name", "company_name", "offered_role", "ctc_lpa", "offer_status", "joining_status"]],
            use_container_width=True,
            hide_index=True,
        )
        with st.form("update_offer_form"):
            off_map = {f"Offer #{o['id']} — {o['student_name']} @ {o['company_name']} ({o['offer_status']})": o["id"] for o in offers}
            o_sel = st.selectbox("Select Offer to Update", list(off_map.keys()))
            if user["role_name"] == "Student":
                new_o = st.selectbox("Your Offer Decision", ["Offer accepted", "Offer rejected"])
                body: dict[str, Any] = {"offer_status": new_o}
            else:
                c1, c2 = st.columns(2)
                new_o = c1.selectbox("Offer Status", ["Offer received", "Offer accepted", "Offer rejected", "Joined"])
                new_j = c2.selectbox("Joining Status", ["Pending", "Confirmed", "Joined", "Deferred", "No-Show"])
                body = {"offer_status": new_o, "joining_status": new_j}
            if st.form_submit_button("Update Offer & Joining Status"):
                try:
                    client.request("PATCH", f"/api/v1/offers/{off_map[o_sel]}", json_body=body)
                    st.success("Offer updated.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.detail)
    else:
        st.info("No placement offers recorded yet.")
