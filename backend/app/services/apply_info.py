"""Derive the "How to apply" block (steps, documents, deadline, contact) from a job description."""
import re
from datetime import datetime

DOC_HINTS = {
    "CV / résumé": [r"\bcv\b", "resume", "résumé", "lebenslauf"],
    "Cover letter": ["cover letter", "motivation letter", "anschreiben", "lettre de motivation"],
    "Portfolio": ["portfolio", "github profile", "work samples"],
    "References": ["references", "referenzen"],
    "Diplomas / certificates": ["diploma", "degree certificate", "zeugnisse", "certificates"],
    "Work permit / right to work": ["work permit", "right to work", "eligible to work", "arbeitserlaubnis"],
    "Salary expectations": ["salary expectation", "gehaltsvorstellung", "prétentions salariales"],
    "Earliest start date": ["start date", "eintrittstermin", "notice period"],
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DEADLINE = re.compile(
    r"(?:deadline|apply by|closing date|bewerbungsfrist|date limite)[^0-9]{0,30}(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})",
    re.IGNORECASE,
)
_VISA_YES = re.compile(r"visa sponsorship|sponsor (?:your |a )?visa|relocation (?:support|package)|blue card", re.I)
_VISA_NO = re.compile(r"no (?:visa )?sponsorship|must (?:already )?have (?:the )?right to work|cannot sponsor", re.I)


def detect_documents(text: str) -> list[str]:
    low = (text or "").lower()
    docs = [name for name, pats in DOC_HINTS.items() if any(re.search(p, low) for p in pats)]
    if "CV / résumé" not in docs:
        docs.insert(0, "CV / résumé")
    return docs


def detect_contact(text: str) -> str | None:
    m = _EMAIL.search(text or "")
    return m.group(0).rstrip(".") if m else None


_APPLY_CONTEXT = re.compile(
    r"send|apply|application|applications|submit|cv|resume|résumé|bewerb|unterlagen|candidature|postuler|envoy|"
    r"solicitud|candidatura|sollicit|aplikacj", re.I)
_NOT_APPLY = re.compile(r"privacy|datenschutz|dpo|gdpr|no-?reply|unsubscribe|abuse|support@|info@example", re.I)


def detect_apply_email(text: str) -> str | None:
    """An address the ad explicitly asks applications to be sent to (not just any email in the text)."""
    for m in _EMAIL.finditer(text or ""):
        email = m.group(0).rstrip(".")
        before = text[max(0, m.start() - 160): m.start()]
        if _NOT_APPLY.search(email) or _NOT_APPLY.search(before[-60:]):
            continue
        if _APPLY_CONTEXT.search(before):
            return email
    return None


def detect_deadline(text: str) -> datetime | None:
    m = _DEADLINE.search(text or "")
    if not m:
        return None
    d, mo, y = (int(g) for g in m.groups())
    y = y + 2000 if y < 100 else y
    try:
        return datetime(y, mo, d)
    except ValueError:
        return None


def detect_visa(text: str) -> bool | None:
    if _VISA_NO.search(text or ""):
        return False
    if _VISA_YES.search(text or ""):
        return True
    return None


def build_steps(source_label: str, documents: list[str], languages: list[str], contact: str | None) -> list[str]:
    steps = [f"Open the official job posting (via {source_label}) using the 'Apply on official site' button."]
    steps.append("Prepare: " + ", ".join(documents) + ".")
    if languages:
        steps.append("Write your application in the posting's language (" + ", ".join(l.upper() for l in languages) + ").")
    steps.append("Tailor your CV to the required skills listed above, highlighting the ones you match.")
    steps.append("Submit through the employer's form or ATS — EuroJobMatch never submits on your behalf.")
    if contact:
        steps.append(f"Questions? Contact the recruiter at {contact}.")
    steps.append("Mark the job as 'Applied' in your tracker to keep follow-ups organised.")
    return steps
