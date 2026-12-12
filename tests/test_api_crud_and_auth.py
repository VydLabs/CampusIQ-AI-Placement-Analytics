"""Tests for FastAPI CRUD endpoints, validation, duplicates, JWT auth, and RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint_reports_db_status(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    db_comp = next(c for c in data["components"] if c["name"] == "database")
    assert db_comp["healthy"] is True


def test_login_and_invalid_credentials(client: TestClient, role_users: dict) -> None:
    ok_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@campusiq.edu", "password": "TestPass!2026"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role_name"] == "Administrator"

    bad_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@campusiq.edu", "password": "WrongPassword!"},
    )
    assert bad_resp.status_code == 401


def test_rbac_enforcement_and_student_isolation(client: TestClient, role_users: dict) -> None:
    admin_h = role_users["admin"]["headers"]
    officer_h = role_users["officer"]["headers"]
    faculty_h = role_users["faculty"]["headers"]
    s1_h = role_users["student1"]["headers"]
    s1_id = role_users["student1"]["student"].id
    s2_id = role_users["student2"]["student"].id
    branch_id = role_users["branch"]["obj"].id

    # Unauthenticated access blocked
    assert client.get("/api/v1/students").status_code == 401

    # Faculty cannot create a student (403)
    resp = client.post(
        "/api/v1/students",
        headers=faculty_h,
        json={
            "branch_id": branch_id,
            "registration_number": "2026AIML099",
            "full_name": "Blocked Create",
            "email": "blocked@campusiq.edu",
            "graduation_year": 2026,
            "current_cgpa": 8.0,
        },
    )
    assert resp.status_code == 403

    # Student1 can view own profile but NOT Student2's profile
    assert client.get(f"/api/v1/students/{s1_id}", headers=s1_h).status_code == 200
    assert client.get(f"/api/v1/students/{s2_id}", headers=s1_h).status_code == 403

    # Student1 listing /students only sees own record
    list_s1 = client.get("/api/v1/students", headers=s1_h)
    assert list_s1.status_code == 200
    assert list_s1.json()["total"] == 1
    assert list_s1.json()["items"][0]["id"] == s1_id

    # Admin & Officer see both
    assert client.get("/api/v1/students", headers=officer_h).json()["total"] == 2
    assert client.get("/api/v1/auth/users", headers=officer_h).status_code == 403
    assert client.get("/api/v1/auth/users", headers=admin_h).status_code == 200


def test_full_placement_crud_lifecycle_validation_and_duplicates(
    client: TestClient, role_users: dict
) -> None:
    officer_h = role_users["officer"]["headers"]
    s1_id = role_users["student1"]["student"].id
    s2_id = role_users["student2"]["student"].id
    branch_id = role_users["branch"]["obj"].id

    # Invalid CGPA (> 10.0) fails validation
    bad_student = client.post(
        "/api/v1/students",
        headers=officer_h,
        json={
            "branch_id": branch_id,
            "registration_number": "2026AIML050",
            "full_name": "Invalid CGPA",
            "email": "invalid@campusiq.edu",
            "graduation_year": 2026,
            "current_cgpa": 11.5,
        },
    )
    assert bad_student.status_code == 422

    # Duplicate registration number fails with 409
    dup_student = client.post(
        "/api/v1/students",
        headers=officer_h,
        json={
            "branch_id": branch_id,
            "registration_number": "2026AIML001",
            "full_name": "Dup Student",
            "email": "unique@campusiq.edu",
            "graduation_year": 2026,
            "current_cgpa": 8.1,
        },
    )
    assert dup_student.status_code == 409

    # Academic record, skill, project, internship, certification
    assert (
        client.post(
            f"/api/v1/students/{s1_id}/academics",
            headers=officer_h,
            json={"semester": 7, "sgpa": 8.8, "cgpa": 8.6, "backlogs": 0},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{s1_id}/skills",
            headers=officer_h,
            json={"skill_name": "Python", "category": "Programming", "proficiency_level": "Advanced"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{s1_id}/projects",
            headers=officer_h,
            json={"title": "RAG Assistant", "domain": "AI", "tech_stack": "Python, FAISS"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{s1_id}/internships",
            headers=officer_h,
            json={"company_name": "Acme AI", "role_title": "ML Intern", "duration_months": 3},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{s1_id}/certifications",
            headers=officer_h,
            json={"title": "AWS Cloud Practitioner", "issuing_organization": "AWS"},
        ).status_code
        == 201
    )

    # Company & Drive (requires min_cgpa 8.0)
    comp_resp = client.post(
        "/api/v1/companies",
        headers=officer_h,
        json={"name": "Apex Cloud", "industry": "Cloud", "tier": "Dream", "is_demo": True},
    )
    assert comp_resp.status_code == 201
    company_id = comp_resp.json()["id"]

    drive_resp = client.post(
        "/api/v1/drives",
        headers=officer_h,
        json={
            "company_id": company_id,
            "drive_title": "SDE 2026 Drive",
            "job_role": "Software Engineer",
            "academic_year": "2025-26",
            "min_cgpa": 8.0,
            "max_backlogs": 0,
            "eligible_branches": "AIML,CSE",
            "package_lpa_min": 12.0,
            "package_lpa_max": 15.0,
            "is_demo": True,
        },
    )
    assert drive_resp.status_code == 201
    drive_id = drive_resp.json()["id"]

    # Student2 (CGPA 7.2) rejected by eligibility validation
    inelig = client.post(
        "/api/v1/applications",
        headers=officer_h,
        json={"student_id": s2_id, "drive_id": drive_id, "is_demo": True},
    )
    assert inelig.status_code == 422

    # Student1 (CGPA 8.6) applies -> duplicate blocked
    app_resp = client.post(
        "/api/v1/applications",
        headers=officer_h,
        json={"student_id": s1_id, "drive_id": drive_id, "is_demo": True},
    )
    assert app_resp.status_code == 201
    app_id = app_resp.json()["id"]

    dup_app = client.post(
        "/api/v1/applications",
        headers=officer_h,
        json={"student_id": s1_id, "drive_id": drive_id},
    )
    assert dup_app.status_code == 409

    # Interview round -> Selected -> Offer received -> Joined
    rnd = client.post(
        f"/api/v1/applications/{app_id}/interviews",
        headers=officer_h,
        json={"round_number": 1, "round_name": "DSA Coding", "status": "Passed", "score": 88.0},
    )
    assert rnd.status_code == 201

    sel = client.patch(
        f"/api/v1/applications/{app_id}/status",
        headers=officer_h,
        json={"status": "Selected"},
    )
    assert sel.status_code == 200
    assert client.get(f"/api/v1/students/{s1_id}", headers=officer_h).json()["placement_status"] == "Unplaced"

    offer = client.post(
        "/api/v1/offers",
        headers=officer_h,
        json={
            "application_id": app_id,
            "offered_role": "Software Engineer",
            "ctc_lpa": 14.5,
            "offer_status": "Offer received",
            "joining_status": "Pending",
            "is_demo": True,
        },
    )
    assert offer.status_code == 201
    offer_id = offer.json()["id"]

    # Student1 cannot mark their own offer as Joined or change joining_status (403)
    s1_h = role_users["student1"]["headers"]
    student_join_attempt = client.patch(
        f"/api/v1/offers/{offer_id}",
        headers=s1_h,
        json={"offer_status": "Joined", "joining_status": "Joined"},
    )
    assert student_join_attempt.status_code == 403

    # Student1 CAN accept their own offer
    student_accept = client.patch(
        f"/api/v1/offers/{offer_id}",
        headers=s1_h,
        json={"offer_status": "Offer accepted"},
    )
    assert student_accept.status_code == 200

    joined = client.patch(
        f"/api/v1/offers/{offer_id}",
        headers=officer_h,
        json={"offer_status": "Joined", "joining_status": "Joined"},
    )
    assert joined.status_code == 200
    assert client.get(f"/api/v1/students/{s1_id}", headers=officer_h).json()["placement_status"] == "Placed"
