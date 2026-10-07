import io
import re

from pypdf import PdfReader

from .skills import extract_languages, extract_skills


def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def estimate_years(text: str) -> int | None:
    m = re.findall(r"(\d{1,2})\+?\s*(?:years|yrs|ans|jahre)", text, re.IGNORECASE)
    years = [int(x) for x in m if 0 < int(x) < 45]
    return max(years) if years else None


def parse_cv(data: bytes) -> dict:
    text = pdf_to_text(data)
    years = estimate_years(text)
    level = None
    if years is not None:
        level = "junior" if years < 2 else "mid" if years < 5 else "senior" if years < 10 else "lead"
    return {
        "text": text,
        "skills": extract_skills(text),
        "languages": extract_languages(text),
        "years_experience": years,
        "experience_level": level,
    }
