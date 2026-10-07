"""Job <-> profile matching.

score = 60% skill overlap + 25% semantic similarity (TF-IDF cosine of CV/profile text vs job text)
        + 15% preference fit (country, remote, language, seniority, visa).
Every score comes with a human-readable explanation.
"""
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models import Job, Profile
from .skills import SKILL_TAXONOMY, extract_skills, normalize_skill

W_SKILLS, W_SEMANTIC, W_PREFS = 0.60, 0.25, 0.15
SENIORITY_ORDER = ["junior", "mid", "senior", "lead"]


@dataclass
class MatchResult:
    score: int
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    explanation: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__


def job_required_skills(job: Job) -> list[str]:
    skills = [s for s in (normalize_skill(x) for x in (job.skills or [])) if s in SKILL_TAXONOMY]
    if not skills:
        skills = extract_skills(f"{job.title}\n{job.description}")
    # keep the most relevant ones; long tails of incidental mentions hurt explanations
    return list(dict.fromkeys(skills))[:12]


def profile_text(profile: Profile) -> str:
    return " ".join(filter(None, [profile.headline or "", " ".join(profile.skills or []), profile.cv_text or ""]))


def semantic_scores(profile: Profile, jobs: list[Job]) -> list[float]:
    ptext = profile_text(profile)
    if not ptext.strip() or not jobs:
        return [0.0] * len(jobs)
    docs = [ptext] + [f"{j.title} {j.title} {j.description[:4000]}" for j in jobs]
    try:
        matrix = TfidfVectorizer(stop_words="english", max_features=20000, sublinear_tf=True).fit_transform(docs)
    except ValueError:  # empty vocabulary
        return [0.0] * len(jobs)
    sims = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    # raw TF-IDF cosines between a CV and a job ad rarely exceed ~0.4; rescale to 0..1
    return [min(1.0, float(s) / 0.4) for s in sims]


def preference_fit(profile: Profile, job: Job) -> tuple[float, list[str]]:
    points, total, notes = 0.0, 0.0, []

    if profile.countries:
        total += 1
        if job.remote or (job.country and job.country.lower() in [c.lower() for c in profile.countries]):
            points += 1
        else:
            notes.append(f"Located in {(job.country or '?').upper()}, outside your preferred countries")

    if profile.remote_pref and profile.remote_pref != "any":
        total += 1
        if profile.remote_pref == "remote" and job.remote:
            points += 1
        elif profile.remote_pref in ("onsite", "hybrid") and not job.remote:
            points += 1
        elif profile.remote_pref == "hybrid":
            points += 0.5
        else:
            notes.append("Work mode differs from your preference")

    if job.languages:
        total += 1
        spoken = {l.get("code") if isinstance(l, dict) else l for l in (profile.languages or [])}
        missing = [l for l in job.languages if l not in spoken]
        if not missing:
            points += 1
        else:
            notes.append("Requires language(s) you haven't listed: " + ", ".join(m.upper() for m in missing))

    if job.seniority in SENIORITY_ORDER and profile.experience_level in SENIORITY_ORDER:
        total += 1
        gap = abs(SENIORITY_ORDER.index(job.seniority) - SENIORITY_ORDER.index(profile.experience_level))
        points += {0: 1, 1: 0.5}.get(gap, 0)
        if gap >= 1:
            notes.append(f"Seniority is {job.seniority}; your level is {profile.experience_level}")

    if profile.needs_visa:
        total += 1
        if job.visa_sponsorship:
            points += 1
            notes.append("Mentions visa sponsorship / relocation support")
        elif job.visa_sponsorship is False:
            notes.append("States no visa sponsorship")
        else:
            points += 0.3
            notes.append("Visa sponsorship not mentioned — ask the employer")

    if profile.salary_min and job.salary_max:
        total += 1
        if job.salary_max >= profile.salary_min:
            points += 1
        else:
            notes.append("Salary range is below your expectation")

    return (points / total if total else 1.0), notes


def score_jobs(profile: Profile, jobs: list[Job]) -> list[MatchResult]:
    user_skills = {normalize_skill(s) for s in (profile.skills or [])}
    sem = semantic_scores(profile, jobs)
    results = []
    for job, s_sem in zip(jobs, sem):
        required = job_required_skills(job)
        matched = [s for s in required if s in user_skills]
        missing = [s for s in required if s not in user_skills]
        # Few detected skills => overlap is weak evidence (1/1 shouldn't mean 100%); lean on semantics instead.
        confidence = min(1.0, len(required) / 4)
        overlap = len(matched) / len(required) if required else 0.0
        s_skills = confidence * overlap + (1 - confidence) * s_sem
        s_prefs, pref_notes = preference_fit(profile, job)
        score = round(100 * (W_SKILLS * s_skills + W_SEMANTIC * s_sem + W_PREFS * s_prefs))

        explanation = []
        if required:
            line = f"You match {len(matched)}/{len(required)} required skills"
            if missing:
                line += "; missing: " + ", ".join(missing[:5])
            explanation.append(line)
        else:
            explanation.append("No explicit skill list; score based on profile/description similarity")
        if s_sem >= 0.6:
            explanation.append("Your experience is closely related to this role's description")
        explanation.extend(pref_notes)
        results.append(MatchResult(max(0, min(100, score)), matched, missing, explanation))
    return results
