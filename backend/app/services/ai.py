"""Claude-powered CV extraction and per-job CV tips.

- Structured outputs (output_config.format json_schema) -> validated with Pydantic.
- The PDF itself is sent as a document block, so Claude sees layout/columns that pypdf text loses.
- Prompt caching: stable system prompt + the user's CV are the cached prefix; the job ad comes after it,
  so tips for several jobs reuse the same cached CV.
- Server-side refusal fallback ("default") is enabled; refusals and truncation surface as AIError.
"""
import base64
import copy
import json
import logging
from functools import lru_cache

import anthropic
from pydantic import BaseModel, ValidationError

from ..config import get_settings
from .ai_schemas import CoverLetter, CvData, CvTips

log = logging.getLogger(__name__)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
LANGUAGE_NAMES = {"en": "English", "fr": "French", "ar": "Arabic"}


class AIError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    # Without an explicit key the SDK resolves ANTHROPIC_API_KEY / auth token / `ant auth login` profile.
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def _strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic JSON schema -> structured-outputs schema: inline $defs, every property required,
    no additionalProperties, drop keywords the API doesn't need (title/default)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            node = {k: walk(v) for k, v in node.items() if k not in ("title", "default")}
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            return node
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


def _call(*, system: list[dict], content: list[dict], output: type[BaseModel], effort: str, max_tokens: int):
    s = get_settings()
    try:
        response = _client().beta.messages.create(
            model=s.ai_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": _strict_schema(output)}},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise AIError("AI features are not configured (invalid or missing Anthropic API key).", 503)
    except anthropic.RateLimitError:
        raise AIError("The AI service is busy. Please try again in a minute.", 429)
    except anthropic.BadRequestError as e:
        log.error("Claude rejected request: %s", e.message)
        raise AIError("The AI service could not process this document.", 422)
    except anthropic.APIStatusError as e:
        log.error("Claude API error %s: %s", e.status_code, e.message)
        raise AIError("The AI service is temporarily unavailable.", 503 if e.status_code >= 500 else 502)
    except anthropic.APIConnectionError:
        raise AIError("Could not reach the AI service.", 503)
    except TypeError as e:  # no credentials at all: the SDK can't build auth headers
        if "api_key" in str(e) or "auth" in str(e).lower():
            raise AIError("AI features are not configured (no Anthropic API key).", 503)
        raise

    if response.stop_reason == "refusal":
        raise AIError("The AI declined to process this request.", 422)
    if response.stop_reason == "max_tokens":
        raise AIError("The AI response was too long and got cut off. Please try again.", 502)

    text = next((b.text for b in response.content if b.type == "text"), None)
    usage = response.usage
    log.info("Claude %s: in=%s cache_read=%s cache_write=%s out=%s", output.__name__, usage.input_tokens,
             usage.cache_read_input_tokens, usage.cache_creation_input_tokens, usage.output_tokens)
    try:
        return output.model_validate_json(text or "")
    except ValidationError:
        log.error("Invalid structured output (request %s): %s", response._request_id, (text or "")[:500])
        raise AIError("The AI returned an unexpected response. Please try again.", 502)


# ---------------- CV extraction ----------------

EXTRACT_SYSTEM = """You extract structured data from CVs/résumés for a European job-matching platform.

Rules:
- Extract only what the document states. Never invent employers, dates, degrees or skills. Use null or [] when absent.
- skills: concrete technical and professional skills (tools, languages, frameworks, methods, domains), lowercase
  canonical names ("javascript" not "JS", "kubernetes" not "k8s"). Include skills evidenced in experience bullets.
  Exclude soft-skill fluff ("team player", "motivated").
- languages: spoken languages with CEFR level. Map words like fluent→C1, native/mother tongue→native,
  intermediate→B1, basic→A2 when no level is given. The CV's own language counts at least as C1.
- experience_level from total professional experience: junior <2y, mid 2-5y, senior 5-10y, lead 10y+ or
  explicit lead/principal/head roles.
- Dates as YYYY-MM when the month is known, else YYYY. Current roles have end = null.
- The CV may be in any language (English, French, German, Arabic, ...); keep names and titles as written."""


def extract_cv(pdf_bytes: bytes | None, cv_text: str) -> CvData:
    if pdf_bytes:
        doc = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                              "data": base64.standard_b64encode(pdf_bytes).decode()}}
    else:
        doc = {"type": "text", "text": f"<cv>\n{cv_text}\n</cv>"}
    return _call(
        system=[{"type": "text", "text": EXTRACT_SYSTEM}],
        content=[doc, {"type": "text", "text": "Extract the structured CV data from this document."}],
        output=CvData, effort="low", max_tokens=16000,
    )


# ---------------- Per-job CV tips ----------------

TIPS_SYSTEM = """You are a senior European recruiter and CV coach. Given a candidate's CV and one job posting,
give specific, honest advice to improve the candidate's CV *for that job*.

Rules:
- Ground everything in the actual CV. Never suggest claiming experience, degrees or skills the candidate does not have;
  for real gaps, suggest how to close them (course, certification, side project) or which transferable experience to surface.
- Be specific to this job: quote its requirements and terminology. Generic advice ("use action verbs") only if the CV clearly needs it.
- example rewrites must reuse the candidate's real employers/projects and should add measurable impact where the CV implies it.
- Consider European norms: CV length (1-2 pages), photo/date-of-birth conventions in the job's country, Europass where
  common, and the language the application should be written in.
- Prioritize: the most impactful change first. Keep each item short and actionable."""


def cv_tips(cv_text: str, profile_summary: str, job, locale: str) -> CvTips:
    job_block = (
        f"<job>\nTitle: {job.title}\nCompany: {job.company}\n"
        f"Location: {job.city or ''} {(job.country or '').upper()}{' (remote)' if job.remote else ''}\n"
        f"Seniority: {job.seniority or 'unspecified'}\nRequired skills (detected): {', '.join(job.skills or []) or 'n/a'}\n"
        f"Description:\n{job.description[:12000]}\n</job>"
    )
    language = LANGUAGE_NAMES.get(locale, "English")
    return _call(
        system=[{"type": "text", "text": TIPS_SYSTEM}],
        content=[
            # Stable per user -> cached prefix shared by every job this user asks tips for.
            {"type": "text", "text": f"<candidate_profile>\n{profile_summary}\n</candidate_profile>\n<cv>\n{cv_text}\n</cv>",
             "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": f"{job_block}\n\nWrite all advice in {language}. "
                                     "Keep skill names, job-ad keywords and example CV lines in the language the CV/job uses."},
        ],
        output=CvTips, effort="medium", max_tokens=16000,
    )


COVER_SYSTEM = """You write job application emails for a candidate applying to European companies.
The email body is the cover letter; the candidate's CV is attached separately.

Rules:
- Write in the language of the job posting (German ad -> German, French ad -> French, otherwise English).
  Use the formal register expected in that country (e.g. "Sehr geehrte Damen und Herren", "Madame, Monsieur").
- Under 220 words. Three short paragraphs: why this role/company, 2-3 concrete matching achievements from the CV,
  availability/motivation and a call to action. No generic filler, no clichés, no exaggeration.
- Only use facts from the CV. Never invent experience, skills, degrees or numbers. Do not claim skills the CV lacks;
  if a key requirement is missing, focus on related real experience without pretending.
- If the candidate needs a visa/work permit, do not mention it unless the ad mentions sponsorship.
- No placeholders like [Company] — use the real names, or a neutral phrasing when unknown.
- Sign with the candidate's full name from the CV; add email/phone below the name if available."""


def cover_letter(cv_text: str, profile_summary: str, job, candidate_contact: str) -> CoverLetter:
    job_block = (
        f"<job>\nTitle: {job.title}\nCompany: {job.company}\n"
        f"Location: {job.city or ''} {(job.country or '').upper()}{' (remote)' if job.remote else ''}\n"
        f"Description:\n{job.description[:12000]}\n</job>"
    )
    return _call(
        system=[{"type": "text", "text": COVER_SYSTEM}],
        content=[
            {"type": "text", "text": f"<candidate_profile>\n{profile_summary}\n{candidate_contact}\n</candidate_profile>\n"
                                     f"<cv>\n{cv_text}\n</cv>", "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": f"{job_block}\n\nWrite the application email for this job."},
        ],
        output=CoverLetter, effort="medium", max_tokens=16000,
    )


def profile_summary(profile) -> str:
    return json.dumps({
        "headline": profile.headline, "experience_level": profile.experience_level,
        "years_experience": profile.years_experience, "skills": profile.skills, "languages": profile.languages,
        "target_countries": profile.countries, "needs_visa": profile.needs_visa,
    }, ensure_ascii=False, sort_keys=True)  # sorted -> byte-stable cache prefix
