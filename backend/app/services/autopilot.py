"""Autopilot: every morning, prepare applications for the best new matches; send them only on the owner's approval.

Pipeline (run_autopilot):  active jobs in target countries (or remote) -> match score >= threshold -> not seen before
-> top N per day -> Claude writes a cover letter in the job's language -> AutoApplication(status="ready")
-> Telegram notification.  Sending (send_application) happens only from an explicit user action.
"""
import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Application, AutoApplication, Job, Profile, User, utcnow
from . import ai
from .apply_info import detect_apply_email
from .emailer import send_email, smtp_configured
from .matching import score_jobs

log = logging.getLogger(__name__)
CANDIDATE_WINDOW_DAYS = 7
MAX_CANDIDATES = 800


class AutopilotError(Exception):
    pass


def _candidate_contact(user: User, profile: Profile) -> str:
    cv = profile.cv_data or {}
    parts = [cv.get("full_name") or user.name, cv.get("email") or user.email, cv.get("phone")]
    return "Contact: " + " | ".join(p for p in parts if p)


def run_autopilot(db: Session, user_ids: list[int] | None = None) -> list[AutoApplication]:
    q = select(Profile).where(Profile.auto_enabled)
    if user_ids:
        q = q.where(Profile.user_id.in_(user_ids))
    created: list[AutoApplication] = []
    for profile in db.scalars(q).all():
        try:
            created += _run_for(db, profile)
        except ai.AIError as e:
            log.error("Autopilot stopped for user %s: %s", profile.user_id, e)
    return created


def _run_for(db: Session, profile: Profile) -> list[AutoApplication]:
    if not (profile.cv_text or "").strip():
        log.info("Autopilot skipped user %s: no CV uploaded", profile.user_id)
        return []
    user = db.get(User, profile.user_id)
    now = utcnow()
    done_today = db.query(AutoApplication).filter(
        AutoApplication.user_id == user.id, AutoApplication.created_at > now - timedelta(days=1)).count()
    budget = profile.auto_max_per_day - done_today
    if budget <= 0:
        return []

    seen = set(db.scalars(select(AutoApplication.job_id).where(AutoApplication.user_id == user.id)))
    seen |= set(db.scalars(select(Application.job_id).where(Application.user_id == user.id)))

    q = select(Job).where(Job.is_active, Job.first_seen_at > now - timedelta(days=CANDIDATE_WINDOW_DAYS))
    if profile.countries:
        q = q.where(or_(Job.country.in_([c.lower() for c in profile.countries]), Job.remote))
    if profile.remote_pref == "remote":
        q = q.where(Job.remote)
    jobs = [j for j in db.scalars(q.order_by(Job.first_seen_at.desc()).limit(MAX_CANDIDATES)) if j.id not in seen]

    ranked = sorted(zip(jobs, score_jobs(profile, jobs)), key=lambda p: -p[1].score)
    picks = [(j, m) for j, m in ranked if m.score >= profile.auto_min_score][:budget]
    log.info("Autopilot user %s: %s candidates, %s above %s%%, preparing %s",
             user.id, len(jobs), sum(m.score >= profile.auto_min_score for _, m in ranked), profile.auto_min_score, len(picks))

    summary = ai.profile_summary(profile)
    contact = _candidate_contact(user, profile)
    created = []
    for job, match in picks:
        letter = ai.cover_letter(profile.cv_text, summary, job, contact)  # AIError propagates: stop the run
        apply_email = detect_apply_email(job.description)
        app = AutoApplication(
            user_id=user.id, job_id=job.id, score=match.score, reasons=match.explanation[:4],
            method="email" if apply_email else "website", apply_email=apply_email,
            language=letter.language[:5], subject=letter.subject[:300], body=letter.body,
        )
        db.add(app)
        db.commit()
        created.append(app)
    return created


def _mark_tracker(db: Session, app: AutoApplication, note: str) -> None:
    entry = db.scalar(select(Application).where(Application.user_id == app.user_id, Application.job_id == app.job_id))
    if entry:
        entry.status, entry.notes = "applied", note
    else:
        db.add(Application(user_id=app.user_id, job_id=app.job_id, status="applied", notes=note))


def send_application(db: Session, app: AutoApplication) -> AutoApplication:
    """Email the application (cover letter in the body, CV attached) from the owner's SMTP account."""
    if app.method != "email" or not app.apply_email:
        raise AutopilotError("This job has no application email — apply on the website.")
    if app.status not in ("ready", "failed"):
        raise AutopilotError(f"Already {app.status}.")
    if not smtp_configured():
        raise AutopilotError("Email sending is not configured (SMTP_HOST).")
    profile = db.get(Profile, app.user_id)
    cv = Path(profile.cv_path) if profile and profile.cv_path else None
    if not cv or not cv.exists():
        raise AutopilotError("Your CV PDF is missing — upload it again in your profile.")

    # claim it first so a double tap (Telegram + web) can't send twice
    claimed = db.query(AutoApplication).filter(
        AutoApplication.id == app.id, AutoApplication.status.in_(("ready", "failed"))).update({"status": "sending"})
    db.commit()
    if not claimed:
        raise AutopilotError("Already being sent.")
    try:
        send_email(app.apply_email, app.subject, None, app.body, attachments=[cv], bcc_self=True)
    except Exception as e:  # noqa: BLE001 - SMTP errors are varied
        app.status, app.error = "failed", str(e)[:1000]
        db.commit()
        raise AutopilotError(f"Sending failed: {e}")
    app.status, app.error, app.decided_at = "sent", None, utcnow()
    _mark_tracker(db, app, f"Sent by EuroJobMatch autopilot to {app.apply_email}")
    db.commit()
    return app


def mark_applied(db: Session, app: AutoApplication) -> AutoApplication:
    if app.status in ("sent", "applied"):
        return app
    app.status, app.decided_at = "applied", utcnow()
    _mark_tracker(db, app, "Applied on the employer's website")
    db.commit()
    return app


def skip(db: Session, app: AutoApplication) -> AutoApplication:
    if app.status in ("ready", "failed"):
        app.status, app.decided_at = "skipped", utcnow()
        db.commit()
    return app
