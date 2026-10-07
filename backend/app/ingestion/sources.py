"""Connectors for official APIs / open feeds only.

Each source's terms are summarised in docs/DATA_SOURCES.md. Every job keeps its source URL
and attribution, and the UI always links back to the original posting.
"""
import logging
from datetime import datetime, timezone

from ..config import get_settings
from .base import Connector, RawJob, clean_html, detect_country, is_european, normalize_contract

log = logging.getLogger(__name__)


def _parse_dt(value) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, tz=timezone.utc).replace(tzinfo=None)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


class ArbeitnowConnector(Connector):
    """https://www.arbeitnow.com/api/job-board-api — free, no key, Europe-focused (mostly DE)."""
    name, label = "arbeitnow", "Arbeitnow"
    max_pages = 5

    def enabled(self) -> bool:
        return get_settings().enable_arbeitnow

    def fetch(self) -> list[RawJob]:
        jobs = []
        with self.client() as c:
            for page in range(1, self.max_pages + 1):
                r = c.get("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
                r.raise_for_status()
                data = r.json().get("data", [])
                if not data:
                    break
                for d in data:
                    loc = d.get("location") or ""
                    jobs.append(RawJob(
                        source=self.name, source_id=d["slug"], source_url=d["url"], attribution="Jobs via Arbeitnow",
                        title=d["title"], company=d.get("company_name") or "Unknown",
                        description=clean_html(d.get("description", "")), apply_url=d["url"],
                        location=loc, country=detect_country(loc) or "de", city=loc.split(",")[0].strip() or None,
                        remote=bool(d.get("remote")), tags=d.get("tags") or [],
                        contract_type=normalize_contract(" ".join(d.get("job_types") or [])),
                        posted_at=_parse_dt(d.get("created_at")),
                    ))
        return jobs


class RemotiveConnector(Connector):
    """https://remotive.com/api/remote-jobs — free; ToS: link back + credit Remotive, max ~4 calls/day."""
    name, label = "remotive", "Remotive"

    def enabled(self) -> bool:
        return get_settings().enable_remotive

    def fetch(self) -> list[RawJob]:
        with self.client() as c:
            r = c.get("https://remotive.com/api/remote-jobs", params={"category": "software-dev"})
            r.raise_for_status()
            data = r.json().get("jobs", [])
        jobs = []
        for d in data:
            loc = d.get("candidate_required_location") or ""
            if not is_european(loc):
                continue
            jobs.append(RawJob(
                source=self.name, source_id=str(d["id"]), source_url=d["url"], attribution="Jobs via Remotive",
                title=d["title"], company=d.get("company_name") or "Unknown",
                description=clean_html(d.get("description", "")), apply_url=d["url"],
                location=loc, country=detect_country(loc), remote=True, tags=d.get("tags") or [],
                contract_type=normalize_contract(d.get("job_type")), posted_at=_parse_dt(d.get("publication_date")),
            ))
        return jobs


class AdzunaConnector(Connector):
    """https://developer.adzuna.com — free key; must show 'Jobs by Adzuna' attribution."""
    name, label = "adzuna", "Adzuna"
    pages_per_country = 3

    def enabled(self) -> bool:
        s = get_settings()
        return bool(s.adzuna_app_id and s.adzuna_app_key)

    def fetch(self) -> list[RawJob]:
        s = get_settings()
        jobs = []
        with self.client() as c:
            for country in [x.strip() for x in s.adzuna_countries.split(",") if x.strip()]:
                for page in range(1, self.pages_per_country + 1):
                    r = c.get(
                        f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
                        params={"app_id": s.adzuna_app_id, "app_key": s.adzuna_app_key,
                                "results_per_page": 50, "max_days_old": 14, "content-type": "application/json"},
                    )
                    if r.status_code != 200:
                        log.warning("Adzuna %s page %s -> %s", country, page, r.status_code)
                        break
                    results = r.json().get("results", [])
                    for d in results:
                        area = (d.get("location") or {}).get("area") or []
                        loc = (d.get("location") or {}).get("display_name") or ""
                        jobs.append(RawJob(
                            source=self.name, source_id=str(d["id"]), source_url=d["redirect_url"],
                            attribution="Jobs by Adzuna", title=clean_html(d["title"]),
                            company=(d.get("company") or {}).get("display_name") or "Unknown",
                            description=clean_html(d.get("description", "")), apply_url=d["redirect_url"],
                            location=loc, country=country, city=area[-1] if area else None,
                            remote="remote" in (d.get("title", "") + d.get("description", "")).lower(),
                            contract_type=normalize_contract(d.get("contract_type") or d.get("contract_time")),
                            salary_min=d.get("salary_min"), salary_max=d.get("salary_max"),
                            currency="GBP" if country == "gb" else "CHF" if country == "ch" else "PLN" if country == "pl" else "EUR",
                            posted_at=_parse_dt(d.get("created")),
                        ))
                    if len(results) < 50:
                        break
        return jobs


class JoobleConnector(Connector):
    """https://jooble.org/api/about — free key on request; attribution required."""
    name, label = "jooble", "Jooble"
    queries = [("software developer", "Germany"), ("software developer", "France"), ("developer", "Netherlands"),
               ("data", "Spain"), ("engineer", "Poland"), ("developer", "Ireland")]

    def enabled(self) -> bool:
        return bool(get_settings().jooble_api_key)

    def fetch(self) -> list[RawJob]:
        key = get_settings().jooble_api_key
        jobs = []
        with self.client() as c:
            for keywords, location in self.queries:
                r = c.post(f"https://jooble.org/api/{key}", json={"keywords": keywords, "location": location})
                if r.status_code != 200:
                    log.warning("Jooble %s/%s -> %s", keywords, location, r.status_code)
                    continue
                for d in r.json().get("jobs", []):
                    loc = d.get("location") or location
                    jobs.append(RawJob(
                        source=self.name, source_id=str(d["id"]), source_url=d["link"], attribution="Jobs via Jooble",
                        title=clean_html(d["title"]), company=d.get("company") or "Unknown",
                        description=clean_html(d.get("snippet", "")), apply_url=d["link"],
                        location=loc, country=detect_country(f"{loc} {location}"), city=loc.split(",")[0].strip() or None,
                        remote="remote" in (d.get("title", "") + loc).lower(),
                        contract_type=normalize_contract(d.get("type")), posted_at=_parse_dt(d.get("updated")),
                    ))
        return jobs


# EURES, France Travail (OAuth client-credentials) and Bundesagentur für Arbeit connectors follow the same
# pattern; they need registered credentials — see docs/DATA_SOURCES.md for the endpoints and the TODO list.
CONNECTORS: list[Connector] = [ArbeitnowConnector(), RemotiveConnector(), AdzunaConnector(), JoobleConnector()]
