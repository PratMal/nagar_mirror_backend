from pydantic import BaseModel, Field, EmailStr
from typing import Optional, Literal


# ------------------------------------------------------------------
# REQUEST SCHEMAS
# ------------------------------------------------------------------

class LoginRequest(BaseModel):
    """POST /api/auth/login"""
    email: EmailStr
    password: str = Field(..., min_length=6)


class RegisterRequest(BaseModel):
    """POST /api/auth/register (for seeding/testing)"""
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Literal["citizen", "officer", "supervisor"] = Field(default="citizen")
    ward_id: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None  # for officers


# ------------------------------------------------------------------
# RESPONSE SCHEMAS
# ------------------------------------------------------------------

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str
    name: str


class UserResponse(BaseModel):
    """GET /api/auth/me"""
    user_id: str
    name: str
    email: str
    role: str
    ward_id: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    prevention_credits: float = 0.0
    is_active: bool = True

    class Config:
        from_attributes = True
