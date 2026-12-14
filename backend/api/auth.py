"""Authentication and RBAC user management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user, require_roles
from backend.schemas.auth import (
    LoginRequest,
    PublicRegisterRequest,
    RoleUpdateRequest,
    TokenResponse,
    UserRead,
    UserRegisterRequest,
)
from backend.services.auth_service import (
    authenticate_user,
    list_users,
    register_user,
    to_user_read,
    update_user_role,
)
from database.models import RoleName, User
from database.session import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return authenticate_user(db, email=payload.email, password=payload.password)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def public_register(
    payload: PublicRegisterRequest,
    db: Session = Depends(get_db),
) -> UserRead:
    """Register a new public account with the Student role."""
    student_payload = UserRegisterRequest(
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role_name=RoleName.STUDENT,
        is_demo=False,
    )
    return register_user(db, student_payload)



@router.post("/token", response_model=TokenResponse)
def login_form(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """OAuth2-compatible form login for OpenAPI / Swagger UI."""
    return authenticate_user(db, email=form_data.username, password=form_data.password)


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)) -> UserRead:
    return to_user_read(current_user)


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN)),
) -> UserRead:
    return register_user(db, payload, actor_id=current_user.id)


@router.get("/users", response_model=list[UserRead])
def get_all_users(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN)),
) -> list[UserRead]:
    return list_users(db)


@router.patch("/users/{user_id}/role", response_model=UserRead)
def patch_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN)),
) -> UserRead:
    return update_user_role(db, user_id, payload, actor_id=current_user.id)
