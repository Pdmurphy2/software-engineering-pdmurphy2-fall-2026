"""Request/response models for /api/v1/auth/* (docs/design.md §7.2)."""

import uuid

from pydantic import BaseModel, EmailStr, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str

    # without this, "Pat@x.com" and "pat@x.com" register as two accounts
    # and a same-address-different-case login 401s
    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
