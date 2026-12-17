"""Auth endpoints: login, refresh, logout, me (ARCHITECTURE §11)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.config import get_settings
from app.core.security import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.db.session import get_session
from app.modules.auth.dependencies import CurrentUser, get_current_user
from app.modules.auth.schemas import LoginRequest, MeResponse, TokenResponse, UserOut
from app.modules.auth.service import perform_login, perform_logout, perform_refresh

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.refresh_token_days * 86400,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    """Authenticate with username/password; refresh token is set as a cookie."""
    token, raw_refresh = await perform_login(session, request, body)
    _set_refresh_cookie(response, raw_refresh)
    return token


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    """Rotate the refresh cookie and issue a new access token."""
    token, raw_refresh = await perform_refresh(session, request)
    _set_refresh_cookie(response, raw_refresh)
    return token


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Revoke the refresh token and clear the cookie (idempotent)."""
    await perform_logout(session, request)
    response.delete_cookie(REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH)
    return {"status": "logged_out"}


@router.get("/me", response_model=MeResponse)
async def me(user: CurrentUser = Depends(get_current_user)) -> MeResponse:
    """Current identity plus the server-side permission list for this role."""
    return MeResponse(
        user=UserOut(
            id=user.id,
            username=user.username,
            role=user.role,
            is_active=user.is_active,
        ),
        permissions=sorted(user.permissions),
    )
