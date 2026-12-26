from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import get_settings
from app.core.rate_limiter import limiter
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database.connection import get_db
from app.schemas.models import (
    AuthTokenResponse,
    ProfileUpdateRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_response(doc: Dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=doc["id"],
        full_name=doc["full_name"],
        email=doc["email"],
        created_at=doc["created_at"],
        role=doc.get("role", "user"),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().RATE_LIMIT_AUTH)
async def register(request: Request, payload: UserRegisterRequest):
    db = await get_db()
    email_norm = payload.email.strip().lower()
    existing = await db.users.find_one({"email": email_norm})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = datetime.now(timezone.utc).isoformat()
    user_id = str(uuid.uuid4())
    user_doc = {
        "id": user_id,
        "full_name": payload.full_name.strip(),
        "email": email_norm,
        "password_hash": hash_password(payload.password),
        "role": "user",
        "created_at": now,
        "updated_at": now,
    }
    await db.users.insert_one(user_doc)
    await db.activity_logs.insert_one(
        {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "action": "account_created",
            "title": "Created KNOVI-AI workspace",
            "metadata": {},
            "created_at": now,
        }
    )

    token, expires_in = create_access_token(user_id, email_norm)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_user_response(user_doc),
    )


@router.post("/login", response_model=AuthTokenResponse)
@limiter.limit(get_settings().RATE_LIMIT_AUTH)
async def login(request: Request, payload: UserLoginRequest):
    db = await get_db()
    email_norm = payload.email.strip().lower()
    user_doc = await db.users.find_one({"email": email_norm})
    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token, expires_in = create_access_token(user_doc["id"], email_norm)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_user_response(user_doc),
    )


@router.get("/me", response_model=UserResponse)
async def me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return _to_user_response(current_user)


@router.put("/me", response_model=UserResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    now = datetime.now(timezone.utc).isoformat()
    await db.users.update_one(
        {"id": current_user["id"]},
        {"$set": {"full_name": payload.full_name.strip(), "updated_at": now}},
    )
    updated = await db.users.find_one({"id": current_user["id"]})
    return _to_user_response(updated)


@router.post("/logout")
async def logout(current_user: Dict[str, Any] = Depends(get_current_user)):
    return {"message": "Signed out successfully.", "user_id": current_user["id"]}
