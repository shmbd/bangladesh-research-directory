"""
Security, JWT Authentication, Role-Based Access Control (7 Roles),
TOTP Multi-Factor Authentication (MFA), and Sliding-Window Rate Limiting.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import bcrypt
import pyotp
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from apps.api.config import get_settings
from apps.api.db import db_session

bearer_scheme = HTTPBearer(auto_error=False)

PRIVILEGED_ADMIN_ROLES = {
    "super_admin",
    "data_admin",
    "verification_editor",
    "institution_manager",
    "content_editor",
}


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_provisioning_uri(email: str, secret: str) -> str:
    return pyotp.totp.TOTP(secret).provisioning_uri(
        name=email,
        issuer_name="Bangladesh Research Directory",
    )


def verify_totp_code(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(code.strip(), valid_window=1))


def create_access_token(
    user_id: str,
    email: str,
    role: str,
    mfa_verified: bool = False,
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.access_token_expire_minutes
    )
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "mfa_verified": mfa_verified,
        "exp": exp,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
        )
    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.") from exc

    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, email, full_name, role, managed_institution_id,
                       claimed_researcher_id, mfa_enabled, is_active
                FROM users WHERE id = %s;
                """,
                (user_id,),
            )
            user = cur.fetchone()
    if not user or not user["is_active"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive or not found.")

    user_dict = dict(user)
    user_dict["id"] = str(user_dict["id"])
    user_dict["mfa_verified_in_session"] = bool(payload.get("mfa_verified", False))
    return user_dict


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    def dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user['role']}' is not authorized for this resource.",
            )
        settings = get_settings()
        # Enforce MFA verification when an account has enabled MFA
        if settings.require_admin_mfa and user.get("mfa_enabled") and not user.get("mfa_verified_in_session"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Multi-factor authentication (TOTP) verification required for this session.",
            )
        return user

    return dependency


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        dq = self._buckets[key]
        while dq and now - dq[0] > window_seconds:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry after a short pause.",
            )
        dq.append(now)


rate_limiter = SlidingWindowRateLimiter()


def enforce_public_rate_limit(request: Request) -> None:
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    is_write = request.method in ("POST", "PUT", "PATCH", "DELETE")
    limit = settings.write_rate_limit_per_minute if is_write else settings.public_rate_limit_per_minute
    bucket_key = f"{client_ip}:{'w' if is_write else 'r'}"
    rate_limiter.check(bucket_key, limit=limit)


def bootstrap_default_admin() -> None:
    """
    Creates the initial Super Administrator account from environment variables
    if no `super_admin` exists yet in `users`.
    """
    settings = get_settings()
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE role = 'super_admin' LIMIT 1;")
            if cur.fetchone():
                return
            pw_hash = hash_password(settings.bootstrap_admin_password)
            cur.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role, is_active)
                VALUES (%s, %s, 'BRD National Super Administrator', 'super_admin', TRUE)
                ON CONFLICT (email) DO NOTHING;
                """,
                (settings.bootstrap_admin_email.lower().strip(), pw_hash),
            )
        conn.commit()
