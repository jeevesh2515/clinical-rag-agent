"""Pydantic models for authentication and user profile."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class UserRole(str, Enum):
    clinician = "clinician"
    patient = "patient"
    admin = "admin"
    care_coordinator = "care_coordinator"


class UserPublic(BaseModel):
    """Public-facing user model — never exposes hashed_password."""
    id: str = Field(..., description="Unique identifier for the user")
    username: str = Field(..., description="Username for login")
    email: str = Field(..., description="User's email address")
    roles: list[UserRole] = Field(default_factory=list, description="List of roles assigned to the user")
    is_active: bool = Field(True, description="Whether the user account is active")
    full_name: str | None = Field(None, description="Display name (optional)")
    primary_role: str = Field("patient", description="Primary role used for routing and gating")
    date_of_birth: str | None = Field(None, description="Date of birth (YYYY-MM-DD, patient profiles)")
    notes: str | None = Field(None, description="Free-form profile notes")
    health_vitals: dict | None = Field(None, description="Persisted health vitals (BMI, SBP, DBP, height, weight)")
    created_at: str | None = Field(None, description="Account creation timestamp (ISO-8601)")


class User(BaseModel):
    """Internal user model — includes hashed_password for auth logic."""
    id: str = Field(..., description="Unique identifier for the user")
    username: str = Field(..., description="Username for login")
    email: str = Field(..., description="User's email address")
    hashed_password: str = Field(..., description="Hashed password for security")
    roles: list[UserRole] = Field(default_factory=list, description="List of roles assigned to the user")
    is_active: bool = Field(True, description="Whether the user account is active")
    full_name: str | None = Field(None, description="Display name (optional)")
    primary_role: str = Field("patient", description="Primary role used for routing and gating")
    date_of_birth: str | None = Field(None, description="Date of birth (YYYY-MM-DD, patient profiles)")
    notes: str | None = Field(None, description="Free-form profile notes")
    health_vitals: dict | None = Field(None, description="Persisted health vitals")
    created_at: str | None = Field(None, description="Account creation timestamp (ISO-8601)")


class UserInDB(User):
    """Alias kept for backward compatibility with existing imports."""


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    username: str | None = None


class RegisterUser(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, description="Desired username")
    email: EmailStr = Field(..., description="User's email address")
    password: str = Field(..., min_length=8, max_length=72, description="Desired password (8-72 chars; bcrypt limit)")
    full_name: str | None = Field(None, max_length=255)
    role: UserRole = Field(
        UserRole.patient,
        description="Whether this account is a patient or a clinician. Determines UI gating.",
    )


class LoginUser(BaseModel):
    username: str
    password: str


class UserUpdate(BaseModel):
    """Partial update for the /users/me PUT endpoint."""
    full_name: str | None = Field(None, max_length=255)
    email: EmailStr | None = None
    date_of_birth: str | None = Field(None, description="YYYY-MM-DD")
    notes: str | None = None
    health_vitals: dict | None = Field(None, description="Health vitals object to store in database")