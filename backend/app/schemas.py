from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GoogleIn(BaseModel):
    id_token: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str | None
    locale: str


class Language(BaseModel):
    code: str = Field(min_length=2, max_length=3)
    level: str = "B2"


class ProfileIn(BaseModel):
    headline: str | None = None
    experience_level: Literal["junior", "mid", "senior", "lead"] = "mid"
    years_experience: int | None = Field(default=None, ge=0, le=60)
    skills: list[str] = []
    languages: list[Language] = []
    countries: list[str] = []
    salary_min: int | None = Field(default=None, ge=0)
    remote_pref: Literal["remote", "hybrid", "onsite", "any"] = "any"
    needs_visa: bool = False
    alert_frequency: Literal["none", "daily", "weekly"] = "weekly"
    locale: Literal["en", "fr", "ar"] | None = None


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    headline: str | None
    experience_level: str
    years_experience: int | None
    skills: list[str]
    languages: list[Language]
    countries: list[str]
    salary_min: int | None
    remote_pref: str
    needs_visa: bool
    alert_frequency: str
    cv_filename: str | None
    cv_data: dict | None = None


class Match(BaseModel):
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    explanation: list[str]


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    company: str
    country: str | None
    city: str | None
    remote: bool
    contract_type: str | None
    seniority: str | None
    salary_min: float | None
    salary_max: float | None
    currency: str | None
    skills: list[str]
    visa_sponsorship: bool | None
    posted_at: datetime | None
    source: str
    attribution: str
    match: Match | None = None


class JobDetail(JobSummary):
    description: str
    languages: list[str]
    source_url: str
    apply_url: str
    apply_steps: list[str]
    documents: list[str]
    deadline: datetime | None
    contact: str | None
    is_active: bool
    tracker_status: str | None = None


class JobPage(BaseModel):
    items: list[JobSummary]
    total: int
    page: int
    page_size: int


TrackerStatus = Literal["saved", "applied", "interview", "offer", "rejected"]


class TrackerIn(BaseModel):
    job_id: int
    status: TrackerStatus = "saved"
    notes: str | None = None


class TrackerUpdate(BaseModel):
    status: TrackerStatus | None = None
    notes: str | None = None


class TrackerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    notes: str | None
    updated_at: datetime
    job: JobSummary
