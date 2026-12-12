"""Tests for real SQL-backed placement analytics and empty-state honesty."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.services.analytics_service import compute_placement_analytics
from database.models import Application, ApplicationStatus, Company, JoiningStatus, PlacementDrive, PlacementOffer


def test_analytics_empty_state_does_not_fabricate_numbers(db_session: Session) -> None:
    res = compute_placement_analytics(db_session)
    assert res["has_sufficient_data"] is False
    assert res["kpis"]["total_students"] == 0
    assert res["kpis"]["average_salary_lpa"] is None
    assert res["kpis"]["placement_percentage"] is None
    assert "No student records" in res["empty_state_message"]


def test_analytics_computes_exact_kpis_and_salaries(
    client: TestClient, db_session: Session, role_users: dict
) -> None:
    officer_h = role_users["officer"]["headers"]
    s1 = role_users["student1"]["student"]

    comp = Company(name="Analytics Corp", industry="AI", is_demo=True)
    db_session.add(comp)
    db_session.flush()
    drive = PlacementDrive(
        company_id=comp.id,
        drive_title="AI Drive",
        job_role="ML Engineer",
        academic_year="2025-26",
        min_cgpa=7.0,
        max_backlogs=0,
        is_demo=True,
    )
    db_session.add(drive)
    db_session.flush()
    app_obj = Application(
        student_id=s1.id,
        drive_id=drive.id,
        status=ApplicationStatus.JOINED.value,
        is_demo=True,
    )
    db_session.add(app_obj)
    db_session.flush()
    db_session.add(
        PlacementOffer(
            application_id=app_obj.id,
            offered_role="ML Engineer",
            ctc_lpa=18.0,
            offer_status=ApplicationStatus.JOINED.value,
            joining_status=JoiningStatus.JOINED.value,
            is_demo=True,
        )
    )
    s1.placement_status = "Placed"
    db_session.commit()

    resp = client.get("/api/v1/analytics/overview", headers=officer_h)
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_sufficient_data"] is True
    assert data["kpis"]["total_students"] == 2
    assert data["kpis"]["placed_students"] == 1
    assert data["kpis"]["unplaced_students"] == 1
    assert data["kpis"]["placement_percentage"] == 50.0
    assert data["kpis"]["average_salary_lpa"] == 18.0
    assert data["kpis"]["median_salary_lpa"] == 18.0
    assert data["kpis"]["highest_salary_lpa"] == 18.0
    assert len(data["branch_wise"]) == 1
    assert len(data["company_wise"]) == 1
    assert len(data["drive_outcomes"]) == 1

    # Student role should be forbidden from global institutional analytics
    s1_h = role_users["student1"]["headers"]
    assert client.get("/api/v1/analytics/overview", headers=s1_h).status_code == 403
