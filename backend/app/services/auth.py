"""Registration, login, refresh-token rotation, logout and password change."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, Unauthorized
from app.core.rate_limit import LoginRateLimiter
from app.core.security import create_access_token, hash_password, hash_token, new_refresh_token, verify_password
from app.core.timeutils import utcnow
from app.models import RefreshToken, User
from app.schemas.auth import ChangePasswordIn, LoginIn, RegisterIn, UserUpdateIn

settings = get_settings()
login_limiter = LoginRateLimiter(settings.login_rate_limit, settings.login_rate_window_sec)


@dataclass
class IssuedTokens:
    user: User
    access_token: str
    refresh_token: str


def find_user_by_email(db: Session, email: str) -> User | None:
    # lower(email) = lower(:email) использует уникальный индекс ux_users_email_lower
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def issue_tokens(db: Session, user: User, user_agent: str | None) -> IssuedTokens:
    raw = new_refresh_token()
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        user_agent=(user_agent or "")[:300] or None,
    ))
    db.flush()
    return IssuedTokens(user, create_access_token(user), raw)


def register(db: Session, data: RegisterIn, user_agent: str | None) -> IssuedTokens:
    if find_user_by_email(db, data.email):
        raise Conflict("An account with this email already exists", code="email_taken")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role="student",
        sat_date=data.sat_date,
        current_score=data.current_score,
        target_score=data.target_score,
        goal_text=data.goal_text,
        timezone=data.timezone,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()
    db.refresh(user)
    return issue_tokens(db, user, user_agent)


def login(db: Session, data: LoginIn, client_ip: str, user_agent: str | None) -> IssuedTokens:
    key = f"{client_ip}:{data.email.lower()}"
    login_limiter.check(key)
    user = find_user_by_email(db, data.email)
    if user is None or not verify_password(data.password, user.password_hash):
        login_limiter.record_failure(key)
        raise Unauthorized("Invalid email or password", code="invalid_credentials")
    if not user.is_active:
        raise Forbidden("This account has been deactivated", code="account_deactivated")
    login_limiter.reset(key)
    user.last_login_at = utcnow()
    return issue_tokens(db, user, user_agent)


def rotate_refresh_token(db: Session, raw_token: str | None, user_agent: str | None) -> IssuedTokens:
    """Each refresh token works once: it is revoked and a new one is issued (rotation)."""
    if not raw_token:
        raise Unauthorized("No refresh token", code="no_refresh_token")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if token is None:
        raise Unauthorized("Invalid refresh token", code="invalid_refresh_token")
    if token.revoked_at is not None:
        # Отозванный токен прислали снова — возможно, его украли. Отзываем все токены пользователя.
        revoke_all_tokens(db, token.user_id)
        db.commit()
        raise Unauthorized("Refresh token was already used", code="refresh_token_reused")
    if token.expires_at <= utcnow():
        raise Unauthorized("Refresh token expired", code="refresh_token_expired")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("User not found or deactivated")
    token.revoked_at = utcnow()
    return issue_tokens(db, user, user_agent)


def revoke_all_tokens(db: Session, user_id: int, except_hash: str | None = None) -> None:
    stmt = (update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow()))
    if except_hash:
        stmt = stmt.where(RefreshToken.token_hash != except_hash)
    db.execute(stmt)


def logout(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    db.execute(update(RefreshToken)
               .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


def update_profile(db: Session, user: User, data: UserUpdateIn) -> User:
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "full_name" and value is not None:
            value = value.strip()
        setattr(user, field, value)
    db.flush()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, data: ChangePasswordIn, current_raw_token: str | None) -> None:
    if not verify_password(data.current_password, user.password_hash):
        raise Unauthorized("Current password is incorrect", code="invalid_credentials")
    user.password_hash = hash_password(data.new_password)
    # Все остальные сеансы (другие браузеры) выходят из аккаунта.
    revoke_all_tokens(db, user.id, except_hash=hash_token(current_raw_token) if current_raw_token else None)
