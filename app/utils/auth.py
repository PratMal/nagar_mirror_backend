import secrets
import string
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from app.config import settings

# Tells FastAPI where to look for the token in the request
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def generate_id(length: int = 15) -> str:
    """Generate a random alphanumeric ID — used across all models."""
    alphabet = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password against its hash."""
    return bcrypt.checkpw(plain.encode('utf-8'), hashed.encode('utf-8'))


def create_token(user_id: str, role: str) -> str:
    """Create a JWT token encoding user_id and role."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": user_id,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token. Raises HTTPException if invalid."""
    try:
        payload = jwt.decode(
            token,
            settings.app_secret_key,
            algorithms=[settings.jwt_algorithm]
        )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ------------------------------------------------------------------
# FastAPI Dependencies — inject these into router functions
# ------------------------------------------------------------------

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """
    Dependency that extracts current user from JWT.
    Use in any endpoint that requires authentication.

    Usage in router:
        @router.get("/something")
        async def my_endpoint(current_user: dict = Depends(get_current_user)):
            user_id = current_user["sub"]
            role = current_user["role"]
    """
    return decode_token(token)


async def require_officer(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency that requires officer or supervisor role."""
    if current_user["role"] not in ("officer", "supervisor"):
        raise HTTPException(status_code=403, detail="Officer access required")
    return current_user


async def require_supervisor(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency that requires supervisor role."""
    if current_user["role"] != "supervisor":
        raise HTTPException(status_code=403, detail="Supervisor access required")
    return current_user


async def require_citizen(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency that requires citizen role."""
    if current_user["role"] != "citizen":
        raise HTTPException(status_code=403, detail="Citizen access required")
    return current_user