from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..deps import get_current_user
from ..models import Application, Job, User
from ..schemas import TrackerIn, TrackerOut, TrackerUpdate

router = APIRouter(prefix="/tracker", tags=["tracker"])


def _own(db: Session, user: User, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if not app or app.user_id != user.id:
        raise HTTPException(404, "Not found")
    return app


@router.get("", response_model=list[TrackerOut])
def list_tracker(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Application).options(joinedload(Application.job))
        .where(Application.user_id == user.id).order_by(Application.updated_at.desc())
    ).all()


@router.post("", response_model=TrackerOut, status_code=201)
def save_job(body: TrackerIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.get(Job, body.job_id):
        raise HTTPException(404, "Job not found")
    app = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == body.job_id))
    if app:
        app.status = body.status
        if body.notes is not None:
            app.notes = body.notes
    else:
        app = Application(user_id=user.id, **body.model_dump())
        db.add(app)
    db.commit()
    db.refresh(app)
    return app


@router.patch("/{app_id}", response_model=TrackerOut)
def update_entry(app_id: int, body: TrackerUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = _own(db, user, app_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(app, k, v)
    db.commit()
    db.refresh(app)
    return app


@router.delete("/{app_id}", status_code=204)
def delete_entry(app_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, app_id))
    db.commit()
