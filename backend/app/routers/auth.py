from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Profile, RefreshToken, User, utcnow
from ..schemas import GoogleIn, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, hash_token, new_refresh_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
COOKIE = "ejm_refresh"


def _issue(db: Session, user: User, response: Response) -> TokenOut:
    raw, hashed = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=hashed, expires_at=utcnow() + timedelta(days=settings.refresh_token_days)))
    db.commit()
    response.set_cookie(
        COOKIE, raw, httponly=True, secure=settings.cookie_secure, samesite="lax",
        max_age=settings.refresh_token_days * 86400, path=settings.cookie_path,
    )
    return TokenOut(access_token=create_access_token(user.id))


def _new_user(db: Session, **kwargs) -> User:
    user = User(**kwargs)
    user.profile = Profile(skills=[], languages=[], countries=[])
    db.add(user)
    db.commit()
    return user


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is closed")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = _new_user(db, email=body.email.lower(), password_hash=hash_password(body.password), name=body.name)
    return _issue(db, user, response)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _issue(db, user, response)


@router.post("/google", response_model=TokenOut)
def google_login(body: GoogleIn, response: Response, db: Session = Depends(get_db)):
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Google login is not configured")
    try:
        info = google_id_token.verify_oauth2_token(body.id_token, google_requests.Request(), settings.google_client_id)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token")
    if not info.get("email_verified"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email not verified")
    email = info["email"].lower()
    user = db.scalar(select(User).where(User.google_sub == info["sub"])) or db.scalar(select(User).where(User.email == email))
    if user is None:
        if not settings.allow_registration:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is closed")
        user = _new_user(db, email=email, google_sub=info["sub"], name=info.get("name"))
    elif not user.google_sub:
        user.google_sub = info["sub"]  # link Google to an existing (verified-email) account
        db.commit()
    return _issue(db, user, response)


@router.post("/refresh", response_model=TokenOut)
def refresh(response: Response, ejm_refresh: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if not ejm_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No refresh token")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(ejm_refresh)))
    if not token or token.expires_at < utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token expired")
    if token.revoked:
        # Reuse of a rotated token => possible theft: revoke the whole family for this user.
        db.query(RefreshToken).filter(RefreshToken.user_id == token.user_id).update({"revoked": True})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token reused")
    token.revoked = True  # rotation
    return _issue(db, db.get(User, token.user_id), response)


@router.post("/logout", status_code=204)
def logout(response: Response, ejm_refresh: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if ejm_refresh:
        token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(ejm_refresh)))
        if token:
            token.revoked = True
            db.commit()
    response.delete_cookie(COOKIE, path=settings.cookie_path)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
