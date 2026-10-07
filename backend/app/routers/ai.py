import hashlib
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, get_or_create_profile
from ..models import CvTip, Job, Profile, User, utcnow
from ..services.ai import AIError, cv_tips, profile_summary

router = APIRouter(prefix="/jobs", tags=["ai"])
Locale = Literal["en", "fr", "ar"]


def _cv_hash(profile: Profile) -> str:
    return hashlib.sha256(f"{profile.cv_text}\n{profile_summary(profile)}".encode()).hexdigest()


def _cached(db: Session, user: User, job_id: int, profile: Profile, locale: str) -> CvTip | None:
    return db.scalar(select(CvTip).where(CvTip.user_id == user.id, CvTip.job_id == job_id,
                                         CvTip.cv_hash == _cv_hash(profile), CvTip.locale == locale))


def _out(tip: CvTip, cached: bool) -> dict:
    return {"tips": tip.tips, "created_at": tip.created_at, "cached": cached}


@router.get("/{job_id}/cv-tips")
def get_cv_tips(job_id: int, locale: Locale = "en", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Previously generated tips for the current CV version, if any (free, never calls the AI)."""
    tip = _cached(db, user, job_id, get_or_create_profile(user, db), locale)
    if not tip:
        raise HTTPException(404, "No tips generated yet")
    return _out(tip, True)


@router.post("/{job_id}/cv-tips")
def generate_cv_tips(job_id: int, locale: Locale = "en", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    profile = get_or_create_profile(user, db)
    if not (profile.cv_text or "").strip():
        raise HTTPException(400, "Upload your CV in your profile first")
    if tip := _cached(db, user, job_id, profile, locale):
        return _out(tip, True)

    used_today = db.scalar(select(func.count()).select_from(CvTip).where(
        CvTip.user_id == user.id, CvTip.created_at > utcnow() - timedelta(days=1))) or 0
    if used_today >= get_settings().ai_tips_daily_limit:
        raise HTTPException(429, "Daily limit for AI CV tips reached. Try again tomorrow.")

    try:
        tips = cv_tips(profile.cv_text, profile_summary(profile), job, locale)
    except AIError as e:
        raise HTTPException(e.status_code, str(e))
    tip = CvTip(user_id=user.id, job_id=job.id, cv_hash=_cv_hash(profile), locale=locale, tips=tips.model_dump())
    db.add(tip)
    db.commit()
    return _out(tip, False)
