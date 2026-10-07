"""Daily / weekly digest of new matching jobs."""
import html
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Job, Profile, User, utcnow
from .emailer import send_email
from .matching import score_jobs

log = logging.getLogger(__name__)
MIN_SCORE = 60
MAX_JOBS = 10


def send_digests(db: Session, frequency: str) -> int:
    period = timedelta(days=1 if frequency == "daily" else 7)
    now = utcnow()
    sent = 0
    profiles = db.scalars(select(Profile).where(Profile.alert_frequency == frequency)).all()
    for profile in profiles:
        since = profile.last_alert_at or (now - period)
        q = select(Job).where(Job.is_active, Job.first_seen_at > since)
        if profile.countries:
            q = q.where((Job.country.in_([c.lower() for c in profile.countries])) | Job.remote)
        jobs = db.scalars(q.order_by(Job.first_seen_at.desc()).limit(400)).all()
        scored = sorted(zip(jobs, score_jobs(profile, jobs)), key=lambda p: -p[1].score)
        top = [(j, m) for j, m in scored if m.score >= MIN_SCORE][:MAX_JOBS]
        profile.last_alert_at = now
        if top:
            _send(db.get(User, profile.user_id), top, frequency)
            sent += 1
    db.commit()
    log.info("Sent %d %s digests", sent, frequency)
    return sent


def _send(user: User, top, frequency: str) -> None:
    base = get_settings().frontend_origin
    rows_html = "".join(
        f'<li><a href="{base}/jobs/{j.id}">{html.escape(j.title)}</a> — {html.escape(j.company)} '
        f'({html.escape(j.city or (j.country or "").upper() or "Remote")}) — <b>{m.score}%</b></li>'
        for j, m in top
    )
    rows_text = "\n".join(f"- {j.title} @ {j.company} — {m.score}% — {base}/jobs/{j.id}" for j, m in top)
    send_email(
        user.email,
        f"EuroJobMatch: {len(top)} new jobs matching your profile",
        f"<p>Your {frequency} matches:</p><ul>{rows_html}</ul>",
        f"Your {frequency} matches:\n{rows_text}",
    )
