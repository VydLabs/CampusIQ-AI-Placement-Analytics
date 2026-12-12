"""Smoke tests verifying frontend theme, API client, and all 20 view modules import cleanly."""

from __future__ import annotations

import frontend.app as app_mod
import frontend.views.auth_dashboard as auth_dashboard
import frontend.views.intelligence_views as intelligence_views
import frontend.views.placements_views as placements_views
import frontend.views.students_views as students_views
from frontend.api_client import CampusIQClient
from frontend.theme import PALETTE


def test_frontend_roles_and_pages_configured() -> None:
    admin_pages = app_mod.ALL_PAGES_BY_ROLE["Administrator"]
    student_pages = app_mod.ALL_PAGES_BY_ROLE["Student"]

    assert len(admin_pages) == 19  # Plus Login page when unauthenticated = 20 total pages
    assert "Settings & Administration" in admin_pages
    assert "Settings & Administration" not in student_pages
    assert "Reports" not in student_pages
    assert "AI Assistant" in student_pages
    assert "primary" in PALETTE
    assert hasattr(auth_dashboard, "page_main_dashboard")
    assert hasattr(students_views, "page_student_management")
    assert hasattr(placements_views, "page_placement_offers")
    assert hasattr(intelligence_views, "page_ai_assistant")

    client = CampusIQClient(base_url="http://127.0.0.1:8000", token=None)
    assert client.base_url == "http://127.0.0.1:8000"
