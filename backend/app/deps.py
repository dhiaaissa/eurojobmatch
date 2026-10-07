from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import Profile, User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def _user_from_token(creds: HTTPAuthorizationCredentials | None, db: Session) -> User | None:
    if not creds:
        return None
    user_id = decode_access_token(creds.credentials)
    return db.get(User, user_id) if user_id else None


def get_current_user(creds=Depends(bearer), db: Session = Depends(get_db)) -> User:
    user = _user_from_token(creds, db)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def get_optional_user(creds=Depends(bearer), db: Session = Depends(get_db)) -> User | None:
    return _user_from_token(creds, db)


def get_or_create_profile(user: User, db: Session) -> Profile:
    if user.profile is None:
        user.profile = Profile(user_id=user.id, skills=[], languages=[], countries=[])
        db.commit()
    return user.profile
