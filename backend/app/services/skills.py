"""Skill taxonomy and extraction.

Canonical skill -> list of aliases. Extraction is dictionary-based (fast, explainable,
no external calls). Extend the taxonomy or swap in an NER model later.
"""
import re

SKILL_TAXONOMY: dict[str, list[str]] = {
    # Languages
    "python": ["python"], "java": ["java"], "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript", "ts"], "c#": ["c#", "csharp", ".net c#"], "c++": ["c++", "cpp"],
    "c": ["c programming", "ansi c"], "go": ["golang", "go lang"], "rust": ["rust"], "php": ["php"],
    "ruby": ["ruby"], "kotlin": ["kotlin"], "swift": ["swift"], "scala": ["scala"], "r": ["r language", "r programming"],
    "dart": ["dart"], "sql": ["sql"], "bash": ["bash", "shell scripting"],
    # Frontend
    "react": ["react", "react.js", "reactjs"], "angular": ["angular", "angularjs"], "vue": ["vue", "vue.js", "vuejs"],
    "next.js": ["next.js", "nextjs"], "html": ["html", "html5"], "css": ["css", "css3", "scss", "sass"],
    "tailwind": ["tailwind", "tailwindcss"], "redux": ["redux"],
    # Backend / frameworks
    "node.js": ["node.js", "nodejs", "node"], "express": ["express", "express.js"], "nestjs": ["nestjs", "nest.js"],
    "django": ["django"], "flask": ["flask"], "fastapi": ["fastapi"], "spring": ["spring", "spring boot", "springboot"],
    ".net": [".net", "dotnet", "asp.net", ".net core"], "laravel": ["laravel"], "symfony": ["symfony"],
    "rails": ["rails", "ruby on rails"], "graphql": ["graphql"], "rest api": ["rest", "restful", "rest api"],
    "microservices": ["microservices", "microservice"],
    # Mobile
    "flutter": ["flutter"], "react native": ["react native"], "android": ["android"], "ios": ["ios"],
    # Data
    "postgresql": ["postgresql", "postgres"], "mysql": ["mysql", "mariadb"], "mongodb": ["mongodb", "mongo"],
    "redis": ["redis"], "elasticsearch": ["elasticsearch", "elastic search", "opensearch"], "kafka": ["kafka"],
    "rabbitmq": ["rabbitmq"], "spark": ["spark", "pyspark"], "airflow": ["airflow"], "dbt": ["dbt"],
    "pandas": ["pandas"], "machine learning": ["machine learning", "ml"], "deep learning": ["deep learning"],
    "pytorch": ["pytorch"], "tensorflow": ["tensorflow"], "nlp": ["nlp", "natural language processing"],
    "llm": ["llm", "llms", "large language models", "genai", "generative ai"], "power bi": ["power bi", "powerbi"],
    "tableau": ["tableau"], "excel": ["excel"],
    # Cloud / DevOps
    "aws": ["aws", "amazon web services"], "azure": ["azure"], "gcp": ["gcp", "google cloud"],
    "docker": ["docker"], "kubernetes": ["kubernetes", "k8s"], "terraform": ["terraform"], "ansible": ["ansible"],
    "ci/cd": ["ci/cd", "cicd", "continuous integration"], "github actions": ["github actions"], "jenkins": ["jenkins"],
    "gitlab": ["gitlab"], "git": ["git"], "linux": ["linux"],
    # Practices / other
    "agile": ["agile", "scrum", "kanban"], "testing": ["unit testing", "tdd", "pytest", "jest", "junit"],
    "security": ["cybersecurity", "security", "owasp"], "figma": ["figma"], "ux": ["ux", "user experience"],
    "sap": ["sap"], "salesforce": ["salesforce"], "project management": ["project management", "pmp", "prince2"],
    "accounting": ["accounting", "bookkeeping"], "sales": ["sales", "business development"],
    "marketing": ["marketing", "seo", "sem"], "customer support": ["customer support", "customer service"],
}

# Aliases that are common English words -> only match when written exactly with this case.
_CASE_SENSITIVE = {"go", "r", "c", "rust", "swift", "node", "spring", "express", "flask", "ts", "js", "ml", "sales",
                   "security", "excel", "agile", "rest", "ios", "android", "dart", "ux", "sap", "git"}

_patterns: list[tuple[str, re.Pattern]] = []
for canonical, aliases in SKILL_TAXONOMY.items():
    for alias in sorted(set(aliases), key=len, reverse=True):
        flags = 0 if alias in _CASE_SENSITIVE else re.IGNORECASE
        pat = re.escape(alias)
        if alias in _CASE_SENSITIVE:
            # match "Go", "GO", "go" only as standalone capitalised/upper tokens to cut false positives
            pat = f"(?:{re.escape(alias.capitalize())}|{re.escape(alias.upper())})"
            if alias in {"ios"}:
                pat = "iOS"
        _patterns.append((canonical, re.compile(rf"(?<![\w+#.]){pat}(?![\w+#])", flags)))


def normalize_skill(skill: str) -> str:
    s = skill.strip().lower()
    for canonical, aliases in SKILL_TAXONOMY.items():
        if s == canonical or s in aliases:
            return canonical
    return s


def extract_skills(text: str) -> list[str]:
    if not text:
        return []
    found: dict[str, int] = {}
    for canonical, pattern in _patterns:
        hits = len(pattern.findall(text))
        if hits:
            found[canonical] = found.get(canonical, 0) + hits
    return sorted(found, key=lambda k: -found[k])


LANGUAGE_HINTS = {
    "en": ["english"], "de": ["german", "deutsch", "deutschkenntnisse"], "fr": ["french", "français", "francais"],
    "es": ["spanish", "español"], "it": ["italian", "italiano"], "nl": ["dutch", "nederlands"],
    "pl": ["polish", "polski"], "pt": ["portuguese", "português"], "ar": ["arabic"], "sv": ["swedish"],
}


def extract_languages(text: str) -> list[str]:
    low = (text or "").lower()
    return [code for code, words in LANGUAGE_HINTS.items() if any(w in low for w in words)]
