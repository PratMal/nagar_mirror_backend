from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.utils.auth import get_current_user
from app.schemas.auth import (
    LoginRequest, LoginResponse,
    RegisterRequest, UserResponse,
)
from app.services import auth_service

router = APIRouter()


# ------------------------------------------------------------------
# POST /api/auth/login — Authenticate and get JWT
# ------------------------------------------------------------------

@router.post("/login", response_model=LoginResponse)
async def login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate with email and password.
    Returns JWT token with role encoded.
    """
    result = await auth_service.login_user(
        db=db,
        email=data.email,
        password=data.password,
    )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return result


# ------------------------------------------------------------------
# GET /api/auth/me — Get current user info
# ------------------------------------------------------------------

@router.get("/me", response_model=UserResponse)
async def get_me(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Get current authenticated user's profile.
    """
    user = await auth_service.get_user_by_id(
        db=db,
        user_id=current_user["sub"],
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


# ------------------------------------------------------------------
# POST /api/auth/register — Create new user (for seeding/testing)
# ------------------------------------------------------------------

@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user. 
    In production, citizen registration would have additional verification.
    For hackathon demo, this allows easy user creation.
    """
    # Check if email already exists
    from sqlalchemy import select
    from app.models.user import User

    existing = await db.execute(
        select(User).where(User.email == data.email)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = await auth_service.register_user(db=db, data=data)

    return UserResponse(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role=user.role.value,
        ward_id=user.ward_id,
        phone=user.phone,
        department=user.department,
        prevention_credits=user.prevention_credits or 0.0,
        is_active=user.is_active,
    )
