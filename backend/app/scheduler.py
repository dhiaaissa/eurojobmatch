import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from .config import get_settings
from .db import SessionLocal
from .ingestion.runner import run_all
from .services.alerts import send_digests
from .services.autopilot import run_autopilot
from .services.telegram import notify_ready

log = logging.getLogger(__name__)


def _with_db(fn, *args):
    def job():
        db = SessionLocal()
        try:
            fn(db, *args)
        except Exception:  # noqa: BLE001
            log.exception("Scheduled job %s failed", fn.__name__)
        finally:
            db.close()
    return job


def morning_autopilot(db) -> None:
    """Fresh jobs first, then prepare applications and ping Telegram."""
    run_all(db)
    notify_ready(run_autopilot(db))


def start_scheduler() -> BackgroundScheduler:
    s = get_settings()
    sched = BackgroundScheduler(timezone=s.timezone)
    # first ingestion shortly after startup, then every INGEST_INTERVAL_HOURS
    sched.add_job(_with_db(run_all), "interval", hours=s.ingest_interval_hours, id="ingest",
                  next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10))
    sched.add_job(_with_db(morning_autopilot), "cron", hour=s.autopilot_hour, id="autopilot", misfire_grace_time=3600)
    sched.add_job(_with_db(send_digests, "daily"), "cron", hour=7, id="digest_daily")
    sched.add_job(_with_db(send_digests, "weekly"), "cron", day_of_week="mon", hour=7, id="digest_weekly")
    sched.start()
    return sched
