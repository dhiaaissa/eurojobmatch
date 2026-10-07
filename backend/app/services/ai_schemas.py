"""Pydantic models for Claude's structured outputs. The JSON schema sent to the API is derived from these."""
from typing import Literal

from pydantic import BaseModel, Field


# ---------- CV extraction ----------

class CvLanguage(BaseModel):
    code: str = Field(description="ISO 639-1 code, lowercase, e.g. 'en', 'fr', 'ar'")
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2", "native"]


class CvExperience(BaseModel):
    title: str
    company: str
    location: str | None
    start: str | None = Field(description="YYYY-MM or YYYY")
    end: str | None = Field(description="YYYY-MM, YYYY, or null if current")
    highlights: list[str] = Field(description="Key achievements/responsibilities, max 5, concise")


class CvEducation(BaseModel):
    degree: str
    field: str | None
    institution: str
    start: str | None
    end: str | None


class CvData(BaseModel):
    full_name: str | None
    email: str | None
    phone: str | None
    location: str | None
    links: list[str] = Field(description="LinkedIn, GitHub, portfolio URLs")
    headline: str | None = Field(description="One-line professional title, e.g. 'Backend Engineer (Python)'")
    summary: str | None = Field(description="2-3 sentence professional summary in the CV's language")
    years_experience: int | None = Field(description="Total years of professional experience")
    experience_level: Literal["junior", "mid", "senior", "lead"]
    skills: list[str] = Field(description="Technical and professional skills, lowercase canonical names (e.g. 'python', 'react', 'project management')")
    languages: list[CvLanguage]
    experience: list[CvExperience]
    education: list[CvEducation]
    certifications: list[str]


# ---------- Cover letter (autopilot) ----------

class CoverLetter(BaseModel):
    language: str = Field(description="ISO 639-1 code of the language the letter is written in")
    subject: str = Field(description="Email subject line, e.g. 'Application: Senior Backend Engineer – Amina Haddad'")
    body: str = Field(description="Complete email body: greeting, 3 short paragraphs, closing, candidate's name. Plain text.")


# ---------- Per-job CV tips ----------

class MissingSkill(BaseModel):
    skill: str
    importance: Literal["must_have", "nice_to_have"]
    how_to_address: str = Field(description="Concrete way to close or present the gap (course, project, transferable experience)")


class CvImprovement(BaseModel):
    section: Literal["headline", "summary", "experience", "skills", "education", "projects", "languages", "format", "other"]
    suggestion: str
    example: str | None = Field(description="Rewritten bullet or line the candidate could paste, grounded in their real experience")


class CvTips(BaseModel):
    fit_summary: str = Field(description="2-3 sentences: how well the candidate fits and the main gap")
    strengths_to_highlight: list[str] = Field(description="Existing experience from the CV that matches this job and should be made prominent")
    missing_skills: list[MissingSkill]
    cv_improvements: list[CvImprovement] = Field(description="3-7 prioritized, job-specific changes")
    keywords_to_add: list[str] = Field(description="Terms from the job ad an ATS will look for that the CV lacks, only if truthful")
    application_language_note: str | None = Field(description="Advice about the language the application should be written in, if relevant")
