# Job data sources

Rule: official APIs and open feeds only. No scraping of sites whose ToS or robots.txt forbid it.
Every job stores `source`, `source_url` and `attribution`, and the job page always links to the original posting.

| Source | Status | Access | Obligations / notes |
|---|---|---|---|
| **Arbeitnow** | ✅ implemented | `GET https://www.arbeitnow.com/api/job-board-api?page=N`, no key | Free public API, mostly DE. Link back to the posting. |
| **Remotive** | ✅ implemented | `GET https://remotive.com/api/remote-jobs`, no key | Must credit Remotive and link back; **max ~4 requests/day** (keep `INGEST_INTERVAL_HOURS` ≥ 6). Filtered to EU-eligible locations. |
| **Adzuna** | ✅ implemented (needs key) | `GET https://api.adzuna.com/v1/api/jobs/{cc}/search/{page}` | Free key at developer.adzuna.com. Display "Jobs by Adzuna". Apply via `redirect_url` (required by their terms). |
| **Jooble** | ✅ implemented (needs key) | `POST https://jooble.org/api/{key}` | Request a key at jooble.org/api/about. Attribution required. |
| **EURES** | ⏳ TODO | EURES has no open public search API; access to job vacancy data goes through the EURES partner programme or the ESCO/EURES data agreements. | Apply for partner access before building. Do **not** scrape the portal. |
| **France Travail** | ⏳ TODO | `francetravail.io` "Offres d'emploi v2" — OAuth2 client-credentials (`scope=api_offresdemploiv2 o2dsoffre`) | Register an app on francetravail.io. Respect rate limits (≈ 10 req/s). |
| **Bundesagentur für Arbeit** | ⏳ TODO | Jobsuche REST API (`rest.arbeitsagentur.de/jobboerse/jobsuche-service`), documented at jobsuche.api.bund.dev | Check current terms of use before enabling in production. |
| **Company career pages** | ⏳ TODO | Only pages exposing RSS/JSON (e.g. Greenhouse `boards-api.greenhouse.io`, Lever `api.lever.co/v0/postings`, Personio XML feeds) | Respect robots.txt; keep a per-company allow-list. |

## Adding a connector
1. Subclass `Connector` in `backend/app/ingestion/sources.py`, return a list of `RawJob`.
2. Add it to `CONNECTORS`.
3. Normalisation (skills, seniority, languages, documents, visa, deadline, "how to apply" steps), deduplication
   and expiry are handled by `ingestion/runner.py` — connectors only map fields.

## Deduplication
`sha256(normalised title | normalised company | city)` — lower-cased, accents stripped, legal suffixes
(GmbH, SAS, BV…) and gender tags ((m/w/d), (h/f)…) removed. The first source to publish a job wins;
later duplicates only refresh `last_seen_at`.

## Expiry
A job is deactivated when its `expires_at` or detected `deadline` has passed, or when no source has
returned it for `JOB_TTL_DAYS` (default 45). Deactivated jobs are hard-deleted after 2× TTL **unless**
a user is tracking them, so application history is never lost.
