from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_optional_user, get_or_create_profile
from ..models import Application, Job, User
from ..schemas import JobDetail, JobPage, JobSummary, Match
from ..services.matching import score_jobs

router = APIRouter(prefix="/jobs", tags=["jobs"])
MATCH_CANDIDATES = 600  # max rows scored in-process per request when sorting by match


@router.get("", response_model=JobPage)
def search_jobs(
    q: str | None = None,
    country: list[str] = Query(default=[]),
    city: str | None = None,
    contract_type: str | None = None,
    seniority: str | None = None,
    remote: bool | None = None,
    salary_min: float | None = None,
    language: str | None = None,
    visa: bool | None = None,
    sort: Literal["match", "date"] = "match",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    stmt = select(Job).where(Job.is_active)
    if q:
        for term in q.split()[:6]:
            like = f"%{term}%"
            stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like), Job.description.ilike(like)))
    if country:
        stmt = stmt.where(Job.country.in_([c.lower() for c in country]))
    if city:
        stmt = stmt.where(Job.city.ilike(f"%{city}%"))
    if contract_type:
        stmt = stmt.where(Job.contract_type == contract_type)
    if seniority:
        stmt = stmt.where(Job.seniority == seniority)
    if remote is not None:
        stmt = stmt.where(Job.remote == remote)
    if salary_min:
        stmt = stmt.where(Job.salary_max >= salary_min)
    if language:
        # JSON array stored as text on SQLite / json on Postgres: a string match works on both
        stmt = stmt.where(cast(Job.languages, String).ilike(f'%"{language.lower()}"%'))
    if visa:
        stmt = stmt.where(Job.visa_sponsorship.is_(True))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    recent_first = stmt.order_by(Job.posted_at.desc().nulls_last(), Job.id.desc())
    profile = get_or_create_profile(user, db) if user else None
    offset = (page - 1) * page_size

    if profile and sort == "match":
        candidates = db.scalars(recent_first.limit(MATCH_CANDIDATES)).all()
        ranked = sorted(zip(candidates, score_jobs(profile, candidates)), key=lambda p: -p[1].score)
        window = ranked[offset: offset + page_size]
        items = [_summary(j, m.as_dict()) for j, m in window]
        total = min(total, MATCH_CANDIDATES)
    else:
        jobs = db.scalars(recent_first.offset(offset).limit(page_size)).all()
        matches = score_jobs(profile, jobs) if profile else [None] * len(jobs)
        items = [_summary(j, m.as_dict() if m else None) for j, m in zip(jobs, matches)]
    return JobPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/facets")
def facets(db: Session = Depends(get_db)):
    countries = db.execute(
        select(Job.country, func.count()).where(Job.is_active, Job.country.is_not(None)).group_by(Job.country)
        .order_by(func.count().desc())
    ).all()
    return {"countries": [{"code": c, "count": n} for c, n in countries]}


@router.get("/{job_id}", response_model=JobDetail)
def job_detail(job_id: int, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    detail = JobDetail.model_validate(job)
    if user:
        detail.match = Match(**score_jobs(get_or_create_profile(user, db), [job])[0].as_dict())
        app = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job.id))
        detail.tracker_status = app.status if app else None
    return detail


def _summary(job: Job, match: dict | None) -> JobSummary:
    s = JobSummary.model_validate(job)
    s.match = Match(**match) if match else None
    return s
