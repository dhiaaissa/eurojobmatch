from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..deps import get_current_user, get_or_create_profile
from ..models import AutoApplication, User
from ..schemas import JobSummary
from ..services import telegram
from ..services.autopilot import AutopilotError, mark_applied, run_autopilot, send_application, skip
from ..services.emailer import smtp_configured

router = APIRouter(prefix="/autopilot", tags=["autopilot"])


class AutoSettings(BaseModel):
    auto_enabled: bool
    auto_min_score: int = Field(ge=0, le=100)
    auto_max_per_day: int = Field(ge=1, le=30)


class AutoAppOut(BaseModel):
    id: int
    score: int
    reasons: list[str]
    method: str
    apply_email: str | None
    language: str | None
    subject: str
    body: str
    status: str
    error: str | None
    created_at: str
    job: JobSummary


class AutoAppEdit(BaseModel):
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = None
    apply_email: EmailStr | None = None


def _out(a: AutoApplication) -> AutoAppOut:
    return AutoAppOut(id=a.id, score=a.score, reasons=a.reasons or [], method=a.method, apply_email=a.apply_email,
                      language=a.language, subject=a.subject, body=a.body, status=a.status, error=a.error,
                      created_at=a.created_at.isoformat(), job=JobSummary.model_validate(a.job))


def _own(db: Session, user: User, app_id: int) -> AutoApplication:
    a = db.get(AutoApplication, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Not found")
    return a


@router.get("/settings")
def get_settings_(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(user, db)
    s = get_settings()
    return {
        "auto_enabled": p.auto_enabled, "auto_min_score": p.auto_min_score, "auto_max_per_day": p.auto_max_per_day,
        "autopilot_hour": s.autopilot_hour, "timezone": s.timezone,
        "checks": {
            "cv_uploaded": bool(p.cv_path and Path(p.cv_path).exists()),
            "ai_configured": bool(s.anthropic_api_key),
            "smtp_configured": smtp_configured(),
            "telegram_configured": telegram.configured(),
        },
    }


@router.put("/settings")
def put_settings(body: AutoSettings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(user, db)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return get_settings_(user, db)


@router.get("", response_model=list[AutoAppOut])
def list_apps(status: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(AutoApplication).options(joinedload(AutoApplication.job)).where(AutoApplication.user_id == user.id)
    if status == "pending":
        q = q.where(AutoApplication.status.in_(("ready", "failed", "sending")))
    elif status == "done":
        q = q.where(AutoApplication.status.in_(("sent", "applied", "skipped")))
    return [_out(a) for a in db.scalars(q.order_by(AutoApplication.created_at.desc(), AutoApplication.score.desc()).limit(100))]


@router.patch("/{app_id}", response_model=AutoAppOut)
def edit_app(app_id: int, body: AutoAppEdit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _own(db, user, app_id)
    if a.status not in ("ready", "failed"):
        raise HTTPException(409, "Already decided")
    data = body.model_dump(exclude_unset=True)
    if "apply_email" in data:  # user found/added the email manually -> becomes an email application
        a.apply_email = data.pop("apply_email")
        a.method = "email" if a.apply_email else "website"
    for k, v in data.items():
        setattr(a, k, v)
    db.commit()
    telegram_refresh(a)
    return _out(a)


def _act(fn, app_id: int, user: User, db: Session) -> AutoAppOut:
    a = _own(db, user, app_id)
    try:
        fn(db, a)
    except AutopilotError as e:
        db.refresh(a)
        telegram_refresh(a)
        raise HTTPException(409, str(e))
    db.refresh(a)
    telegram_refresh(a)
    return _out(a)


@router.post("/{app_id}/send", response_model=AutoAppOut)
def send(app_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _act(send_application, app_id, user, db)


@router.post("/{app_id}/applied", response_model=AutoAppOut)
def applied(app_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _act(mark_applied, app_id, user, db)


@router.post("/{app_id}/skip", response_model=AutoAppOut)
def skip_app(app_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _act(skip, app_id, user, db)


def _run(user_id: int) -> None:
    db = SessionLocal()
    try:
        telegram.notify_ready(run_autopilot(db, [user_id]))
    finally:
        db.close()


@router.post("/run", status_code=202)
def run_now(tasks: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(user, db)
    if not p.auto_enabled:
        raise HTTPException(400, "Enable the autopilot first")
    tasks.add_task(_run, user.id)
    return {"status": "started"}


def telegram_refresh(a: AutoApplication) -> None:
    """Keep the Telegram message in sync when the decision is made on the website."""
    if telegram.configured() and a.telegram_message_id:
        try:
            telegram.refresh_message(a)
        except Exception:  # noqa: BLE001 - never fail a web action because Telegram is down
            pass
