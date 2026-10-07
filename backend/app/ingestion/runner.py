"""Upsert normalised jobs, deduplicate across sources, expire stale postings."""
import logging
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Application, IngestionRun, Job, utcnow
from ..services.apply_info import build_steps, detect_contact, detect_deadline, detect_documents, detect_visa
from ..services.skills import SKILL_TAXONOMY, extract_languages, extract_skills, normalize_skill
from .base import Connector, RawJob, dedup_hash, detect_seniority
from .sources import CONNECTORS

log = logging.getLogger(__name__)


def _to_fields(raw: RawJob, label: str) -> dict:
    text = f"{raw.title}\n{raw.description}"
    # source tags are noisy ("engineering", "remote", "startup") -> keep only ones in the skill taxonomy
    tag_skills = [s for s in (normalize_skill(t) for t in raw.tags) if s in SKILL_TAXONOMY]
    skills = list(dict.fromkeys(tag_skills + extract_skills(text)))
    languages = extract_languages(raw.description)
    documents = detect_documents(raw.description)
    contact = detect_contact(raw.description)
    return dict(
        source=raw.source, source_id=raw.source_id, source_url=raw.source_url, attribution=raw.attribution,
        title=raw.title[:300], company=raw.company[:200], country=raw.country, city=(raw.city or None) and raw.city[:120],
        description=raw.description, skills=skills[:25], contract_type=raw.contract_type,
        seniority=detect_seniority(raw.title), remote=raw.remote, salary_min=raw.salary_min,
        salary_max=raw.salary_max, currency=raw.currency, languages=languages,
        visa_sponsorship=detect_visa(raw.description), apply_url=raw.apply_url,
        apply_steps=build_steps(label, documents, languages, contact), documents=documents,
        deadline=detect_deadline(raw.description), contact=contact, posted_at=raw.posted_at,
        expires_at=raw.expires_at,
    )


def ingest_connector(db: Session, connector: Connector) -> IngestionRun:
    run = IngestionRun(source=connector.name)
    db.add(run)
    db.commit()
    try:
        raws = connector.fetch()
        run.fetched = len(raws)
        now = utcnow()
        seen_hashes: set[str] = set()
        for raw in raws:
            h = dedup_hash(raw.title, raw.company, raw.city or raw.location or raw.country or "")
            if h in seen_hashes:
                run.duplicates += 1
                continue
            seen_hashes.add(h)
            existing = db.scalar(select(Job).where(Job.source == raw.source, Job.source_id == raw.source_id)) \
                or db.scalar(select(Job).where(Job.dedup_hash == h))
            if existing:
                if existing.source != raw.source:
                    # Same job from another source: keep the first one, just mark it as still alive.
                    run.duplicates += 1
                else:
                    for k, v in _to_fields(raw, connector.label).items():
                        setattr(existing, k, v)
                    run.updated += 1
                existing.last_seen_at, existing.is_active = now, True
            else:
                db.add(Job(dedup_hash=h, first_seen_at=now, last_seen_at=now, **_to_fields(raw, connector.label)))
                run.created += 1
        db.commit()
    except Exception as exc:  # noqa: BLE001 - record and continue with other sources
        db.rollback()
        log.exception("Ingestion failed for %s", connector.name)
        run.error = str(exc)[:2000]
    run.finished_at = utcnow()
    db.commit()
    log.info("%s: fetched=%s created=%s updated=%s dup=%s err=%s", run.source, run.fetched, run.created,
             run.updated, run.duplicates, bool(run.error))
    return run


def expire_jobs(db: Session) -> tuple[int, int]:
    """Deactivate jobs past their deadline/expiry or not seen for JOB_TTL_DAYS; hard-delete after 2x TTL
    unless a user is tracking them (tracker history is preserved)."""
    now = utcnow()
    ttl = timedelta(days=get_settings().job_ttl_days)
    deactivated = db.execute(
        update(Job).where(Job.is_active,
                          (Job.last_seen_at < now - ttl) | (Job.expires_at < now) | (Job.deadline < now))
        .values(is_active=False)
    ).rowcount
    tracked = select(Application.job_id)
    deleted = db.execute(
        delete(Job).where(~Job.is_active, Job.last_seen_at < now - 2 * ttl, Job.id.not_in(tracked))
    ).rowcount
    db.commit()
    log.info("Expired %s jobs, deleted %s", deactivated, deleted)
    return deactivated, deleted


def run_all(db: Session) -> list[IngestionRun]:
    runs = [ingest_connector(db, c) for c in CONNECTORS if c.enabled()]
    expire_jobs(db)
    return runs
