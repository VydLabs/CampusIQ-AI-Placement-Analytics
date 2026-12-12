"""Safe, non-destructive initial schema migration for CampusIQ.

Inspects existing tables and columns in `campusiq_db` before creating missing
tables or adding missing columns, ensuring existing data is never dropped or
overwritten.

Revision ID: 0001_initial
Revises: None
Create Date: 2026-12-11
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _ensure_column(
    inspector: sa.Inspector,
    table_name: str,
    column: sa.Column,
) -> None:
    existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
    if column.name not in existing_cols:
        op.add_column(table_name, column)


def _rename_column_if_present(
    bind: sa.Connection,
    inspector: sa.Inspector,
    table_name: str,
    old_name: str,
    new_name: str,
    mysql_definition: str | None = None,
) -> bool:
    existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
    if old_name in existing_cols and new_name not in existing_cols:
        if bind.dialect.name == "mysql" and mysql_definition:
            op.execute(sa.text(f"ALTER TABLE `{table_name}` CHANGE COLUMN `{old_name}` `{new_name}` {mysql_definition}"))
        else:
            op.execute(sa.text(f'ALTER TABLE "{table_name}" RENAME COLUMN "{old_name}" TO "{new_name}"'))
        return True
    return False


def _drop_mysql_fks_to(
    bind: sa.Connection,
    inspector: sa.Inspector,
    table_name: str,
    referred_table: str,
) -> None:
    if bind.dialect.name != "mysql":
        return
    for fk in inspector.get_foreign_keys(table_name):
        if fk.get("referred_table") == referred_table and fk.get("name"):
            op.drop_constraint(fk["name"], table_name, type_="foreignkey")


def _ensure_fk(
    bind: sa.Connection,
    inspector: sa.Inspector,
    table_name: str,
    constraint_name: str,
    local_cols: list[str],
    referred_table: str,
    referred_cols: list[str],
    ondelete: str = "RESTRICT",
) -> None:
    if bind.dialect.name != "mysql":
        return
    for fk in inspector.get_foreign_keys(table_name):
        if fk.get("constrained_columns") == local_cols and fk.get("referred_table") == referred_table:
            return
    op.create_foreign_key(constraint_name, table_name, referred_table, local_cols, referred_cols, ondelete=ondelete)


def _create_table_if_missing(
    existing_tables: set[str],
    table_name: str,
    *columns_and_constraints: sa.schema.SchemaItem,
) -> bool:
    if table_name in existing_tables:
        return False
    op.create_table(table_name, *columns_and_constraints)
    existing_tables.add(table_name)
    return True


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. roles
    if _create_table_if_missing(
        existing_tables,
        "roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    ):
        op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    # 2. users
    if _create_table_if_missing(
        existing_tables,
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    ):
        op.create_index("ix_users_email", "users", ["email"], unique=True)
        op.create_index("ix_users_role_id", "users", ["role_id"])

    # 3. branches (may pre-exist with legacy column names like branch_id/branch_code/branch_name)
    if _create_table_if_missing(
        existing_tables,
        "branches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("degree", sa.String(length=50), nullable=False, server_default="B.Tech"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("name"),
    ):
        op.create_index("ix_branches_code", "branches", ["code"], unique=True)
    else:
        if "students" in existing_tables:
            _drop_mysql_fks_to(bind, inspector, "students", "branches")
        _rename_column_if_present(bind, inspector, "branches", "branch_id", "id", "INT NOT NULL AUTO_INCREMENT")
        _rename_column_if_present(bind, inspector, "branches", "branch_code", "code", "VARCHAR(20) NOT NULL")
        _rename_column_if_present(bind, inspector, "branches", "branch_name", "name", "VARCHAR(150) NOT NULL")
        inspector = sa.inspect(bind)
        _ts_default = sa.text("CURRENT_TIMESTAMP") if bind.dialect.name == "mysql" else None
        _ts_nullable = bind.dialect.name != "mysql"
        _ensure_column(inspector, "branches", sa.Column("degree", sa.String(length=50), nullable=False, server_default="B.Tech"))
        _ensure_column(
            inspector,
            "branches",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
        )
        _ensure_column(
            inspector,
            "branches",
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
        )

    # 4. students (may pre-exist with legacy student_id / NOT NULL degree)
    if _create_table_if_missing(
        existing_tables,
        "students",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("registration_number", sa.String(length=50), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("graduation_year", sa.Integer(), nullable=False),
        sa.Column("current_semester", sa.Integer(), nullable=False, server_default=sa.text("8")),
        sa.Column("current_cgpa", sa.Float(), nullable=False),
        sa.Column("active_backlogs", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("ssc_percentage", sa.Float(), nullable=True),
        sa.Column("hsc_percentage", sa.Float(), nullable=True),
        sa.Column("placement_status", sa.String(length=40), nullable=False, server_default="Unplaced"),
        sa.Column("is_eligible", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("registration_number"),
        sa.UniqueConstraint("user_id"),
    ):
        op.create_index("ix_students_registration_number", "students", ["registration_number"], unique=True)
        op.create_index("ix_students_full_name", "students", ["full_name"])
        op.create_index("ix_students_email", "students", ["email"], unique=True)
        op.create_index("ix_students_branch_grad_year", "students", ["branch_id", "graduation_year"])
        op.create_index("ix_students_placement_status", "students", ["placement_status"])
        op.create_index("ix_students_current_cgpa", "students", ["current_cgpa"])
    else:
        if "academic_records" in existing_tables:
            _drop_mysql_fks_to(bind, inspector, "academic_records", "students")
        inspector = sa.inspect(bind)
        _rename_column_if_present(bind, inspector, "students", "student_id", "id", "INT NOT NULL AUTO_INCREMENT")
        inspector = sa.inspect(bind)
        student_cols = {c["name"] for c in inspector.get_columns("students")}
        if bind.dialect.name == "mysql":
            if "degree" in student_cols:
                op.execute(sa.text("ALTER TABLE `students` MODIFY COLUMN `degree` VARCHAR(100) NULL DEFAULT 'B.Tech'"))
            if "email" in student_cols:
                op.execute(sa.text("ALTER TABLE `students` MODIFY COLUMN `email` VARCHAR(255) NULL"))
            if "graduation_year" in student_cols:
                op.execute(sa.text("UPDATE `students` SET `graduation_year` = 2026 WHERE `graduation_year` IS NULL"))
                op.execute(sa.text("ALTER TABLE `students` MODIFY COLUMN `graduation_year` INT NOT NULL DEFAULT 2026"))
        _ts_default = sa.text("CURRENT_TIMESTAMP") if bind.dialect.name == "mysql" else None
        _ts_nullable = bind.dialect.name != "mysql"
        for col in (
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("phone", sa.String(length=30), nullable=True),
            sa.Column("current_semester", sa.Integer(), nullable=False, server_default=sa.text("8")),
            sa.Column("current_cgpa", sa.Float(), nullable=False, server_default=sa.text("0")),
            sa.Column("active_backlogs", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("ssc_percentage", sa.Float(), nullable=True),
            sa.Column("hsc_percentage", sa.Float(), nullable=True),
            sa.Column("placement_status", sa.String(length=40), nullable=False, server_default="Unplaced"),
            sa.Column("is_eligible", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("bio", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
        ):
            _ensure_column(inspector, "students", col)
        inspector = sa.inspect(bind)
        _ensure_fk(bind, inspector, "students", "fk_student_branch", ["branch_id"], "branches", ["id"], "RESTRICT")
        _ensure_fk(bind, inspector, "students", "fk_student_user", ["user_id"], "users", ["id"], "SET NULL")

    # 5. academic_records (may pre-exist with legacy record_id / NOT NULL academic_year)
    if _create_table_if_missing(
        existing_tables,
        "academic_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("sgpa", sa.Float(), nullable=False),
        sa.Column("cgpa", sa.Float(), nullable=False),
        sa.Column("backlogs", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("credits_earned", sa.Integer(), nullable=True),
        sa.Column("academic_year", sa.String(length=20), nullable=True),
        sa.Column("remarks", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "semester", name="uq_academic_student_semester"),
    ):
        op.create_index("ix_academic_records_student_id", "academic_records", ["student_id"])
    else:
        inspector = sa.inspect(bind)
        _rename_column_if_present(bind, inspector, "academic_records", "record_id", "id", "INT NOT NULL AUTO_INCREMENT")
        inspector = sa.inspect(bind)
        acad_cols = {c["name"] for c in inspector.get_columns("academic_records")}
        if bind.dialect.name == "mysql":
            if "academic_year" in acad_cols:
                op.execute(sa.text("ALTER TABLE `academic_records` MODIFY COLUMN `academic_year` VARCHAR(20) NULL"))
            if "cgpa" in acad_cols:
                op.execute(sa.text("UPDATE `academic_records` SET `cgpa` = 0 WHERE `cgpa` IS NULL"))
                op.execute(sa.text("ALTER TABLE `academic_records` MODIFY COLUMN `cgpa` DOUBLE NOT NULL DEFAULT 0"))
        _ts_default = sa.text("CURRENT_TIMESTAMP") if bind.dialect.name == "mysql" else None
        _ts_nullable = bind.dialect.name != "mysql"
        for col in (
            sa.Column("sgpa", sa.Float(), nullable=False, server_default=sa.text("0")),
            sa.Column("cgpa", sa.Float(), nullable=False, server_default=sa.text("0")),
            sa.Column("backlogs", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("credits_earned", sa.Integer(), nullable=True),
            sa.Column("academic_year", sa.String(length=20), nullable=True),
            sa.Column("remarks", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=_ts_nullable, server_default=_ts_default),
        ):
            _ensure_column(inspector, "academic_records", col)
        inspector = sa.inspect(bind)
        _ensure_fk(bind, inspector, "academic_records", "fk_academic_student", ["student_id"], "students", ["id"], "CASCADE")

    # 6. skills (may pre-exist)
    if _create_table_if_missing(
        existing_tables,
        "skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    ):
        op.create_index("ix_skills_name", "skills", ["name"], unique=True)
    else:
        _ensure_column(inspector, "skills", sa.Column("category", sa.String(length=80), nullable=True))

    # 7. student_skills (may pre-exist)
    if _create_table_if_missing(
        existing_tables,
        "student_skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("proficiency_level", sa.String(length=40), nullable=False, server_default="Intermediate"),
        sa.Column("years_experience", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "skill_id", name="uq_student_skill"),
    ):
        op.create_index("ix_student_skills_student_id", "student_skills", ["student_id"])
        op.create_index("ix_student_skills_skill_id", "student_skills", ["skill_id"])
    else:
        _ensure_column(inspector, "student_skills", sa.Column("years_experience", sa.Float(), nullable=True))

    # 8. projects (may pre-exist)
    if _create_table_if_missing(
        existing_tables,
        "projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=100), nullable=True),
        sa.Column("tech_stack", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("project_url", sa.String(length=500), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_projects_student_id", "projects", ["student_id"])
    else:
        for col in (
            sa.Column("domain", sa.String(length=100), nullable=True),
            sa.Column("tech_stack", sa.String(length=255), nullable=True),
            sa.Column("project_url", sa.String(length=500), nullable=True),
        ):
            _ensure_column(inspector, "projects", col)

    # 9. internships (may pre-exist)
    if _create_table_if_missing(
        existing_tables,
        "internships",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(length=150), nullable=False),
        sa.Column("role_title", sa.String(length=150), nullable=False),
        sa.Column("domain", sa.String(length=100), nullable=True),
        sa.Column("duration_months", sa.Float(), nullable=True),
        sa.Column("stipend_monthly", sa.Float(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_internships_student_id", "internships", ["student_id"])
    else:
        for col in (
            sa.Column("domain", sa.String(length=100), nullable=True),
            sa.Column("stipend_monthly", sa.Float(), nullable=True),
        ):
            _ensure_column(inspector, "internships", col)

    # 10. certifications (may pre-exist)
    if _create_table_if_missing(
        existing_tables,
        "certifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("issuing_organization", sa.String(length=150), nullable=False),
        sa.Column("credential_id", sa.String(length=120), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("skill_area", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_certifications_student_id", "certifications", ["student_id"])
    else:
        _ensure_column(inspector, "certifications", sa.Column("skill_area", sa.String(length=100), nullable=True))

    # 11. companies
    if _create_table_if_missing(
        existing_tables,
        "companies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("industry", sa.String(length=100), nullable=True),
        sa.Column("website", sa.String(length=255), nullable=True),
        sa.Column("location", sa.String(length=150), nullable=True),
        sa.Column("tier", sa.String(length=40), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    ):
        op.create_index("ix_companies_name", "companies", ["name"], unique=True)

    # 12. placement_drives
    if _create_table_if_missing(
        existing_tables,
        "placement_drives",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("drive_title", sa.String(length=200), nullable=False),
        sa.Column("job_role", sa.String(length=150), nullable=False),
        sa.Column("academic_year", sa.String(length=20), nullable=False),
        sa.Column("drive_date", sa.Date(), nullable=True),
        sa.Column("application_deadline", sa.Date(), nullable=True),
        sa.Column("min_cgpa", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_backlogs", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("eligible_branches", sa.String(length=255), nullable=True),
        sa.Column("target_graduation_year", sa.Integer(), nullable=True),
        sa.Column("package_lpa_min", sa.Float(), nullable=True),
        sa.Column("package_lpa_max", sa.Float(), nullable=True),
        sa.Column("job_location", sa.String(length=150), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="Open"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_placement_drives_company_id", "placement_drives", ["company_id"])
        op.create_index("ix_drives_company_year", "placement_drives", ["company_id", "academic_year"])
        op.create_index("ix_placement_drives_status", "placement_drives", ["status"])

    # 13. applications
    if _create_table_if_missing(
        existing_tables,
        "applications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("drive_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="Applied"),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["drive_id"], ["placement_drives.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "drive_id", name="uq_application_student_drive"),
    ):
        op.create_index("ix_applications_student_id", "applications", ["student_id"])
        op.create_index("ix_applications_drive_id", "applications", ["drive_id"])
        op.create_index("ix_applications_status", "applications", ["status"])

    # 14. interview_rounds
    if _create_table_if_missing(
        existing_tables,
        "interview_rounds",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("round_name", sa.String(length=120), nullable=False),
        sa.Column("round_type", sa.String(length=60), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("interviewer_name", sa.String(length=150), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="Scheduled"),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("application_id", "round_number", name="uq_interview_app_round"),
    ):
        op.create_index("ix_interview_rounds_application_id", "interview_rounds", ["application_id"])

    # 15. placement_offers
    if _create_table_if_missing(
        existing_tables,
        "placement_offers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("offered_role", sa.String(length=150), nullable=False),
        sa.Column("ctc_lpa", sa.Float(), nullable=False),
        sa.Column("base_salary_lpa", sa.Float(), nullable=True),
        sa.Column("joining_location", sa.String(length=150), nullable=True),
        sa.Column("offer_date", sa.Date(), nullable=True),
        sa.Column("acceptance_deadline", sa.Date(), nullable=True),
        sa.Column("offer_status", sa.String(length=40), nullable=False, server_default="Offer received"),
        sa.Column("joining_status", sa.String(length=40), nullable=False, server_default="Pending"),
        sa.Column("joining_date", sa.Date(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_placement_offers_application_id", "placement_offers", ["application_id"])
        op.create_index("ix_offers_offer_status", "placement_offers", ["offer_status"])
        op.create_index("ix_offers_joining_status", "placement_offers", ["joining_status"])

    # 16. audit_logs
    if _create_table_if_missing(
        existing_tables,
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    ):
        op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
        op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    # Seed standard roles idempotently
    roles_table = sa.table(
        "roles",
        sa.column("name", sa.String),
        sa.column("description", sa.String),
    )
    existing_roles = {
        row[0] for row in bind.execute(sa.text("SELECT name FROM roles")).fetchall()
    }
    default_roles = [
        ("Administrator", "Full system configuration, user management, and data access"),
        ("Placement Officer", "Manages companies, drives, applications, offers, and analytics"),
        ("Faculty", "Views student academics, eligibility, analytics, and reports"),
        ("Student", "Views and updates own profile, applications, offers, and predictions"),
    ]
    for role_name, desc in default_roles:
        if role_name not in existing_roles:
            bind.execute(roles_table.insert().values(name=role_name, description=desc))


def downgrade() -> None:
    # Non-destructive policy: never drop tables automatically during downgrade
    # unless explicitly handled in controlled dev environments.
    pass
