"""Autopilot pipeline, approval flow and Telegram rendering — Claude, SMTP and Telegram are faked."""
import io
import json
import os
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "sqlite:///./test_ai.db"
os.environ["RUN_SCHEDULER"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfWriter  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AutoApplication  # noqa: E402
from app.services import ai, autopilot, telegram  # noqa: E402
from app.services.apply_info import detect_apply_email  # noqa: E402

LETTER = {"language": "en", "subject": "Application: Senior Python Backend Engineer – Amina Haddad",
          "body": "Dear Hiring Team,\n\n...\n\nKind regards,\nAmina Haddad"}
CV = {"full_name": "Amina Haddad", "email": "amina@example.com", "phone": None, "location": None, "links": [],
      "headline": "Backend Engineer", "summary": None, "years_experience": 6, "experience_level": "senior",
      "skills": ["python", "fastapi", "postgresql", "docker", "aws"], "languages": [{"code": "en", "level": "C1"}],
      "experience": [], "education": [], "certifications": []}


class FakeClaude:
    def __init__(self):
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.calls = 0

    def _create(self, **kw):
        self.calls += 1
        props = kw["output_config"]["format"]["schema"]["properties"]
        payload = CV if "full_name" in props else LETTER
        return SimpleNamespace(stop_reason="end_turn", _request_id="r", content=[SimpleNamespace(type="text", text=json.dumps(payload))],
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0))


@pytest.fixture()
def env(monkeypatch, tmp_path):
    claude = FakeClaude()
    sent = []
    monkeypatch.setattr(ai, "_client", lambda: claude)
    monkeypatch.setattr(autopilot, "smtp_configured", lambda: True)
    monkeypatch.setattr(autopilot, "send_email", lambda *a, **k: sent.append((a, k)))
    monkeypatch.setattr(get_settings(), "data_dir", str(tmp_path))
    return SimpleNamespace(claude=claude, sent=sent)


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        import seed_demo
        seed_demo.main()
        yield c
    Base.metadata.drop_all(engine)


def _pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _setup_user(client, email):
    tok = client.post("/auth/register", json={"email": email, "password": "password123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    client.post("/profile/cv", headers=h, files={"file": ("my cv.pdf", _pdf(), "application/pdf")})
    client.put("/profile", headers=h, json={"skills": CV["skills"], "countries": ["de", "fr", "nl", "es"],
                                            "experience_level": "senior", "languages": [{"code": "en", "level": "C1"}]})
    return h


def test_detect_apply_email():
    assert detect_apply_email("Please send your CV and cover letter to jobs@acme.eu.") == "jobs@acme.eu"
    assert detect_apply_email("Bitte senden Sie Ihre Bewerbungsunterlagen an karriere@firma.de") == "karriere@firma.de"
    assert detect_apply_email("Questions about privacy: dpo@acme.eu") is None
    assert detect_apply_email("Contact us at hello@acme.eu for partnerships") is None


def test_pipeline_prepares_and_send_flow(client, env):
    h = _setup_user(client, "auto@example.com")
    s = client.get("/autopilot/settings", headers=h).json()
    assert s["checks"]["cv_uploaded"] is True and s["auto_enabled"] is False
    assert client.post("/autopilot/run", headers=h).status_code == 400  # disabled

    client.put("/autopilot/settings", headers=h, json={"auto_enabled": True, "auto_min_score": 40, "auto_max_per_day": 3})
    assert client.post("/autopilot/run", headers=h).status_code == 202  # background task runs before TestClient returns

    apps = client.get("/autopilot", params={"status": "pending"}, headers=h).json()
    assert 1 <= len(apps) <= 3
    top = next(a for a in apps if a["job"]["title"] == "Senior Python Backend Engineer")
    assert top["method"] == "email" and top["apply_email"] == "jobs@nordlicht.example"
    assert top["subject"].startswith("Application")

    # edit letter, then send
    client.patch(f"/autopilot/{top['id']}", headers=h, json={"body": "Edited letter\nAmina"})
    r = client.post(f"/autopilot/{top['id']}/send", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "sent"
    (to, subject, _html, text), kwargs = env.sent[0]
    assert to == "jobs@nordlicht.example" and text == "Edited letter\nAmina"
    assert kwargs["attachments"][0].name == "CV_Amina_Haddad.pdf"  # named after the candidate
    assert client.post(f"/autopilot/{top['id']}/send", headers=h).status_code == 409  # never twice
    assert len(env.sent) == 1

    tracker = client.get("/tracker", headers=h).json()
    assert any(t["job"]["id"] == top["job"]["id"] and t["status"] == "applied" for t in tracker)

    # second run does not re-prepare jobs already handled; daily cap respected
    n = env.claude.calls
    client.post("/autopilot/run", headers=h)
    assert len(client.get("/autopilot", headers=h).json()) <= 3
    assert env.claude.calls - n <= 3 - len(apps)


def test_website_jobs_applied_and_skip(client, env):
    h = _setup_user(client, "web@example.com")
    client.put("/autopilot/settings", headers=h, json={"auto_enabled": True, "auto_min_score": 0, "auto_max_per_day": 5})
    client.post("/autopilot/run", headers=h)
    apps = client.get("/autopilot", headers=h).json()
    web = [a for a in apps if a["method"] == "website"]
    assert web
    assert client.post(f"/autopilot/{web[0]['id']}/send", headers=h).status_code == 409  # no email to send to
    assert client.post(f"/autopilot/{web[0]['id']}/applied", headers=h).json()["status"] == "applied"
    if len(web) > 1:
        assert client.post(f"/autopilot/{web[1]['id']}/skip", headers=h).json()["status"] == "skipped"


def test_telegram_render_and_buttons(client, env):
    db = SessionLocal()
    a = db.query(AutoApplication).first()
    text, kb = telegram.render(a), telegram.keyboard(a)
    assert a.job.title in text and f"{a.score}%" in text
    if a.status in ("sent", "applied", "skipped"):
        assert kb["inline_keyboard"] == []
    db.close()


def test_telegram_bot_only_obeys_owner_and_handles_buttons(client, env, monkeypatch):
    calls = []
    monkeypatch.setattr(telegram, "call", lambda method, **p: calls.append((method, p)) or {"ok": True, "result": {"message_id": 7}})
    monkeypatch.setattr(get_settings(), "telegram_bot_token", "test-token")
    monkeypatch.setattr(get_settings(), "telegram_chat_id", "111")
    monkeypatch.setattr(get_settings(), "owner_email", "web@example.com")

    # a stranger only learns their own chat id
    telegram.handle_update({"message": {"chat": {"id": 999}, "text": "/run"}})
    assert calls[-1][0] == "sendMessage" and "999" in calls[-1][1]["text"] and calls[-1][1]["chat_id"] == "999"

    db = SessionLocal()
    owner_app = db.query(AutoApplication).join(AutoApplication.job).filter(AutoApplication.status == "ready").first()
    if owner_app is None:
        pytest.skip("no pending application left for the owner")
    app_id, user_id = owner_app.id, owner_app.user_id
    db.close()
    monkeypatch.setattr(telegram, "_owner", lambda db: SimpleNamespace(id=user_id))

    telegram.handle_update({"callback_query": {"id": "cb1", "data": f"ap:skip:{app_id}", "message": {"chat": {"id": 111}}}})
    assert ("answerCallbackQuery", {"callback_query_id": "cb1", "text": "Skipped"}) in calls
    db = SessionLocal()
    assert db.get(AutoApplication, app_id).status == "skipped"
    db.close()


def test_registration_can_be_closed(client, monkeypatch):
    import app.routers.auth as auth
    monkeypatch.setattr(auth.settings, "allow_registration", False)
    assert client.post("/auth/register", json={"email": "x@example.com", "password": "password123"}).status_code == 403
