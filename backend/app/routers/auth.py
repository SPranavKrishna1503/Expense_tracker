from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserProfile
from app.schemas import AuthResponse, Credentials
from app.security import hash_password, issue_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["authentication"])

_login_attempts: dict[str, list[float]] = {}


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: Credentials, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(payload.password))
    timezone = "Asia/Kolkata"
    if payload.timezone:
        try:
            ZoneInfo(payload.timezone)
            timezone = payload.timezone
        except (ZoneInfoNotFoundError, ValueError):
            pass
    user.profile = UserProfile(timezone=timezone)
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=issue_token(user.id))


@router.post("/login", response_model=AuthResponse)
def login(request: Request, payload: Credentials, db: Session = Depends(get_db)):
    import time

    client = request.client.host if request.client else "unknown"
    now = time.time()
    attempts = [timestamp for timestamp in _login_attempts.get(client, []) if now - timestamp < 60]
    if len(attempts) >= 10:
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")
    attempts.append(now)
    _login_attempts[client] = attempts
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return AuthResponse(access_token=issue_token(user.id))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout():
    # Bearer tokens remain short-lived and are invalidated in the browser on logout.
    return Response(status_code=status.HTTP_204_NO_CONTENT)
