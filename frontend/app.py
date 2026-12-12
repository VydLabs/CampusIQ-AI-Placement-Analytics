"""CampusIQ – AI Placement Analytics Streamlit entrypoint."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from frontend.api_client import CampusIQClient  # noqa: E402
from frontend.theme import inject_theme_css  # noqa: E402
from frontend.views.auth_dashboard import (  # noqa: E402
    page_login,
    page_main_dashboard,
    page_placement_analytics,
)
from frontend.views.intelligence_views import (  # noqa: E402
    page_agent_history,
    page_ai_assistant,
    page_knowledge_base,
    page_placement_prediction,
    page_reports,
    page_settings_admin,
    page_student_search,
)
from frontend.views.placements_views import (  # noqa: E402
    page_applications,
    page_companies,
    page_interview_tracking,
    page_placement_drives,
    page_placement_offers,
)
from frontend.views.students_views import (  # noqa: E402
    page_academic_records,
    page_internships_projects,
    page_skills_certifications,
    page_student_management,
    page_student_profiles,
)

st.set_page_config(
    page_title="CampusIQ – AI Placement Analytics",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_theme_css()

ALL_PAGES_BY_ROLE: dict[str, list[str]] = {
    "Administrator": [
        "Main Dashboard",
        "Student Management",
        "Student Profiles",
        "Academic Records",
        "Skills & Certifications",
        "Internships & Projects",
        "Companies",
        "Placement Drives",
        "Application Management",
        "Interview Tracking",
        "Placement Offers",
        "Student Search Engine",
        "Placement Analytics",
        "Placement Prediction",
        "AI Assistant",
        "Agent Execution History",
        "Knowledge Base / Upload",
        "Reports",
        "Settings & Administration",
    ],
    "Placement Officer": [
        "Main Dashboard",
        "Student Management",
        "Student Profiles",
        "Academic Records",
        "Skills & Certifications",
        "Internships & Projects",
        "Companies",
        "Placement Drives",
        "Application Management",
        "Interview Tracking",
        "Placement Offers",
        "Student Search Engine",
        "Placement Analytics",
        "Placement Prediction",
        "AI Assistant",
        "Agent Execution History",
        "Knowledge Base / Upload",
        "Reports",
        "Settings & Administration",
    ],
    "Faculty": [
        "Main Dashboard",
        "Student Management",
        "Student Profiles",
        "Academic Records",
        "Skills & Certifications",
        "Internships & Projects",
        "Companies",
        "Placement Drives",
        "Student Search Engine",
        "Placement Analytics",
        "Placement Prediction",
        "AI Assistant",
        "Agent Execution History",
        "Knowledge Base / Upload",
        "Reports",
    ],
    "Student": [
        "Main Dashboard",
        "Student Profiles",
        "Academic Records",
        "Skills & Certifications",
        "Internships & Projects",
        "Companies",
        "Placement Drives",
        "Application Management",
        "Interview Tracking",
        "Placement Offers",
        "Placement Prediction",
        "AI Assistant",
        "Agent Execution History",
        "Knowledge Base / Upload",
    ],
}


def main() -> None:
    client = CampusIQClient()
    user = st.session_state.get("current_user")

    if not user or not st.session_state.get("auth_token"):
        with st.sidebar:
            st.markdown("## 🎓 CampusIQ")
            st.caption("AI Placement Analytics")
            st.radio("Navigation", ["Login"], label_visibility="collapsed")
        page_login(client)
        return

    role = user.get("role_name", "Student")
    allowed_pages = ALL_PAGES_BY_ROLE.get(role, ALL_PAGES_BY_ROLE["Student"])

    with st.sidebar:
        st.markdown("## 🎓 CampusIQ")
        st.write(f"**{user['full_name']}**")
        st.caption(f"Role: {role}")
        selected = st.radio("Navigation", allowed_pages, label_visibility="collapsed")
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            st.session_state.pop("auth_token", None)
            st.session_state.pop("current_user", None)
            st.session_state.pop("assistant_thread_id", None)
            st.session_state.pop("assistant_messages", None)
            st.rerun()

    if selected == "Main Dashboard":
        page_main_dashboard(client, user)
    elif selected == "Student Management":
        page_student_management(client, user)
    elif selected == "Student Profiles":
        page_student_profiles(client, user)
    elif selected == "Academic Records":
        page_academic_records(client, user)
    elif selected == "Skills & Certifications":
        page_skills_certifications(client, user)
    elif selected == "Internships & Projects":
        page_internships_projects(client, user)
    elif selected == "Companies":
        page_companies(client, user)
    elif selected == "Placement Drives":
        page_placement_drives(client, user)
    elif selected == "Application Management":
        page_applications(client, user)
    elif selected == "Interview Tracking":
        page_interview_tracking(client, user)
    elif selected == "Placement Offers":
        page_placement_offers(client, user)
    elif selected == "Student Search Engine":
        page_student_search(client, user)
    elif selected == "Placement Analytics":
        page_placement_analytics(client)
    elif selected == "Placement Prediction":
        page_placement_prediction(client)
    elif selected == "AI Assistant":
        page_ai_assistant(client)
    elif selected == "Agent Execution History":
        page_agent_history(client)
    elif selected == "Knowledge Base / Upload":
        page_knowledge_base(client, user)
    elif selected == "Reports":
        page_reports(client)
    elif selected == "Settings & Administration":
        page_settings_admin(client, user)


if __name__ == "__main__":
    main()
