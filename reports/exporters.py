"""CSV and PDF report generation from verified CampusIQ database and search results."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

from fpdf import FPDF


def analytics_to_csv_bytes(analytics: dict[str, Any]) -> bytes:
    """Serialize placement KPIs and branch-wise breakdown to CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    kpis = analytics.get("kpis", {})

    writer.writerow(["Section", "Metric", "Value"])
    for key, val in kpis.items():
        writer.writerow(["KPI", key, "" if val is None else val])

    writer.writerow([])
    writer.writerow(["Branch Code", "Branch Name", "Total", "Eligible", "Placed", "Placement %"])
    for row in analytics.get("branch_wise", []):
        writer.writerow(
            [
                row.get("branch_code"),
                row.get("branch_name"),
                row.get("total"),
                row.get("eligible"),
                row.get("placed"),
                row.get("placement_percentage"),
            ]
        )

    writer.writerow([])
    writer.writerow(["Company", "Offers Made", "Offers Accepted", "Joined", "Avg CTC (LPA)", "Max CTC (LPA)"])
    for row in analytics.get("company_wise", []):
        writer.writerow(
            [
                row.get("company_name"),
                row.get("offers_made"),
                row.get("offers_accepted"),
                row.get("joined_count"),
                row.get("avg_ctc_lpa"),
                row.get("max_ctc_lpa"),
            ]
        )

    return buf.getvalue().encode("utf-8")


def students_to_csv_bytes(students: list[dict[str, Any]]) -> bytes:
    """Serialize student search results to CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Registration No",
            "Full Name",
            "Branch",
            "Graduation Year",
            "CGPA",
            "Backlogs",
            "Placement Status",
            "Eligible",
            "Skills",
            "Demo Record",
        ]
    )
    for s in students:
        writer.writerow(
            [
                s.get("registration_number"),
                s.get("full_name"),
                s.get("branch_code"),
                s.get("graduation_year"),
                s.get("current_cgpa"),
                s.get("active_backlogs"),
                s.get("placement_status"),
                s.get("is_eligible"),
                ", ".join(s.get("skills", [])),
                s.get("is_demo"),
            ]
        )
    return buf.getvalue().encode("utf-8")


def _pdf_safe(text: Any) -> str:
    return str(text).encode("latin-1", "replace").decode("latin-1")


def build_summary_pdf_bytes(
    title: str,
    analytics: dict[str, Any] | None = None,
    students: list[dict[str, Any]] | None = None,
    narrative: str | None = None,
) -> bytes:
    """Generate a clean PDF report from verified analytics and/or student search results."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _pdf_safe(title), ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(
        0,
        6,
        _pdf_safe(f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} | Source: CampusIQ"),
        ln=True,
    )
    pdf.ln(4)

    if narrative:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Executive Summary", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5.5, _pdf_safe(narrative))
        pdf.ln(4)

    if analytics:
        kpis = analytics.get("kpis", {})
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Placement Key Metrics", ln=True)
        pdf.set_font("Helvetica", "", 10)
        for label, key in [
            ("Total Students", "total_students"),
            ("Eligible Students", "eligible_students"),
            ("Placed Students", "placed_students"),
            ("Unplaced Students", "unplaced_students"),
            ("Placement % (of Eligible)", "placement_percentage"),
            ("Average CTC (LPA)", "average_salary_lpa"),
            ("Median CTC (LPA)", "median_salary_lpa"),
            ("Highest CTC (LPA)", "highest_salary_lpa"),
        ]:
            val = kpis.get(key)
            val_str = "N/A" if val is None else str(val)
            pdf.cell(0, 6, _pdf_safe(f"- {label}: {val_str}"), ln=True)
        pdf.ln(3)

        branches = analytics.get("branch_wise", [])
        if branches:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 8, "Branch-wise Placement Breakdown", ln=True)
            pdf.set_font("Helvetica", "", 9.5)
            for b in branches:
                pdf.cell(
                    0,
                    6,
                    _pdf_safe(
                        f"  {b['branch_code']} ({b['branch_name']}): Placed {b['placed']}/{b['total']} "
                        f"| Rate: {b['placement_percentage']}%"
                    ),
                    ln=True,
                )
            pdf.ln(3)

    if students:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, f"Student Results ({len(students)})", ln=True)
        pdf.set_font("Helvetica", "", 9)
        for s in students[:50]:
            skills = ", ".join(s.get("skills", [])[:6])
            line = (
                f"{s.get('registration_number')} | {s.get('full_name')} | "
                f"{s.get('branch_code')} | CGPA: {s.get('current_cgpa')} | "
                f"{s.get('placement_status')} | Skills: {skills or 'None'}"
            )
            pdf.multi_cell(0, 5, _pdf_safe(line))

    raw = pdf.output()
    return bytes(raw)
