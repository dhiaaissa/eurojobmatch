"""AI features with a fake Claude client: no network, no API cost."""
import io
import json
import os
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "sqlite:///./test_ai.db"
os.environ["RUN_SCHEDULER"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfWriter  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import ai  # noqa: E402
from app.services.ai_schemas import CvData, CvTips  # noqa: E402

CV = {
    "full_name": "Amina Haddad", "email": "amina@example.com", "phone": None, "location": "Tunis, Tunisia",
    "links": ["https://github.com/amina"], "headline": "Backend Engineer (Python)",
    "summary": "Backend engineer building APIs.", "years_experience": 6, "experience_level": "senior",
    "skills": ["python", "django", "postgresql", "docker"],
    "languages": [{"code": "ar", "level": "native"}, {"code": "fr", "level": "C1"}, {"code": "en", "level": "B2"}],
    "experience": [{"title": "Backend Engineer", "company": "Acme", "location": "Tunis", "start": "2019-03",
                    "end": None, "highlights": ["Built REST APIs serving 1M requests/day"]}],
    "education": [{"degree": "MSc", "field": "Computer Science", "institution": "INSAT", "start": "2014", "end": "2019"}],
    "certifications": [],
}
TIPS = {
    "fit_summary": "Strong backend fit; Kubernetes is the main gap.",
    "strengths_to_highlight": ["REST APIs at scale"],
    "missing_skills": [{"skill": "kubernetes", "importance": "must_have", "how_to_address": "CKAD course + deploy a side project"}],
    "cv_improvements": [{"section": "experience", "suggestion": "Quantify API work", "example": "Built Python APIs serving 1M req/day at Acme"}],
    "keywords_to_add": ["FastAPI"], "application_language_note": "Apply in English.",
}


class FakeClient:
    def __init__(self):
        self.calls, self.stop_reason = [], "end_turn"
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        schema_title = kwargs["output_config"]["format"]["schema"]["properties"]
        payload = CV if "full_name" in schema_title else TIPS
        return SimpleNamespace(
            stop_reason=self.stop_reason, _request_id="req_test",
            content=[SimpleNamespace(type="text", text=json.dumps(payload))],
            usage=SimpleNamespace(input_tokens=10, output_tokens=10, cache_read_input_tokens=0, cache_creation_input_tokens=0),
        )


@pytest.fixture()
def fake(monkeypatch):
    f = FakeClient()
    monkeypatch.setattr(ai, "_client", lambda: f)
    return f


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
    w.add_blank_page(width=595, height=842)  # no text layer, like a scanned CV
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _auth(client, email):
    r = client.post("/auth/register", json={"email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_strict_schema_is_api_compatible():
    for model in (CvData, CvTips):
        def check(node):
            if isinstance(node, dict):
                assert "$ref" not in node and "title" not in node
                if node.get("type") == "object" and "properties" in node:
                    assert node["additionalProperties"] is False
                    assert set(node["required"]) == set(node["properties"])
                for v in node.values():
                    check(v)
            elif isinstance(node, list):
                for v in node:
                    check(v)
        check(ai._strict_schema(model))


def test_cv_upload_uses_ai_and_merges_profile(client, fake):
    h = _auth(client, "cv@example.com")
    r = client.post("/profile/cv", headers=h, files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    assert r.json()["ai"] is True

    req = fake.calls[0]
    assert req["fallbacks"] == "default" and ai.FALLBACK_BETA in req["betas"]
    assert req["messages"][0]["content"][0]["type"] == "document"  # PDF sent as-is

    p = client.get("/profile", headers=h).json()
    assert {"python", "django", "docker"} <= set(p["skills"])
    assert {"code": "ar", "level": "native"} in p["languages"]
    assert p["experience_level"] == "senior" and p["headline"] == "Backend Engineer (Python)"
    assert p["cv_data"]["experience"][0]["company"] == "Acme"


def test_cv_upload_falls_back_without_ai(client, monkeypatch):
    def boom(*a, **k):
        raise ai.AIError("not configured", 503)
    monkeypatch.setattr("app.routers.profile.extract_cv", boom)
    h = _auth(client, "noai@example.com")
    r = client.post("/profile/cv", headers=h, files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 200
    assert r.json()["ai"] is False and r.json()["ai_error"] == "not configured"


def test_cv_tips_generate_cache_and_locale(client, fake):
    h = _auth(client, "tips@example.com")
    client.post("/profile/cv", headers=h, files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    job_id = client.get("/jobs", params={"q": "Python Backend"}).json()["items"][0]["id"]

    assert client.get(f"/jobs/{job_id}/cv-tips", headers=h).status_code == 404
    r = client.post(f"/jobs/{job_id}/cv-tips", params={"locale": "fr"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["cached"] is False
    assert r.json()["tips"]["missing_skills"][0]["skill"] == "kubernetes"

    req = fake.calls[-1]
    cv_block, job_block = req["messages"][0]["content"]
    assert cv_block["cache_control"] == {"type": "ephemeral"}  # CV is the cached prefix
    assert "cache_control" not in job_block and "French" in job_block["text"]

    n = len(fake.calls)
    again = client.post(f"/jobs/{job_id}/cv-tips", params={"locale": "fr"}, headers=h)
    assert again.json()["cached"] is True and len(fake.calls) == n  # no second API call
    assert client.get(f"/jobs/{job_id}/cv-tips", params={"locale": "fr"}, headers=h).status_code == 200


def test_cv_tips_requires_cv_and_handles_refusal(client, fake):
    h = _auth(client, "refuse@example.com")
    job_id = client.get("/jobs").json()["items"][0]["id"]
    assert client.post(f"/jobs/{job_id}/cv-tips", headers=h).status_code == 400

    client.post("/profile/cv", headers=h, files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    fake.stop_reason = "refusal"
    r = client.post(f"/jobs/{job_id}/cv-tips", headers=h)
    assert r.status_code == 422


def test_cv_tips_daily_limit(client, fake, monkeypatch):
    monkeypatch.setattr(ai.get_settings(), "ai_tips_daily_limit", 1)
    h = _auth(client, "limit@example.com")
    client.post("/profile/cv", headers=h, files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    ids = [j["id"] for j in client.get("/jobs").json()["items"][:2]]
    assert client.post(f"/jobs/{ids[0]}/cv-tips", headers=h).status_code == 200
    assert client.post(f"/jobs/{ids[1]}/cv-tips", headers=h).status_code == 429
