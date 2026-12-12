"""Authentication, registration, and user role management service."""

from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from backend.auth.bootstrap import ensure_roles
from backend.auth.security import create_access_token, hash_password, verify_password
from backend.config import settings
from backend.exceptions import AppError, ConflictError, NotFoundError
from backend.repositories.base import record_audit_log
from backend.schemas.auth import RoleUpdateRequest, TokenResponse, UserRead, UserRegisterRequest
from database.models import Role, User


def to_user_read(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role_name=user.role.name if user.role else "",
        is_active=user.is_active,
        is_demo=user.is_demo,
        student_id=user.student_profile.id if user.student_profile else None,
        created_at=user.created_at,
    )


def authenticate_user(db: Session, email: str, password: str) -> TokenResponse:
    """Verify credentials and issue a signed JWT."""
    normalized_email = email.strip().lower()
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.student_profile))
        .filter(User.email == normalized_email)
        .first()
    )
    if user is None or not verify_password(password, user.password_hash):
        raise AppError("Invalid email or password.", status_code=401)
    if not user.is_active:
        raise AppError("User account is inactive.", status_code=403)

    token = create_access_token(
        subject=user.email,
        role=user.role.name,
        user_id=user.id,
    )
    record_audit_log(db, user_id=user.id, action="USER_LOGIN", resource_type="user", resource_id=user.id)
    db.commit()

    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=to_user_read(user),
    )


def register_user(db: Session, payload: UserRegisterRequest, actor_id: int | None = None) -> UserRead:
    """Create a new user with a securely hashed password."""
    roles = ensure_roles(db)
    normalized_email = payload.email.strip().lower()
    if db.query(User).filter(User.email == normalized_email).first():
        raise ConflictError(f"Email '{normalized_email}' is already registered.")

    role = roles.get(payload.role_name.value)
    if role is None:
        raise NotFoundError(f"Role '{payload.role_name.value}' not found.")

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
        is_demo=payload.is_demo,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        user_id=actor_id or user.id,
        action="USER_CREATED",
        resource_type="user",
        resource_id=user.id,
        details={"role": role.name},
    )
    db.commit()
    db.refresh(user)
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.student_profile))
        .filter(User.id == user.id)
        .one()
    )
    return to_user_read(user)


def list_users(db: Session) -> list[UserRead]:
    users = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.student_profile))
        .order_by(User.id.asc())
        .all()
    )
    return [to_user_read(u) for u in users]


def update_user_role(
    db: Session,
    target_user_id: int,
    payload: RoleUpdateRequest,
    actor_id: int,
) -> UserRead:
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.student_profile))
        .filter(User.id == target_user_id)
        .first()
    )
    if user is None:
        raise NotFoundError("User not found.")

    role = db.query(Role).filter(Role.name == payload.role_name.value).first()
    if role is None:
        raise NotFoundError(f"Role '{payload.role_name.value}' not found.")

    user.role_id = role.id
    if payload.is_active is not None:
        user.is_active = payload.is_active

    record_audit_log(
        db,
        user_id=actor_id,
        action="USER_ROLE_UPDATED",
        resource_type="user",
        resource_id=user.id,
        details={"new_role": role.name, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return to_user_read(user)
