import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from html import unescape

import httpx

USER_AGENT = "EuroJobMatchBot/0.1 (+https://eurojobmatch.example/bot; contact: admin@eurojobmatch.example)"


@dataclass
class RawJob:
    """Source-agnostic job, produced by every connector."""
    source: str
    source_id: str
    source_url: str
    attribution: str
    title: str
    company: str
    description: str
    apply_url: str
    location: str = ""
    country: str | None = None
    city: str | None = None
    remote: bool = False
    tags: list[str] = field(default_factory=list)
    contract_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    posted_at: datetime | None = None
    expires_at: datetime | None = None


class Connector:
    name: str = "base"
    label: str = "Base"

    def enabled(self) -> bool:
        return True

    def fetch(self) -> list[RawJob]:
        raise NotImplementedError

    @staticmethod
    def client() -> httpx.Client:
        return httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


# ---------- normalisation helpers ----------

EU_COUNTRIES = {
    "at": ["austria", "österreich", "wien", "vienna", "graz", "linz"],
    "be": ["belgium", "belgique", "belgië", "brussels", "bruxelles", "antwerp", "ghent"],
    "bg": ["bulgaria", "sofia"], "hr": ["croatia", "zagreb"], "cy": ["cyprus", "limassol", "nicosia"],
    "cz": ["czech", "czechia", "prague", "praha", "brno"],
    "dk": ["denmark", "copenhagen", "københavn", "aarhus"], "ee": ["estonia", "tallinn"],
    "fi": ["finland", "helsinki", "espoo", "tampere"],
    "fr": ["france", "paris", "lyon", "marseille", "toulouse", "bordeaux", "lille", "nantes", "nice"],
    "de": ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "frankfurt", "köln", "cologne",
           "stuttgart", "düsseldorf", "leipzig", "dresden", "hannover", "nürnberg", "bonn", "karlsruhe"],
    "gr": ["greece", "athens", "thessaloniki"], "hu": ["hungary", "budapest"],
    "ie": ["ireland", "dublin", "cork", "galway"],
    "it": ["italy", "italia", "rome", "roma", "milan", "milano", "turin", "torino", "bologna", "florence"],
    "lv": ["latvia", "riga"], "lt": ["lithuania", "vilnius", "kaunas"], "lu": ["luxembourg"], "mt": ["malta"],
    "nl": ["netherlands", "nederland", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague"],
    "pl": ["poland", "polska", "warsaw", "warszawa", "krakow", "kraków", "wroclaw", "wrocław", "gdansk", "poznan"],
    "pt": ["portugal", "lisbon", "lisboa", "porto"], "ro": ["romania", "bucharest", "cluj"],
    "sk": ["slovakia", "bratislava"], "si": ["slovenia", "ljubljana"],
    "es": ["spain", "españa", "madrid", "barcelona", "valencia", "seville", "malaga", "bilbao"],
    "se": ["sweden", "sverige", "stockholm", "gothenburg", "göteborg", "malmö"],
    # EEA / associated
    "no": ["norway", "oslo", "bergen"], "ch": ["switzerland", "schweiz", "suisse", "zurich", "zürich", "geneva", "basel", "bern", "lausanne"],
    "is": ["iceland", "reykjavik"], "gb": ["united kingdom", "uk", "england", "scotland", "london", "manchester", "edinburgh", "birmingham"],
}
EUROPE_HINTS = ["europe", "emea", "eu ", "european union", "cet", "cest"]

SENIORITY_PATTERNS = [
    ("lead", r"\b(lead|principal|head of|staff|architect|director)\b"),
    ("senior", r"\b(senior|sr\.?)\b"),
    ("junior", r"\b(junior|jr\.?|graduate|entry[- ]level|trainee|werkstudent|praktikum|intern(ship)?|stagiaire|alternance)\b"),
]


def clean_html(text: str) -> str:
    text = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def detect_country(location: str) -> str | None:
    low = f" {(location or '').lower()} "
    for code, words in EU_COUNTRIES.items():
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) for w in words):
            return code
    return None


def is_european(location: str) -> bool:
    low = f" {(location or '').lower()} "
    return detect_country(location) is not None or any(h in low for h in EUROPE_HINTS) or "worldwide" in low or "anywhere" in low


def detect_seniority(title: str) -> str:
    for level, pattern in SENIORITY_PATTERNS:
        if re.search(pattern, title or "", re.I):
            return level
    return "mid"


def normalize_contract(value: str | None) -> str | None:
    v = (value or "").lower()
    if not v:
        return None
    if any(k in v for k in ("intern", "praktik", "stage", "werkstudent")):
        return "internship"
    if any(k in v for k in ("contract", "freelance", "temporary", "befristet", "cdd")):
        return "contract"
    if "part" in v or "teilzeit" in v:
        return "part_time"
    if any(k in v for k in ("permanent", "full", "vollzeit", "cdi", "festanstellung")):
        return "permanent"
    return v[:20]


def _norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\([mwfdx]\s*/\s*[mwfdx](\s*/\s*[mwfdx])?\)|\(all genders?\)|\(h/f\)|\(f/h\)", " ", s)  # gender tags
    s = re.sub(r"\b(gmbh|ag|ltd|limited|inc|sas|sa|bv|b\.v\.|srl|spa|plc|se)\b", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def dedup_hash(title: str, company: str, location: str) -> str:
    key = "|".join(_norm_key(x) for x in (title, company, location))
    return hashlib.sha256(key.encode()).hexdigest()
