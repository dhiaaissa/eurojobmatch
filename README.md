# EuroJobMatch

Aggregates job offers across Europe from **official APIs / open feeds**, ranks them against each user's
profile (0–100 % match with an explanation), and tells the user exactly **how to apply** on the employer's
official page. The platform never submits applications itself (v1).

```
backend/   FastAPI · SQLAlchemy · PostgreSQL (SQLite for local dev) · APScheduler · scikit-learn
frontend/  Next.js 14 (App Router) · TypeScript · Tailwind · EN / FR / AR (RTL)
docs/      DATA_SOURCES.md — legal notes per source, dedup & expiry rules
```

## Quick start (local, no Docker)

**Backend** (Python 3.12)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # then edit JWT_SECRET, optional API keys
python seed_demo.py               # optional: 4 demo jobs for offline work
uvicorn app.main:app --reload     # http://localhost:8000/docs
```
On startup the scheduler ingests Arbeitnow + Remotive (no keys needed) after ~10 s, then every
`INGEST_INTERVAL_HOURS`. Add Adzuna / Jooble keys in `.env` to enable those sources.

**Frontend** (Node ≥ 18.17)
```bash
cd frontend
npm install
copy .env.local.example .env.local
npm run dev                       # http://localhost:3000
```

**Tests**: `cd backend && pytest`

## Docker
```bash
cp backend/.env.example backend/.env
docker compose up --build
```

## Architecture

| Area | Where | Notes |
|---|---|---|
| Auth | `app/routers/auth.py` | bcrypt passwords; 15-min JWT access token (kept in memory on the client); 30-day refresh token in an **httpOnly cookie**, stored hashed, rotated on every use, reuse ⇒ revoke all sessions. Google login verifies the GIS ID token server-side. |
| Profile + CV | `app/routers/profile.py`, `services/cv_parser.py` | PDF → text (pypdf) → skills / languages / years of experience. Only the text is stored, not the file. |
| Skill extraction | `services/skills.py` | Taxonomy of ~120 canonical skills + aliases, ambiguity-aware (e.g. `Go`, `R`). |
| Matching | `services/matching.py` | **60 %** skill overlap · **25 %** semantic similarity (TF-IDF cosine CV ↔ job) · **15 %** preferences (country, remote, language, seniority, visa, salary). Returns matched/missing skills + explanation lines. |
| How to apply | `services/apply_info.py` | Official link, generated steps, detected documents (CV, cover letter, portfolio, work permit…), deadline, contact e-mail, visa-sponsorship signal. |
| Ingestion | `app/ingestion/` | Connectors → `RawJob` → normalise → dedup (`sha256(title|company|city)`) → upsert → expire. Run history in `ingestion_runs`. |
| Alerts | `services/alerts.py` | Daily (07:00 UTC) / weekly (Mon) e-mail digest of new jobs ≥ 60 % match. Without SMTP config, e-mails are logged. |
| Admin | `app/routers/admin.py` | `POST /admin/ingest`, `GET /admin/health` for users in `ADMIN_EMAILS`. |

### API overview
`POST /auth/register|login|google|refresh|logout` · `GET /auth/me` ·
`GET|PUT /profile` · `POST /profile/cv` ·
`GET /jobs?q=&country=&city=&contract_type=&seniority=&remote=&salary_min=&language=&visa=&sort=match|date&page=` ·
`GET /jobs/facets` · `GET /jobs/{id}` ·
`GET|POST /tracker` · `PATCH|DELETE /tracker/{id}` · `POST /admin/ingest` · `GET /admin/health`

## Before production
- Replace `create_all` with **Alembic** migrations.
- Move ingestion + digests to a dedicated worker (Celery/RQ or a cron container) and set `RUN_SCHEDULER=false` on API replicas.
- Upgrade semantic matching to embeddings (e.g. `sentence-transformers` multilingual model + **pgvector**) — the
  `semantic_scores()` function is the single swap point. Ranking is currently computed in-process over the 600
  most recent filtered jobs.
- Postgres full-text search (`tsvector`) instead of `ILIKE` for keywords.
- Rate limiting on `/auth/*`, e-mail verification, password reset, GDPR export/delete endpoints.
- Push notifications (Web Push) alongside e-mail digests.

## Phase 2 — AI features (Claude)

Set `ANTHROPIC_API_KEY` in `backend/.env` (get one at console.anthropic.com). Without a key everything still
works: CV upload falls back to the keyword extractor and the tips button shows "AI not configured".

| Feature | Endpoint | How |
|---|---|---|
| **CV data extraction** | `POST /profile/cv` | The PDF is sent to Claude as a document (handles multi-column layouts and scanned CVs). Structured output (`services/ai_schemas.CvData`): contact, headline, summary, experience timeline, education, certifications, skills, languages with CEFR level, experience level. Merged into the profile; stored in `profiles.cv_data`. Effort `low`. |
| **AI CV tips per job** | `GET` (cached only, free) / `POST` (generate) `/jobs/{id}/cv-tips?locale=en\|fr\|ar` | Structured output (`CvTips`): fit summary, strengths to highlight, prioritised CV changes with example rewrites, skill gaps (must-have vs nice-to-have) with how to close them, ATS keywords, application-language advice — written in the UI language. Effort `medium`. |

Implementation notes (`backend/app/services/ai.py`):
- Model `claude-opus-5-5` (override with `AI_MODEL`), structured outputs via `output_config.format` + Pydantic validation.
- **Prompt caching**: system prompt + the user's CV form the cached prefix; the job ad comes after it, so tips for
  several jobs reuse the cached CV.
- **Cost controls**: tips cached per (user, job, CV version, language) in `cv_tips`; `AI_TIPS_DAILY_LIMIT` per user (default 20).
- Server-side refusal fallback enabled (`fallbacks: "default"`); refusals, truncation, rate limits, auth and network
  errors map to clear HTTP errors.
- Prompts forbid inventing experience — tips only reframe what is really in the CV.
- **GDPR**: CVs are sent to Anthropic for processing — mention this in your privacy policy (the upload hint already discloses it).

## 🤖 Autopilot (personal job-application automation)

Every day at `AUTOPILOT_HOUR` (`TIMEZONE`) the server ingests fresh jobs, picks the best new matches
(`auto_min_score`, at most `auto_max_per_day`), and has Claude write a cover letter for each in the job ad's language.
You get them on **Telegram** with buttons, or on the **Autopilot** page (where you can edit letters):

| Job type | What happens |
|---|---|
| Ad asks for applications by **email** | **📤 Send** emails the employer from *your* address (SMTP) with the letter as the body and your CV PDF attached, BCC to you. Sent once only; tracker → Applied. |
| Ad uses a **website form** (most ATS) | **🔗 Open job** + 📝 letter to paste + **✅ I applied**. Filling third-party ATS forms automatically is deliberately not done (CAPTCHAs, account creation, against their terms). |

Nothing is ever sent without your tap. Code: `services/autopilot.py`, `services/telegram.py` (long polling — no
webhook/public URL needed), `routers/autopilot.py`. **Deploy it with [DEPLOY.md](DEPLOY.md)** so it runs while your PC is off.

## Roadmap — rest of Phase 2
Cover-letter drafts (user edits before sending) · skill-gap dashboard (aggregate `jobs.skills`
by target countries) · salary insights & cost of living · relocation guides (visa, work permit, EU Blue Card) ·
company pages & ratings · Chrome extension to save jobs · full admin dashboard (ingestion health, moderation).
