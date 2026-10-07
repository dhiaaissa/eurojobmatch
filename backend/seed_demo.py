"""Insert a handful of demo jobs so the UI works offline (python seed_demo.py)."""
from app.db import Base, SessionLocal, engine
from app.ingestion.base import RawJob
from app.ingestion.runner import _to_fields
from app.ingestion.base import dedup_hash
from app.models import Job

DEMO = [
    RawJob("demo", "1", "https://example.com/jobs/1", "Demo data", "Senior Python Backend Engineer", "Nordlicht GmbH",
           "We build APIs with Python, FastAPI and PostgreSQL on AWS. Docker and Kubernetes experience required. "
           "English required, German is a plus. Visa sponsorship and relocation support available. "
           "Please send your CV and cover letter to jobs@nordlicht.example. Application deadline: 30.11.2026",
           "https://example.com/jobs/1/apply", "Berlin, Germany", "de", "Berlin", False, ["python", "fastapi"]),
    RawJob("demo", "2", "https://example.com/jobs/2", "Demo data", "Développeur Full-Stack React / Node.js", "Atelier Numérique SAS",
           "Stack: React, TypeScript, Node.js, MongoDB. Français courant requis (French). Hybrid in Paris. "
           "Portfolio appreciated. CDI.", "https://example.com/jobs/2/apply", "Paris, France", "fr", "Paris", False,
           ["react", "typescript"], "permanent", 45000, 58000, "EUR"),
    RawJob("demo", "3", "https://example.com/jobs/3", "Demo data", "Junior Data Analyst (Remote, EU)", "DataTulip BV",
           "SQL, Python, pandas and Power BI. Fully remote within the EU. English required. No visa sponsorship.",
           "https://example.com/jobs/3/apply", "Remote - Europe", "nl", None, True, ["sql", "power bi"], "permanent",
           38000, 45000, "EUR"),
    RawJob("demo", "4", "https://example.com/jobs/4", "Demo data", "DevOps Engineer", "Iberia Cloud SL",
           "Terraform, Kubernetes, AWS, CI/CD with GitHub Actions, Linux. English. Madrid office, 2 days remote.",
           "https://example.com/jobs/4/apply", "Madrid, Spain", "es", "Madrid", False, ["terraform", "kubernetes"]),
]


def main():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    for raw in DEMO:
        h = dedup_hash(raw.title, raw.company, raw.city or raw.location)
        if not db.query(Job).filter_by(dedup_hash=h).first():
            db.add(Job(dedup_hash=h, **_to_fields(raw, "Demo")))
    db.commit()
    print("Seeded", db.query(Job).count(), "jobs")


if __name__ == "__main__":
    main()
