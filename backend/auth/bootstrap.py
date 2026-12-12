"""Safe CLI utility to initialize the Administrator user without hardcoded passwords."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[2]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from backend.auth.security import hash_password  # noqa: E402
from database.models import Role, RoleName, User  # noqa: E402
from database.session import SessionLocal  # noqa: E402

DEFAULT_ROLES: list[tuple[str, str]] = [
    (RoleName.ADMIN.value, "Full system configuration, user management, and data access"),
    (RoleName.PLACEMENT_OFFICER.value, "Manages companies, drives, applications, offers, and analytics"),
    (RoleName.FACULTY.value, "Views student academics, eligibility, analytics, and reports"),
    (RoleName.STUDENT.value, "Views and updates own profile, applications, offers, and predictions"),
]


def ensure_roles(db) -> dict[str, Role]:
    """Ensure all 4 RBAC roles exist idempotently."""
    roles_by_name: dict[str, Role] = {}
    for name, desc in DEFAULT_ROLES:
        role = db.query(Role).filter(Role.name == name).first()
        if role is None:
            role = Role(name=name, description=desc)
            db.add(role)
            db.flush()
        roles_by_name[name] = role
    db.commit()
    return roles_by_name


def bootstrap_admin(email: str, full_name: str, password: str) -> User:
    """Create or verify the initial Administrator account safely."""
    with SessionLocal() as db:
        roles = ensure_roles(db)
        existing = db.query(User).filter(User.email == email.strip().lower()).first()
        if existing is not None:
            print(f"[INFO] User '{existing.email}' already exists (role={existing.role.name}).")
            return existing

        admin_user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            role_id=roles[RoleName.ADMIN.value].id,
            is_active=True,
            is_demo=False,
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)
        print(f"[OK] Created Administrator user: {admin_user.email} (id={admin_user.id})")
        return admin_user


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize CampusIQ RBAC roles and Administrator.")
    parser.add_argument("--email", default=os.getenv("BOOTSTRAP_ADMIN_EMAIL", ""))
    parser.add_argument("--name", default=os.getenv("BOOTSTRAP_ADMIN_NAME", "System Administrator"))
    args = parser.parse_args()

    email = args.email.strip() or input("Administrator email: ").strip()
    if not email or "@" not in email:
        print("[ERROR] A valid administrator email is required.")
        return 1

    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    if not password:
        password = getpass.getpass("Enter Administrator password (min 8 chars, hidden): ")
        confirm = getpass.getpass("Confirm Administrator password: ")
        if password != confirm:
            print("[ERROR] Passwords do not match.")
            return 1

    bootstrap_admin(email=email, full_name=args.name, password=password)
    return 0


if __name__ == "__main__":
    sys.exit(main())
