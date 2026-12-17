"""User management endpoints — ADMIN only (FR-N8)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.users import service
from app.modules.users.schemas import UserCreate, UserList, UserOut, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])
admin_only = require_permission("users:manage")


@router.get("", response_model=UserList)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = Query(None, max_length=64),
    sort: Literal["username", "created_at", "id"] = Query("username"),
    order: Literal["asc", "desc"] = Query("asc"),
    _: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserList:
    return await service.list_users(
        session, page=page, page_size=page_size, search=search, sort=sort, order=order
    )


@router.post("", response_model=UserOut, status_code=201)
async def create_user(
    body: UserCreate,
    request: Request,
    actor: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return await service.create_user(session, request, body, actor)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    body: UserUpdate,
    request: Request,
    actor: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return await service.update_user(session, request, user_id, body, actor)


@router.delete("/{user_id}", status_code=204)
async def delete_user(
    user_id: int,
    request: Request,
    actor: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_user(session, request, user_id, actor)
