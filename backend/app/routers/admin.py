from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..deps import get_current_user
from ..ingestion.runner import run_all
from ..models import IngestionRun, Job, User

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    admins = {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}
    if user.email.lower() not in admins:
        raise HTTPException(403, "Admins only")
    return user


def _ingest_job():
    db = SessionLocal()
    try:
        run_all(db)
    finally:
        db.close()


@router.post("/ingest", status_code=202)
def trigger_ingest(tasks: BackgroundTasks, _: User = Depends(require_admin)):
    tasks.add_task(_ingest_job)
    return {"status": "started"}


@router.get("/health")
def ingestion_health(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    runs = db.scalars(select(IngestionRun).order_by(IngestionRun.id.desc()).limit(30)).all()
    by_source = dict(db.execute(select(Job.source, func.count()).where(Job.is_active).group_by(Job.source)).all())
    return {
        "active_jobs_by_source": by_source,
        "users": db.scalar(select(func.count()).select_from(User)),
        "recent_runs": [
            {k: getattr(r, k) for k in ("source", "started_at", "finished_at", "fetched", "created", "updated", "duplicates", "error")}
            for r in runs
        ],
    }
