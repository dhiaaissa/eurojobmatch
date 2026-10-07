"""End-to-end check of the real integrations before deploying:  python selftest.py [--autopilot]

1. Config present        2. Claude reads your stored CV        3. Telegram bot reachable (+ test message)
4. Safe send test: a hidden test job whose application address is YOUR OWN email gets a real cover letter and
   is posted to Telegram with the Send button — tapping it emails you, never an employer.
--autopilot also runs the real morning pipeline once (max 3 applications).
"""
import sys
from email.utils import parseaddr

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.db import Base, SessionLocal, add_missing_columns, engine
from app.ingestion.base import dedup_hash
from app.models import AutoApplication, Job, Profile, User, utcnow
from app.services import ai, telegram
from app.services.autopilot import run_autopilot

s = get_settings()
ok = lambda m: print(f"  ✅ {m}")  # noqa: E731
bad = lambda m: print(f"  ❌ {m}")  # noqa: E731


def owner(db) -> User | None:
    if s.owner_email:
        return db.scalar(select(User).where(User.email == s.owner_email.lower()))
    return db.scalar(select(User).order_by(User.id))


def main() -> int:
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    db = SessionLocal()
    failures = 0

    print("1. Configuration")
    my_email = parseaddr(s.smtp_from)[1] or s.smtp_user
    for name, value in [("ANTHROPIC_API_KEY", s.anthropic_api_key), ("TELEGRAM_BOT_TOKEN", s.telegram_bot_token),
                        ("SMTP_HOST", s.smtp_host), ("SMTP_USER", s.smtp_user), ("SMTP_PASSWORD", s.smtp_password)]:
        (ok if value else bad)(f"{name} {'set' if value else 'missing'}")
        failures += not value
    if "no-reply" in my_email or "eurojobmatch.local" in my_email:
        bad(f"SMTP_FROM is still the default ({my_email}) — set it to your own address")
        failures += 1
    user = owner(db)
    if not user:
        bad("No account yet — register in the web app first")
        return 1
    ok(f"Owner account: {user.email}")
    profile = db.get(Profile, user.id)

    print("2. Claude")
    try:
        if profile and profile.cv_path:
            cv = ai.extract_cv(open(profile.cv_path, "rb").read(), profile.cv_text or "")
            ok(f"CV read: {cv.full_name} — {cv.headline} — {len(cv.skills)} skills, {len(cv.experience)} jobs, "
               f"{len(cv.education)} degrees")
        else:
            bad("No CV uploaded yet — upload it on the Profile page (Claude reads it then)")
            failures += 1
    except ai.AIError as e:
        bad(f"Claude call failed: {e}")
        return 1

    print("3. Telegram")
    me = httpx.get(f"https://api.telegram.org/bot{s.telegram_bot_token}/getMe", timeout=20).json() if s.telegram_bot_token else {}
    if not me.get("ok"):
        bad("Bot token rejected by Telegram")
        return 1
    ok(f"Bot @{me['result']['username']} is reachable")
    if not s.telegram_chat_id:
        print(f"  👉 Open Telegram, send /start to @{me['result']['username']} (the API server must be running),")
        print("     put the chat id it replies with into TELEGRAM_CHAT_ID, then run this again.")
        return 1
    if not telegram.send_text("🧪 EuroJobMatch self-test: Telegram works.").get("ok"):
        bad("Could not message your chat — check TELEGRAM_CHAT_ID")
        return 1
    ok("Test message sent to your Telegram")

    print("4. Safe send test (application goes to your own inbox)")
    if not (profile and profile.cv_text):
        bad("Skipped — needs your CV")
        return 1
    title, company = "SELF-TEST · Backend Developer", "EuroJobMatch Test Company"
    job = db.scalar(select(Job).where(Job.source == "selftest"))
    if not job:
        job = Job(source="selftest", source_id="1", source_url="https://example.com/selftest",
                  attribution="Self-test", dedup_hash=dedup_hash(title, company, "selftest"), title=title,
                  company=company, country=(profile.countries or ["de"])[0], city="Test City",
                  description=f"Test job created by selftest.py. Please send your CV and cover letter to {my_email}. "
                              f"Skills: {', '.join((profile.skills or [])[:6])}.",
                  skills=(profile.skills or [])[:6], apply_url="https://example.com/selftest", is_active=False)
        db.add(job)
        db.commit()
    db.query(AutoApplication).filter(AutoApplication.job_id == job.id).delete()
    letter = ai.cover_letter(profile.cv_text, ai.profile_summary(profile), job, f"Contact: {user.email}")
    app = AutoApplication(user_id=user.id, job_id=job.id, score=100, reasons=["Self-test — sends to your own inbox"],
                          method="email", apply_email=my_email, language=letter.language[:5],
                          subject=letter.subject[:300], body=letter.body)
    db.add(app)
    db.commit()
    telegram.notify_ready([app])
    ok(f"Cover letter written ({letter.language}): \"{letter.subject}\"")
    ok(f"Posted to Telegram — tap 📤 Send: it emails {my_email} with your CV attached")

    if "--autopilot" in sys.argv:
        print("5. Real autopilot run (max 3)")
        profile.auto_enabled, profile.auto_max_per_day = True, min(profile.auto_max_per_day or 3, 3)
        db.commit()
        apps = run_autopilot(db, [user.id])
        telegram.notify_ready(apps)
        ok(f"{len(apps)} real applications prepared and sent to Telegram (nothing emailed until you tap Send)")

    print("\nDone." if not failures else f"\nDone with {failures} warning(s).")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
