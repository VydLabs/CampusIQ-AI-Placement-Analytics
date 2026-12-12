"""FastAPI authentication and RBAC authorization dependencies."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from backend.auth.security import decode_access_token
from database.models import RoleName, User
from database.session import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT and load the active User with Role."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = int(payload["uid"])
    except (ValueError, KeyError, TypeError):
        raise credentials_exc

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.student_profile))
        .filter(User.id == user_id)
        .first()
    )
    if user is None or not user.is_active:
        raise credentials_exc
    return user


def require_roles(*allowed_roles: RoleName | str) -> Callable[[User], User]:
    """Dependency factory enforcing that the authenticated user has an allowed role."""
    allowed_names = {r.value if isinstance(r, RoleName) else str(r) for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name if current_user.role else ""
        if role_name not in allowed_names:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role_name}' is not authorized for this resource.",
            )
        return current_user

    return _checker


def ensure_student_access(current_user: User, target_student_id: int) -> None:
    """Ensure Student-role users can only access their own student record."""
    role_name = current_user.role.name if current_user.role else ""
    if role_name == RoleName.STUDENT.value:
        own_id = current_user.student_profile.id if current_user.student_profile else None
        if own_id != target_student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students may only access their own profile and records.",
            )
