"""
Eswatini Relevance Detection Engine.

Uses keyword matching, entity patterns, and contextual scoring
to classify articles as DIRECT, INDIRECT, INCIDENTAL, or NONE.
"""
import re
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

from app.models.article import RelevanceLevel
from app.core.config import settings


# Core geographic and political terms
ESWATINI_TERMS = {
    "primary": [
        r"\beswatini\b",
        r"\bkingdom of eswatini\b",
        r"\bswaziland\b",
        r"\bswazi\b",
        r"\beswatini'?s?\b",
        r"\bemaswati\b",
        r"\bliswati\b",
        r"\bemakhosi\b",
        r"\btinkhundla\b",
        r"\binkhundla\b",
        r"\bumphakatsi\b",
        r"\bliqoqo\b",
        r"\bingwenyama\b",
        r"\bndlovukati\b",
    ],
    "cities": [
        r"\bmbabane\b",
        r"\bmanzini\b",
        r"\blobamba\b",
        r"\bezulwini\b",
        r"\bsiteki\b",
        r"\bnhlangano\b",
        r"\bpigg'?s peak\b",
        r"\bmatsapha\b",
        r"\bmhlume\b",
        r"\bsimunye\b",
        r"\bbig bend\b",
        r"\bbulembu\b",
        r"\bbunya\b",
        r"\bngwenya\b",
        r"\bsiphofaneni\b",
        r"\blomahasha\b",
        r"\blavumisa\b",
        r"\bmalkerns\b",
        r"\bludzidzini\b",
        r"\blozitha\b",
        r"\bkwaluseni\b",
        r"\bluyengo\b",
        r"\bmankayane\b",
    ],
    "institutions": [
        r"\beswatini government\b",
        r"\bking mswati\b",
        r"\bmswati iii\b",
        r"\bswazi national\b",
        r"\beswatini defence\b",
        r"\beswatini police\b",
        r"\buniversity of eswatini\b",
        r"\buniswa\b",
        r"\beswatini revenue\b",
        r"\beswatini central bank\b",
        r"\bcentral bank of eswatini\b",
        r"\bcbe\b",
        r"\beswatini communications\b",
        r"\beswatini posts?\b",
        r"\brstp\b",
        r"\btlc\b",
        r"\bacc\b",
        r"\bpspf\b",
        r"\benpf\b",
        r"\befa\b",
        r"\breconstruction fund\b",
    ],
    "maritime_flag": [
        r"\beswatini flag\b",
        r"\bflag of eswatini\b",
        r"\bswazi flag\b",
        r"\bregistered in eswatini\b",
        r"\beswatini[- ]registered\b",
        r"\beswatini vessel\b",
        r"\beswatini ship\b",
    ],
    "regional": [
        r"\bsadc\b.*\beswatini\b",
        r"\beswatini\b.*\bsadc\b",
        r"\bcomesa\b.*\beswatini\b",
        r"\beswatini\b.*\bsouth africa\b",
        r"\beswatini\b.*\bmozambique\b",
    ],
}

# Compiled patterns
COMPILED_PATTERNS: Dict[str, List[re.Pattern]] = {
    cat: [re.compile(p, re.IGNORECASE) for p in patterns]
    for cat, patterns in ESWATINI_TERMS.items()
}

CATEGORY_KEYWORDS = {
    "Politics and Governance": [
        "election", "parliament", "government", "minister", "policy", "legislation",
        "constitution", "democracy", "opposition", "cabinet", "king", "monarchy",
    ],
    "Economy and Business": [
        "economy", "gdp", "trade", "investment", "business", "company", "market",
        "export", "import", "currency", "inflation", "unemployment", "tourism",
    ],
    "International Relations": [
        "diplomat", "embassy", "foreign", "bilateral", "treaty", "united nations",
        "african union", "sadc", "relations", "ambassador", "summit",
    ],
    "Maritime": [
        "vessel", "ship", "flag", "maritime", "port", "shipping", "cargo",
        "fleet", "registration", "imo", "seafarer",
    ],
    "Security": [
        "security", "defence", "military", "police", "crime", "terrorism",
        "border", "intelligence", "armed", "conflict",
    ],
    "Education": [
        "education", "university", "school", "student", "teacher", "academic",
        "scholarship", "curriculum",
    ],
    "Health": [
        "health", "hospital", "disease", "covid", "hiv", "medical", "clinic",
        "vaccine", "epidemic", "ministry of health",
    ],
    "Technology": [
        "technology", "digital", "internet", "telecom", "ict", "innovation",
        "software", "startup", "broadband",
    ],
    "Environment": [
        "environment", "climate", "conservation", "wildlife", "forest",
        "drought", "water", "pollution", "sustainability",
    ],
    "Sports": [
        "sport", "football", "soccer", "athletics", "olympic", "tournament",
        "championship", "cricket",
    ],
    "Culture": [
        "culture", "heritage", "festival", "music", "art", "tradition",
        "umhlanga", "reed dance", "ceremony",
    ],
    "Youth and Opportunities": [
        "youth", "young people", "jobs", "employment", "scholarship",
        "bursary", "internship", "apprenticeship", "training",
    ],
    "Breaking & Shocking News": [
        "breaking", "shocking", "urgent", "scandal", "investigation", "allegations",
        "arrest", "crisis", "disaster", "exposed", "outrage", "tragedy", "probe",
        "exclusive", "revelation", "bombshell",
    ],
}


@dataclass
class RelevanceResult:
    score: float
    level: RelevanceLevel
    reasons: List[str]
    matched_terms: List[str]
    categories: List[str]


def _count_matches(text: str, patterns: List[re.Pattern]) -> Tuple[int, List[str]]:
    matches = []
    count = 0
    for pat in patterns:
        found = pat.findall(text)
        if found:
            count += len(found)
            matches.extend(found if isinstance(found[0], str) else [m[0] if m else "" for m in found])
    return count, list(set(m.lower() for m in matches if m))


def compute_relevance(
    title: str,
    description: Optional[str] = None,
    content: Optional[str] = None,
    author: Optional[str] = None,
    source_url: Optional[str] = None,
    publisher: Optional[str] = None,
) -> RelevanceResult:
    """
    Score an article for Eswatini relevance.
    Returns score 0.0–1.0 and classification.
    """
    parts = [title or ""]
    if description:
        parts.append(description)
    if content:
        # Limit content length for scoring performance
        parts.append(content[:8000])
    if author:
        parts.append(author)

    full_text = " ".join(parts).lower()
    title_lower = (title or "").lower()

    reasons: List[str] = []
    matched: List[str] = []
    score = 0.0

    # Check if publisher or source_url is directly from an Eswatini publisher
    known_eswatini_markers = (
        "observer", "times.co.sz", "swazilandnews", "positivenews",
        "independentnews", "insidebiz", "tertiaryhub", "jtmmedia",
        "thenation.co.sz", "eswaculture", ".sz"
    )
    is_national_source = False
    source_check = f"{source_url or ''} {publisher or ''}".lower()
    if any(m in source_check for m in known_eswatini_markers):
        is_national_source = True
        score += 0.50
        reasons.append("National Eswatini Media source")

    # Primary terms in title = very strong signal
    primary_title, terms = _count_matches(title_lower, COMPILED_PATTERNS["primary"])
    if primary_title:
        score += 0.55
        reasons.append(f"Primary Eswatini term(s) in title ({primary_title})")
        matched.extend(terms)

    # Primary terms in body
    primary_body, terms = _count_matches(full_text, COMPILED_PATTERNS["primary"])
    if primary_body and not primary_title:
        score += min(0.40, 0.12 * primary_body)
        reasons.append(f"Primary Eswatini term(s) in content ({primary_body})")
        matched.extend(terms)
    elif primary_body and primary_title:
        score += min(0.15, 0.05 * primary_body)
        matched.extend(terms)

    # Cities in title = strong signal (e.g. Mbabane, Manzini)
    city_title, terms = _count_matches(title_lower, COMPILED_PATTERNS["cities"])
    if city_title:
        score += 0.40
        reasons.append(f"Eswatini city/location in title ({city_title})")
        matched.extend(terms)

    # Cities in body
    city_hits, terms = _count_matches(full_text, COMPILED_PATTERNS["cities"])
    if city_hits and not city_title:
        score += min(0.30, 0.12 * city_hits)
        reasons.append(f"Eswatini city/location mention(s) ({city_hits})")
        matched.extend(terms)

    # Institutions / government in title
    inst_title, terms = _count_matches(title_lower, COMPILED_PATTERNS["institutions"])
    if inst_title:
        score += 0.40
        reasons.append(f"Eswatini institution in title ({inst_title})")
        matched.extend(terms)

    # Institutions / government in body
    inst_hits, terms = _count_matches(full_text, COMPILED_PATTERNS["institutions"])
    if inst_hits and not inst_title:
        score += min(0.35, 0.15 * inst_hits)
        reasons.append(f"Eswatini institution/government mention(s) ({inst_hits})")
        matched.extend(terms)

    # If it's a national Eswatini source and has any local mention (or general local reporting), boost to direct
    if is_national_source:
        score = max(score, 0.75)

    # Maritime / flag of convenience signals
    mar_hits, terms = _count_matches(full_text, COMPILED_PATTERNS["maritime_flag"])
    if mar_hits:
        score += min(0.35, 0.15 * mar_hits)
        reasons.append(f"Maritime / flag-related mention(s) ({mar_hits})")
        matched.extend(terms)

    # Regional context
    reg_hits, terms = _count_matches(full_text, COMPILED_PATTERNS["regional"])
    if reg_hits:
        score += min(0.20, 0.08 * reg_hits)
        reasons.append(f"Regional context with Eswatini ({reg_hits})")
        matched.extend(terms)

    # Cap score
    score = min(1.0, score)

    # Classify level
    if score >= 0.50 or (is_national_source and (city_hits or inst_hits or primary_body or primary_title)):
        level = RelevanceLevel.DIRECT
    elif score >= 0.30:
        level = RelevanceLevel.INDIRECT
    elif score > 0.0:
        level = RelevanceLevel.INCIDENTAL
    else:
        level = RelevanceLevel.NONE
        if not reasons:
            reasons.append("No significant Eswatini-related signals detected")

    # Simple category suggestion
    categories = suggest_categories(full_text)

    return RelevanceResult(
        score=round(score, 4),
        level=level,
        reasons=reasons,
        matched_terms=list(set(matched)),
        categories=categories,
    )


def suggest_categories(text: str, top_n: int = 3) -> List[str]:
    """Suggest categories from whole-word keyword matches."""
    text_lower = re.sub(r"\s+", " ", text.lower())
    scores = {}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        s = 0
        for keyword in keywords:
            forms = [keyword]
            if " " not in keyword:
                forms.append(
                    keyword[:-1] + "ies" if keyword.endswith("y") else keyword + "s"
                )
            if any(
                re.search(
                    r"(?<!\w)" + re.escape(form) + r"(?!\w)",
                    text_lower,
                )
                for form in forms
            ):
                s += 1
        if s > 0:
            scores[cat] = s
    sorted_cats = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [c[0] for c in sorted_cats[:top_n]] or ["Other"]


def is_relevant(result: RelevanceResult, min_level: RelevanceLevel = RelevanceLevel.INCIDENTAL) -> bool:
    order = [RelevanceLevel.NONE, RelevanceLevel.INCIDENTAL, RelevanceLevel.INDIRECT, RelevanceLevel.DIRECT]
    return order.index(result.level) >= order.index(min_level)
