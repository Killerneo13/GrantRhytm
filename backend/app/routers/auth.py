from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.auth import ChangePasswordIn, LoginIn, RegisterIn, TokenOut, UserOut, UserUpdateIn
from app.schemas.common import Message
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


def _token_response(response: Response, issued: auth_service.IssuedTokens) -> TokenOut:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=issued.refresh_token,
        max_age=settings.refresh_token_days * 24 * 3600,
        httponly=True,                     # JavaScript не может прочитать cookie → XSS не украдёт токен
        secure=settings.cookie_secure,
        samesite="lax",
        path=settings.refresh_cookie_path,  # cookie уходит только на /api/v1/auth/*
    )
    return TokenOut(access_token=issued.access_token, expires_in=settings.access_token_minutes * 60,
                    user=UserOut.model_validate(issued.user))


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED,
             summary="Create a student account (with onboarding answers) and log in")
def register(data: RegisterIn, request: Request, response: Response, db: DbSession) -> TokenOut:
    return _token_response(response, auth_service.register(db, data, request.headers.get("user-agent")))


@router.post("/login", response_model=TokenOut, summary="Log in with email and password",
             description="Returns a 30-minute access token and sets the refresh token as an httpOnly cookie. "
                         "Too many failed attempts from one IP for one email → 429.")
def login(data: LoginIn, request: Request, response: Response, db: DbSession) -> TokenOut:
    issued = auth_service.login(db, data, _client_ip(request), request.headers.get("user-agent"))
    return _token_response(response, issued)


@router.post("/refresh", response_model=TokenOut, summary="Get a new access token using the refresh cookie",
             description="The refresh token is rotated: the old one is revoked, a new cookie is set.")
def refresh(request: Request, response: Response, db: DbSession) -> TokenOut:
    issued = auth_service.rotate_refresh_token(db, request.cookies.get(settings.refresh_cookie_name),
                                               request.headers.get("user-agent"))
    return _token_response(response, issued)


@router.post("/logout", response_model=Message, summary="Revoke the refresh token and clear the cookie")
def logout(request: Request, response: Response, db: DbSession) -> Message:
    auth_service.logout(db, request.cookies.get(settings.refresh_cookie_name))
    response.delete_cookie(settings.refresh_cookie_name, path=settings.refresh_cookie_path)
    return Message(message="Logged out")


@router.get("/me", response_model=UserOut, summary="Current user profile")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut, summary="Update goal, SAT date, scores, time zone or name")
def update_me(data: UserUpdateIn, user: CurrentUser, db: DbSession) -> UserOut:
    return UserOut.model_validate(auth_service.update_profile(db, user, data))


@router.post("/change-password", response_model=Message,
             summary="Change password (other sessions are logged out)")
def change_password(data: ChangePasswordIn, request: Request, user: CurrentUser, db: DbSession) -> Message:
    auth_service.change_password(db, user, data, request.cookies.get(settings.refresh_cookie_name))
    return Message(message="Password changed")
