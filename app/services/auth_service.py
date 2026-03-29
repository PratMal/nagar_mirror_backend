from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.user import User, UserRole
from app.schemas.auth import RegisterRequest, LoginResponse, UserResponse
from app.utils.auth import hash_password, verify_password, create_token, generate_id


async def register_user(
    db: AsyncSession,
    data: RegisterRequest,
) -> User:
    """
    Create a new user. Used for seeding test data and citizen signup.
    """
    user_id = generate_id()

    user = User(
        user_id=user_id,
        name=data.name,
        email=data.email,
        hashed_password=hash_password(data.password),
        role=UserRole(data.role),
        ward_id=data.ward_id,
        phone=data.phone,
        department=data.department,
    )

    db.add(user)
    await db.flush()

    return user


async def login_user(
    db: AsyncSession,
    email: str,
    password: str,
) -> LoginResponse | None:
    """
    Authenticate user and return JWT token.
    Returns None if credentials are invalid.
    """
    result = await db.execute(
        select(User).where(User.email == email)
    )
    user = result.scalar_one_or_none()

    if not user:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    if not user.is_active:
        return None

    token = create_token(user.user_id, user.role.value)

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.user_id,
        role=user.role.value,
        name=user.name,
    )


async def get_user_by_id(
    db: AsyncSession,
    user_id: str,
) -> UserResponse | None:
    """
    Get user details by ID.
    """
    result = await db.execute(
        select(User).where(User.user_id == user_id)
    )
    user = result.scalar_one_or_none()

    if not user:
        return None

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
