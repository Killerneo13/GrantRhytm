from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator, model_validator

from app.core.timeutils import is_valid_timezone
from app.schemas.common import ApiModel

Score = Field(default=None, ge=400, le=1600, multiple_of=10)
Password = Field(min_length=8, max_length=72, description="8–72 characters (bcrypt limit)")


def _check_password_strength(value: str) -> str:
    if len(value.encode("utf-8")) > 72:
        raise ValueError("password is too long")
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("password must contain letters and digits")
    return value


class RegisterIn(ApiModel):
    email: EmailStr
    password: str = Password
    full_name: str = Field(min_length=1, max_length=100)
    sat_date: date | None = None
    current_score: int | None = Score
    target_score: int | None = Score
    goal_text: str | None = Field(default=None, max_length=200)
    timezone: str = "Asia/Almaty"

    _pw = field_validator("password")(_check_password_strength)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("full name must not be empty")
        return value.strip()

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        if not is_valid_timezone(value):
            raise ValueError("unknown time zone")
        return value


class LoginIn(ApiModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserOut(ApiModel):
    id: int
    email: str
    full_name: str
    role: Literal["student", "admin"]
    current_score: int | None
    target_score: int | None
    sat_date: date | None
    goal_text: str | None
    timezone: str
    xp: int
    created_at: datetime


class TokenOut(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="seconds")
    user: UserOut


class UserUpdateIn(ApiModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=100)
    sat_date: date | None = None
    current_score: int | None = Score
    target_score: int | None = Score
    goal_text: str | None = Field(default=None, max_length=200)
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        if value is not None and not is_valid_timezone(value):
            raise ValueError("unknown time zone")
        return value


class ChangePasswordIn(ApiModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Password

    _pw = field_validator("new_password")(_check_password_strength)

    @model_validator(mode="after")
    def different(self) -> "ChangePasswordIn":
        if self.current_password == self.new_password:
            raise ValueError("new password must differ from the current one")
        return self
