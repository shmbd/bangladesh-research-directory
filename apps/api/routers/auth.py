"""
Authentication & Privileged Admin TOTP MFA Endpoints (/api/v1/auth).
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field

from apps.api.db import db_session
from apps.api.security import (
    PRIVILEGED_ADMIN_ROLES,
    create_access_token,
    enforce_public_rate_limit,
    generate_totp_secret,
    get_current_user,
    get_totp_provisioning_uri,
    hash_password,
    verify_password,
    verify_totp_code,
)

router = APIRouter(prefix="/auth", tags=["Authentication & MFA"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    otp_code: str | None = None


class MfaVerifyRequest(BaseModel):
    otp_code: str = Field(..., min_length=6, max_length=8)


class RegisterResearcherAccountRequest(BaseModel):
    full_name: str = Field(..., min_length=3, max_length=200)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


@router.post("/login", dependencies=[Depends(enforce_public_rate_limit)])
def login(payload: LoginRequest, request: Request) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, email, password_hash, full_name, role,
                       mfa_enabled, mfa_secret, is_active,
                       managed_institution_id, claimed_researcher_id
                FROM users
                WHERE LOWER(email) = LOWER(%s)
                LIMIT 1;
                """,
                (payload.email.strip(),),
            )
            user = cur.fetchone()
            if not user or not user["is_active"] or not verify_password(payload.password, user["password_hash"]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password.",
                )

            mfa_verified = False
            if user["mfa_enabled"]:
                if not payload.otp_code:
                    return {
                        "mfa_required": True,
                        "access_token": None,
                        "message": "Enter your 6-digit authenticator (TOTP) code to complete privileged sign-in.",
                    }
                if not verify_totp_code(user["mfa_secret"], payload.otp_code):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid two-factor authentication code.",
                    )
                mfa_verified = True

            cur.execute("UPDATE users SET last_login_at = NOW() WHERE id = %s;", (user["id"],))
            cur.execute(
                """
                INSERT INTO audit_logs (actor_user_id, actor_email, actor_role, action, entity_type, entity_id, ip_address, metadata)
                VALUES (%s, %s, %s, 'auth.login', 'user', %s, %s, %s::jsonb);
                """,
                (
                    user["id"],
                    user["email"],
                    user["role"],
                    str(user["id"]),
                    request.client.host if request.client else None,
                    json.dumps({"mfa_verified": mfa_verified}),
                ),
            )
        conn.commit()

    token = create_access_token(
        user_id=str(user["id"]),
        email=user["email"],
        role=user["role"],
        mfa_verified=mfa_verified,
    )
    return {
        "mfa_required": False,
        "access_token": token,
        "token_type": "bearer",
        "mfa_enrollment_recommended": (user["role"] in PRIVILEGED_ADMIN_ROLES and not user["mfa_enabled"]),
        "user": {
            "id": str(user["id"]),
            "email": user["email"],
            "full_name": user["full_name"],
            "role": user["role"],
            "mfa_enabled": user["mfa_enabled"],
            "managed_institution_id": str(user["managed_institution_id"]) if user["managed_institution_id"] else None,
            "claimed_researcher_id": str(user["claimed_researcher_id"]) if user["claimed_researcher_id"] else None,
        },
    }


@router.get("/me")
def me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": current_user}


@router.post("/mfa/setup")
def setup_mfa(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    secret = generate_totp_secret()
    uri = get_totp_provisioning_uri(current_user["email"], secret)
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE users SET mfa_secret = %s WHERE id = %s;", (secret, current_user["id"]))
        conn.commit()
    return {
        "secret": secret,
        "provisioning_uri": uri,
        "instructions": "Add this secret or provisioning URI to your authenticator app (Google Authenticator, Authy, 1Password), then verify with a 6-digit code at POST /api/v1/auth/mfa/enable.",
    }


@router.post("/mfa/enable")
def enable_mfa(
    payload: MfaVerifyRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT mfa_secret FROM users WHERE id = %s;", (current_user["id"],))
            row = cur.fetchone()
            if not row or not row["mfa_secret"]:
                raise HTTPException(status_code=400, detail="Run MFA setup first.")
            if not verify_totp_code(row["mfa_secret"], payload.otp_code):
                raise HTTPException(status_code=400, detail="Invalid 6-digit verification code.")
            cur.execute(
                "UPDATE users SET mfa_enabled = TRUE, mfa_verified_at = NOW() WHERE id = %s;",
                (current_user["id"],),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (actor_user_id, actor_email, actor_role, action, entity_type, entity_id)
                VALUES (%s, %s, %s, 'auth.mfa_enabled', 'user', %s);
                """,
                (current_user["id"], current_user["email"], current_user["role"], current_user["id"]),
            )
        conn.commit()

    upgraded_token = create_access_token(
        user_id=current_user["id"],
        email=current_user["email"],
        role=current_user["role"],
        mfa_verified=True,
    )
    return {"mfa_enabled": True, "access_token": upgraded_token}


@router.post("/register-researcher", dependencies=[Depends(enforce_public_rate_limit)])
def register_researcher_account(payload: RegisterResearcherAccountRequest) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s);", (payload.email.strip(),))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            pw_hash = hash_password(payload.password)
            cur.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role, is_active)
                VALUES (%s, %s, %s, 'researcher', TRUE)
                RETURNING id, email, full_name, role;
                """,
                (payload.email.strip().lower(), pw_hash, payload.full_name.strip()),
            )
            u = cur.fetchone()
        conn.commit()
    token = create_access_token(user_id=str(u["id"]), email=u["email"], role=u["role"], mfa_verified=False)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": str(u["id"]), "email": u["email"], "full_name": u["full_name"], "role": u["role"]},
    }
