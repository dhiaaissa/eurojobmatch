import logging
import re
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, get_or_create_profile
from ..models import Profile, User
from ..schemas import ProfileIn, ProfileOut
from ..services.ai import AIError, extract_cv
from ..services.ai_schemas import CvData
from ..services.cv_parser import parse_cv
from ..services.skills import normalize_skill

router = APIRouter(prefix="/profile", tags=["profile"])
log = logging.getLogger(__name__)
CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2", "native"]


@router.get("", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_or_create_profile(user, db)


@router.put("", response_model=ProfileOut)
def update_profile(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(user, db)
    data = body.model_dump()
    if (locale := data.pop("locale")) is not None:
        user.locale = locale
    data["skills"] = list(dict.fromkeys(normalize_skill(s) for s in data["skills"] if s.strip()))
    data["countries"] = [c.lower() for c in data["countries"]]
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    return p


@router.post("/cv")
def upload_cv(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read a PDF CV, extract structured data with Claude (keyword extractor as fallback) and merge it into
    the profile. The PDF is kept privately so the autopilot can attach it to email applications.
    Sync endpoint on purpose: the Claude call is blocking, FastAPI runs it in a worker thread."""
    data = file.file.read()
    if len(data) > get_settings().upload_max_mb * 1024 * 1024:
        raise HTTPException(413, "File too large")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "Only PDF files are supported")
    try:
        parsed = parse_cv(data)
    except Exception:  # noqa: BLE001 - malformed PDFs
        raise HTTPException(422, "Could not read this PDF")

    cv: CvData | None = None
    ai_error = None
    try:
        # Scanned PDFs have no text layer; Claude reads the PDF pages directly, so still try.
        cv = extract_cv(data, parsed["text"])
    except AIError as e:
        ai_error = str(e)
        log.warning("AI CV extraction unavailable, using keyword extractor: %s", e)

    p = get_or_create_profile(user, db)
    p.cv_text = parsed["text"][:50000]
    p.cv_filename = (file.filename or "cv.pdf")[:255]
    p.cv_path = str(_store_pdf(user, data, cv))
    if cv:
        _merge_ai(p, cv)
    else:
        _merge_keywords(p, parsed)
    db.commit()
    return {
        "ai": cv is not None,
        "ai_error": ai_error,
        "skills": cv.skills if cv else parsed["skills"],
        "cv_data": p.cv_data if cv else None,
    }


def _store_pdf(user: User, data: bytes, cv: CvData | None) -> Path:
    """Keep the PDF so the autopilot can attach it to email applications. Named after the candidate,
    because recruiters see this filename."""
    name = (cv.full_name if cv and cv.full_name else user.name or "CV")
    safe = re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()).strip("_")
    folder = Path(get_settings().data_dir) / "cv" / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.pdf"):
        old.unlink()
    path = folder / f"CV_{safe or 'Candidate'}.pdf"
    path.write_bytes(data)
    return path.resolve()


def _merge_ai(p: Profile, cv: CvData) -> None:
    p.cv_data = cv.model_dump()
    if not p.cv_text.strip():  # scanned PDF: keep a text version for matching / tips
        p.cv_text = _cv_as_text(cv)
    p.skills = list(dict.fromkeys((p.skills or []) + [normalize_skill(s) for s in cv.skills if s.strip()]))
    langs = {l["code"]: l for l in (p.languages or [])}
    for l in cv.languages:
        current = langs.get(l.code)
        if not current or CEFR_ORDER.index(l.level) > CEFR_ORDER.index(current.get("level", "A1")):
            langs[l.code] = {"code": l.code, "level": l.level}
    p.languages = list(langs.values())
    p.headline = p.headline or cv.headline
    if cv.years_experience is not None:
        p.years_experience = cv.years_experience
        p.experience_level = cv.experience_level


def _merge_keywords(p: Profile, parsed: dict) -> None:
    p.skills = list(dict.fromkeys((p.skills or []) + parsed["skills"]))
    known = {l["code"] for l in (p.languages or [])}
    p.languages = (p.languages or []) + [{"code": c, "level": "B2"} for c in parsed["languages"] if c not in known]
    if parsed["years_experience"] and not p.years_experience:
        p.years_experience = parsed["years_experience"]
        p.experience_level = parsed["experience_level"]


def _cv_as_text(cv: CvData) -> str:
    lines = [cv.headline or "", cv.summary or "", "Skills: " + ", ".join(cv.skills)]
    for e in cv.experience:
        lines.append(f"{e.title} at {e.company} ({e.start or '?'} - {e.end or 'present'})")
        lines.extend(f"- {h}" for h in e.highlights)
    for ed in cv.education:
        lines.append(f"{ed.degree} {ed.field or ''}, {ed.institution}")
    return "\n".join(lines)
