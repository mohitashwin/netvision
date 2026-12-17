"""User management schemas (FR-N8, ADMIN only)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.modules.auth.schemas import UserOut

RoleName = Literal["ADMIN", "NETWORK_OPERATOR", "VIEWER"]


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-z][a-z0-9_.-]*$")
    password: str = Field(min_length=1, max_length=128)
    role: RoleName
    is_active: bool = True

    @field_validator("password")
    @classmethod
    def _password_length(cls, v: str) -> str:
        min_len = get_settings().min_password_length
        if len(v) < min_len:
            raise ValueError(f"password must be at least {min_len} characters")
        return v


class UserUpdate(BaseModel):
    role: RoleName | None = None
    is_active: bool | None = None


class UserList(BaseModel):
    items: list[UserOut]
    page: int
    page_size: int
    total: int
