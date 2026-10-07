import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["RUN_SCHEDULER"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.ingestion.base import dedup_hash, detect_country, detect_seniority  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Job, Profile  # noqa: E402
from app.services.apply_info import detect_deadline, detect_documents, detect_visa  # noqa: E402
from app.services.matching import score_jobs  # noqa: E402
from app.services.skills import extract_skills  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        import seed_demo
        seed_demo.main()
        yield c
    Base.metadata.drop_all(engine)


def test_extract_skills():
    skills = extract_skills("Senior engineer with Python, FastAPI, Docker, K8s and PostgreSQL. Go is a plus.")
    assert {"python", "fastapi", "docker", "kubernetes", "postgresql"} <= set(skills)
    assert "go" not in skills  # 'golang' alias only; plain 'go' is too ambiguous


def test_dedup_hash_normalises_company_suffix():
    assert dedup_hash("Backend Engineer (m/w/d)", "Acme GmbH", "Berlin") == dedup_hash("backend engineer", "ACME", "berlin")


def test_location_and_seniority():
    assert detect_country("München, Bayern") == "de"
    assert detect_country("Remote, Lisbon") == "pt"
    assert detect_seniority("Sr. Data Engineer") == "senior"
    assert detect_seniority("Werkstudent Marketing") == "junior"


def test_apply_info():
    text = "Send CV and cover letter. Visa sponsorship available. Application deadline: 15.12.2026"
    assert "Cover letter" in detect_documents(text)
    assert detect_visa(text) is True
    assert detect_deadline(text).month == 12


def test_matching_explanation():
    profile = Profile(skills=["python", "docker"], languages=[{"code": "en"}], countries=["de"],
                      experience_level="senior", remote_pref="any", needs_visa=True, cv_text="python backend apis")
    job = Job(title="Senior Python Engineer", description="Python, Docker, Kubernetes, AWS", skills=["python", "docker", "kubernetes", "aws"],
              country="de", remote=False, seniority="senior", languages=["en"], visa_sponsorship=True)
    m = score_jobs(profile, [job])[0]
    assert m.matched_skills == ["python", "docker"]
    assert "kubernetes" in m.missing_skills
    assert m.explanation[0].startswith("You match 2/4")
    assert 40 <= m.score <= 100


def test_full_flow(client):
    r = client.post("/auth/register", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 201
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = client.put("/profile", headers=headers, json={"skills": ["Python", "FastAPI", "docker", "AWS"],
                                                      "countries": ["DE"], "experience_level": "senior",
                                                      "languages": [{"code": "en", "level": "C1"}], "needs_visa": True})
    assert r.status_code == 200 and "python" in r.json()["skills"]

    r = client.get("/jobs", headers=headers)
    items = r.json()["items"]
    assert items[0]["title"] == "Senior Python Backend Engineer"
    assert items[0]["match"]["score"] >= items[-1]["match"]["score"]

    job_id = items[0]["id"]
    detail = client.get(f"/jobs/{job_id}", headers=headers).json()
    assert detail["apply_url"] and detail["apply_steps"] and detail["contact"] == "jobs@nordlicht.example"

    assert client.get("/jobs", params={"country": "fr"}).json()["total"] == 1
    assert client.get("/jobs", params={"visa": True}).json()["total"] == 1

    r = client.post("/tracker", headers=headers, json={"job_id": job_id})
    assert r.status_code == 201
    r = client.patch(f"/tracker/{r.json()['id']}", headers=headers, json={"status": "applied"})
    assert r.json()["status"] == "applied"

    # refresh-token rotation via httpOnly cookie
    r = client.post("/auth/refresh")
    assert r.status_code == 200
