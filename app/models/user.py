from sqlalchemy import Column, String, Enum, Boolean, DateTime, Float
from sqlalchemy.sql import func
import enum
from app.database import Base
 
 
class UserRole(str, enum.Enum):
    citizen = "citizen"
    officer = "officer"
    supervisor = "supervisor"
 
 
class User(Base):
    __tablename__ = "users"
 
    user_id = Column(String(15), primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.citizen)
    ward_id = Column(String(15), nullable=True)      # citizens may not have a ward
    phone = Column(String(15), nullable=True)
    is_active = Column(Boolean, default=True)
 
    # Officer-specific fields (null for citizens)
    department = Column(String(100), nullable=True)
    prevention_credits = Column(Float, default=0.0)  # earned by acting on Strike List
 
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
 
    def __repr__(self):
        return f"<User {self.user_id} | {self.role} | {self.email}>"
 