import logging
import smtplib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db, get_session_local
from ..email_service import send_password_reset_email
from ..models import AuthSession, PasswordResetToken, User
from ..schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserEnvelope,
)
from ..security import (
    RESET_TTL_SECONDS,
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    SlidingWindowRateLimiter,
    clear_session_cookie,
    create_token,
    equalize_password_timing,
    get_client_ip,
    hash_password,
    hash_token,
    normalize_email,
    set_session_cookie,
    validate_request_origin,
    verify_password,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

login_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
signup_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
forgot_password_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=300)
reset_password_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)


def _enforce_rate_limit(limiter: SlidingWindowRateLimiter, key: str) -> None:
    if get_settings().rate_limit_enabled:
        limiter.check(key)


def _deliver_reset_email_or_revoke(email: str, token: str) -> None:
    token_hash = hash_token(token)
    try:
        send_password_reset_email(email, token)
    except (OSError, RuntimeError, smtplib.SMTPException):
        logger.exception("Password reset email delivery failed")
        session_factory = get_session_local()
        with session_factory() as cleanup_db:
            cleanup_db.execute(
                delete(PasswordResetToken).where(
                    PasswordResetToken.token_hash == token_hash
                )
            )
            cleanup_db.commit()


def _prune_expired_tokens(db: Session, now: datetime) -> None:
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at <= now))


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in to continue.")

    now = datetime.now(timezone.utc)
    user = db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_hash == hash_token(token),
            AuthSession.expires_at > now,
        )
    )
    if user is None:
        raise HTTPException(
            status_code=401, detail="Your session has expired. Sign in again."
        )
    return user


@router.post("/signup", response_model=UserEnvelope)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, User]:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    client_ip = get_client_ip(request, settings.trust_proxy_headers)
    _enforce_rate_limit(signup_limiter, f"signup:{client_ip}")

    email = normalize_email(payload.email)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter your name.")

    user = User(name=name, email=email, password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from exc

    now = datetime.now(timezone.utc)
    token = create_token()
    db.add(
        AuthSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
        )
    )
    _prune_expired_tokens(db, now)
    db.commit()
    db.refresh(user)
    set_session_cookie(
        response,
        token,
        request,
        settings.session_cookie_secure,
        settings.trust_proxy_headers,
    )
    return {"user": user}


@router.post("/login", response_model=UserEnvelope)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, User]:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    email = normalize_email(payload.email)
    client_ip = get_client_ip(request, settings.trust_proxy_headers)
    _enforce_rate_limit(login_limiter, f"login:{client_ip}:{email}")

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        equalize_password_timing(payload.password)
        logger.info("Failed login attempt for unknown account from ip=%s", client_ip)
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if not verify_password(payload.password, user.password_hash):
        logger.info("Failed login attempt for user_id=%s from ip=%s", user.id, client_ip)
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    now = datetime.now(timezone.utc)
    token = create_token()
    db.add(
        AuthSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
        )
    )
    _prune_expired_tokens(db, now)
    db.commit()
    set_session_cookie(
        response,
        token,
        request,
        settings.session_cookie_secure,
        settings.trust_proxy_headers,
    )
    return {"user": user}


@router.get("/me", response_model=UserEnvelope)
def current_user(user: User = Depends(get_current_user)) -> dict[str, User]:
    return {"user": user}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(
            delete(AuthSession).where(AuthSession.token_hash == hash_token(token))
        )
        db.commit()
    clear_session_cookie(
        response,
        request,
        settings.session_cookie_secure,
        settings.trust_proxy_headers,
    )
    return {"ok": True}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    if not settings.smtp_host or not settings.smtp_from:
        raise HTTPException(
            status_code=503,
            detail="Password reset email is not configured. Set SMTP_HOST and SMTP_FROM.",
        )

    email = normalize_email(payload.email)
    client_ip = get_client_ip(request, settings.trust_proxy_headers)
    _enforce_rate_limit(forgot_password_limiter, f"forgot:{client_ip}")
    _enforce_rate_limit(forgot_password_limiter, f"forgot_email:{email}")

    user = db.scalar(select(User).where(User.email == email))
    if user is not None:
        now = datetime.now(timezone.utc)
        token = create_token()
        _prune_expired_tokens(db, now)
        db.add(
            PasswordResetToken(
                token_hash=hash_token(token),
                user_id=user.id,
                expires_at=now + timedelta(seconds=RESET_TTL_SECONDS),
            )
        )
        db.commit()
        background_tasks.add_task(_deliver_reset_email_or_revoke, email, token)

    return {
        "message": "If an account exists for that email, a reset link has been sent."
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    client_ip = get_client_ip(request, settings.trust_proxy_headers)
    _enforce_rate_limit(reset_password_limiter, f"reset:{client_ip}")

    now = datetime.now(timezone.utc)
    token_hash = hash_token(payload.token)
    reset_token = db.scalar(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.expires_at > now,
        )
        .with_for_update()
    )
    if reset_token is None:
        raise HTTPException(
            status_code=400, detail="This reset link is invalid or has expired."
        )

    user = db.get(User, reset_token.user_id)
    if user is None:
        db.execute(
            delete(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash
            )
        )
        db.commit()
        raise HTTPException(
            status_code=400, detail="This reset link is invalid or has expired."
        )

    user.password_hash = hash_password(payload.password)
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == reset_token.user_id
        )
    )
    db.execute(delete(AuthSession).where(AuthSession.user_id == reset_token.user_id))
    db.commit()
    logger.info("Password reset completed for user_id=%s", user.id)
    return {"message": "Password updated. Sign in with your new password."}
