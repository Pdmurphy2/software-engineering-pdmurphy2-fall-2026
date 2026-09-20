"""Request/response models for /api/v1/auth/* (docs/design.md §7.2)."""

import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    # unconstrained str would let "" hash and store successfully -- 8 is a
    # baseline, not a real complexity policy (out of scope for this project)
    password: str = Field(min_length=8)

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
