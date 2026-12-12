"""Reusable SQL-backed placement analytics service (never fabricates statistics)."""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from database.models import (
    Application,
    ApplicationStatus,
    Branch,
    Company,
    Internship,
    PlacementDrive,
    PlacementOffer,
    Skill,
    Student,
    StudentSkill,
)


def _is_student_placed(student: Student, accepted_student_ids: set[int]) -> bool:
    return student.placement_status == "Placed" or student.id in accepted_student_ids


def compute_placement_analytics(
    db: Session,
    *,
    branch_id: int | None = None,
    graduation_year: int | None = None,
    company_id: int | None = None,
    placement_status: str | None = None,
) -> dict[str, Any]:
    """Compute all 15 CampusIQ placement KPIs and breakdowns from live database records."""
    student_q = db.query(Student).options(joinedload(Student.branch))
    if branch_id is not None:
        student_q = student_q.filter(Student.branch_id == branch_id)
    if graduation_year is not None:
        student_q = student_q.filter(Student.graduation_year == graduation_year)
    if placement_status:
        student_q = student_q.filter(Student.placement_status == placement_status)

    students = student_q.all()
    student_ids = {s.id for s in students}

    if not students:
        return {
            "has_sufficient_data": False,
            "empty_state_message": (
                "No student records match the current filters. "
                "Add student, company, drive, application, and offer records (or run the labeled demo seeder) to populate analytics."
            ),
            "definitions": {
                "eligible_definition": "Students with is_eligible=True and placement_status != 'Opted Out'.",
                "placed_definition": "Students with placement_status='Placed' or at least one Offer accepted / Joined offer.",
                "salary_definition": "Computed strictly from PlacementOffer.ctc_lpa for Offer accepted / Joined offers.",
            },
            "kpis": {
                "total_students": 0,
                "eligible_students": 0,
                "placed_students": 0,
                "unplaced_students": 0,
                "placement_percentage": None,
                "overall_placement_percentage": None,
                "average_salary_lpa": None,
                "median_salary_lpa": None,
                "highest_salary_lpa": None,
                "salary_offer_count": 0,
            },
            "branch_wise": [],
            "year_wise": [],
            "company_wise": [],
            "cgpa_vs_placement": [],
            "internship_vs_placement": [],
            "skills_vs_placement": [],
            "drive_outcomes": [],
            "demo_records_present": False,
        }

    # Accepted / Joined offers for salary & placed confirmation
    offer_q = (
        db.query(PlacementOffer)
        .join(PlacementOffer.application)
        .join(Application.drive)
        .join(PlacementDrive.company)
        .options(
            joinedload(PlacementOffer.application).joinedload(Application.student),
            joinedload(PlacementOffer.application)
            .joinedload(Application.drive)
            .joinedload(PlacementDrive.company),
        )
        .filter(Application.student_id.in_(student_ids))
    )
    if company_id is not None:
        offer_q = offer_q.filter(PlacementDrive.company_id == company_id)
    all_offers = offer_q.all()

    accepted_offers = [
        o
        for o in all_offers
        if o.offer_status in {ApplicationStatus.OFFER_ACCEPTED.value, ApplicationStatus.JOINED.value}
        or o.joining_status == "Joined"
    ]
    accepted_student_ids = {o.application.student_id for o in accepted_offers if o.application}

    total_students = len(students)
    eligible_students = sum(1 for s in students if s.is_eligible and s.placement_status != "Opted Out")
    placed_students = sum(1 for s in students if _is_student_placed(s, accepted_student_ids))
    unplaced_students = max(0, total_students - placed_students)

    placement_pct = round((placed_students / eligible_students) * 100, 2) if eligible_students > 0 else None
    overall_pct = round((placed_students / total_students) * 100, 2) if total_students > 0 else None

    salaries = [float(o.ctc_lpa) for o in accepted_offers if o.ctc_lpa is not None]
    avg_sal = round(statistics.mean(salaries), 2) if salaries else None
    med_sal = round(statistics.median(salaries), 2) if salaries else None
    max_sal = round(max(salaries), 2) if salaries else None

    # 9. Branch-wise placement
    branch_buckets: dict[str, dict[str, Any]] = {}
    for s in students:
        b_code = s.branch.code if s.branch else f"Branch-{s.branch_id}"
        b_name = s.branch.name if s.branch else b_code
        entry = branch_buckets.setdefault(
            b_code,
            {"branch_code": b_code, "branch_name": b_name, "total": 0, "eligible": 0, "placed": 0},
        )
        entry["total"] += 1
        if s.is_eligible and s.placement_status != "Opted Out":
            entry["eligible"] += 1
        if _is_student_placed(s, accepted_student_ids):
            entry["placed"] += 1

    branch_wise = []
    for entry in sorted(branch_buckets.values(), key=lambda x: x["branch_code"]):
        denom = entry["eligible"] if entry["eligible"] > 0 else entry["total"]
        entry["placement_percentage"] = round((entry["placed"] / denom) * 100, 2) if denom > 0 else 0.0
        branch_wise.append(entry)

    # 10. Year-wise placement trends
    year_buckets: dict[int, dict[str, Any]] = {}
    for s in students:
        yr = s.graduation_year
        entry = year_buckets.setdefault(yr, {"graduation_year": yr, "total": 0, "eligible": 0, "placed": 0})
        entry["total"] += 1
        if s.is_eligible and s.placement_status != "Opted Out":
            entry["eligible"] += 1
        if _is_student_placed(s, accepted_student_ids):
            entry["placed"] += 1

    year_wise = []
    for yr in sorted(year_buckets.keys()):
        entry = year_buckets[yr]
        denom = entry["eligible"] if entry["eligible"] > 0 else entry["total"]
        entry["placement_percentage"] = round((entry["placed"] / denom) * 100, 2) if denom > 0 else 0.0
        year_wise.append(entry)

    # 11. Company-wise placement stats
    comp_stats: dict[str, dict[str, Any]] = {}
    for o in all_offers:
        comp_name = (
            o.application.drive.company.name
            if o.application and o.application.drive and o.application.drive.company
            else "Unknown"
        )
        entry = comp_stats.setdefault(
            comp_name,
            {
                "company_name": comp_name,
                "offers_made": 0,
                "offers_accepted": 0,
                "joined_count": 0,
                "salaries": [],
            },
        )
        entry["offers_made"] += 1
        if o.offer_status in {ApplicationStatus.OFFER_ACCEPTED.value, ApplicationStatus.JOINED.value}:
            entry["offers_accepted"] += 1
        if o.joining_status == "Joined" or o.offer_status == ApplicationStatus.JOINED.value:
            entry["joined_count"] += 1
        if o.ctc_lpa is not None:
            entry["salaries"].append(float(o.ctc_lpa))

    company_wise = []
    for entry in sorted(comp_stats.values(), key=lambda x: x["offers_made"], reverse=True):
        sals = entry.pop("salaries")
        entry["avg_ctc_lpa"] = round(statistics.mean(sals), 2) if sals else None
        entry["max_ctc_lpa"] = round(max(sals), 2) if sals else None
        company_wise.append(entry)

    # 12. CGPA vs placement (ranges)
    cgpa_ranges = [
        ("< 6.5", 0.0, 6.5),
        ("6.5 - 7.5", 6.5, 7.5),
        ("7.5 - 8.5", 7.5, 8.5),
        ("8.5 - 10.0", 8.5, 10.01),
    ]
    cgpa_vs_placement = []
    for label, lo, hi in cgpa_ranges:
        grp = [s for s in students if lo <= s.current_cgpa < hi]
        placed_grp = sum(1 for s in grp if _is_student_placed(s, accepted_student_ids))
        cgpa_vs_placement.append(
            {
                "cgpa_band": label,
                "total": len(grp),
                "placed": placed_grp,
                "placement_percentage": round((placed_grp / len(grp)) * 100, 2) if grp else 0.0,
            }
        )

    # 13. Internship vs placement
    intern_counts_rows = (
        db.query(Internship.student_id, func.count(Internship.id))
        .filter(Internship.student_id.in_(student_ids))
        .group_by(Internship.student_id)
        .all()
    )
    intern_map = {sid: cnt for sid, cnt in intern_counts_rows}
    intern_buckets: dict[str, dict[str, Any]] = {
        "0 Internships": {"bucket": "0 Internships", "total": 0, "placed": 0},
        "1 Internship": {"bucket": "1 Internship", "total": 0, "placed": 0},
        "2+ Internships": {"bucket": "2+ Internships", "total": 0, "placed": 0},
    }
    for s in students:
        cnt = intern_map.get(s.id, 0)
        key = "0 Internships" if cnt == 0 else ("1 Internship" if cnt == 1 else "2+ Internships")
        intern_buckets[key]["total"] += 1
        if _is_student_placed(s, accepted_student_ids):
            intern_buckets[key]["placed"] += 1
    internship_vs_placement = []
    for key in ("0 Internships", "1 Internship", "2+ Internships"):
        entry = intern_buckets[key]
        entry["placement_percentage"] = round((entry["placed"] / entry["total"]) * 100, 2) if entry["total"] > 0 else 0.0
        internship_vs_placement.append(entry)

    # 14. Skills vs placement
    skill_links = (
        db.query(StudentSkill.student_id, Skill.name)
        .join(Skill, StudentSkill.skill_id == Skill.id)
        .filter(StudentSkill.student_id.in_(student_ids))
        .all()
    )
    placed_map = {s.id: _is_student_placed(s, accepted_student_ids) for s in students}
    skill_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0, "placed": 0})
    for sid, sname in skill_links:
        skill_agg[sname]["total"] += 1
        if placed_map.get(sid):
            skill_agg[sname]["placed"] += 1

    skills_vs_placement = [
        {
            "skill_name": sname,
            "total_students": vals["total"],
            "placed_students": vals["placed"],
            "placement_percentage": round((vals["placed"] / vals["total"]) * 100, 2) if vals["total"] > 0 else 0.0,
        }
        for sname, vals in sorted(skill_agg.items(), key=lambda kv: kv[1]["total"], reverse=True)[:15]
    ]

    # 15. Recruitment drive outcomes
    drive_q = db.query(PlacementDrive).options(joinedload(PlacementDrive.company))
    if company_id is not None:
        drive_q = drive_q.filter(PlacementDrive.company_id == company_id)
    drives = drive_q.order_by(PlacementDrive.id.desc()).all()

    apps_for_students = (
        db.query(Application)
        .filter(Application.student_id.in_(student_ids))
        .all()
    )
    apps_by_drive: dict[int, list[Application]] = defaultdict(list)
    for a in apps_for_students:
        apps_by_drive[a.drive_id].append(a)

    drive_outcomes = []
    for d in drives:
        d_apps = apps_by_drive.get(d.id, [])
        status_counts: dict[str, int] = defaultdict(int)
        for a in d_apps:
            status_counts[a.status] += 1
        drive_outcomes.append(
            {
                "drive_id": d.id,
                "drive_title": d.drive_title,
                "company_name": d.company.name if d.company else None,
                "job_role": d.job_role,
                "status": d.status,
                "total_applications": len(d_apps),
                "shortlisted": status_counts[ApplicationStatus.SHORTLISTED.value],
                "interviewing": status_counts[ApplicationStatus.INTERVIEWING.value],
                "selected": status_counts[ApplicationStatus.SELECTED.value],
                "offer_received": status_counts[ApplicationStatus.OFFER_RECEIVED.value],
                "offer_accepted": status_counts[ApplicationStatus.OFFER_ACCEPTED.value],
                "offer_rejected": status_counts[ApplicationStatus.OFFER_REJECTED.value],
                "joined": status_counts[ApplicationStatus.JOINED.value],
            }
        )

    demo_present = any(s.is_demo for s in students)

    return {
        "has_sufficient_data": True,
        "empty_state_message": None,
        "definitions": {
            "eligible_definition": "Students with is_eligible=True and placement_status != 'Opted Out'.",
            "placed_definition": "Students with placement_status='Placed' or at least one Offer accepted / Joined offer.",
            "salary_definition": "Computed strictly from PlacementOffer.ctc_lpa for Offer accepted / Joined offers.",
        },
        "kpis": {
            "total_students": total_students,
            "eligible_students": eligible_students,
            "placed_students": placed_students,
            "unplaced_students": unplaced_students,
            "placement_percentage": placement_pct,
            "overall_placement_percentage": overall_pct,
            "average_salary_lpa": avg_sal,
            "median_salary_lpa": med_sal,
            "highest_salary_lpa": max_sal,
            "salary_offer_count": len(salaries),
        },
        "branch_wise": branch_wise,
        "year_wise": year_wise,
        "company_wise": company_wise,
        "cgpa_vs_placement": cgpa_vs_placement,
        "internship_vs_placement": internship_vs_placement,
        "skills_vs_placement": skills_vs_placement,
        "drive_outcomes": drive_outcomes,
        "demo_records_present": demo_present,
    }
