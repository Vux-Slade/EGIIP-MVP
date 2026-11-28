"""Local-first news briefing, quality scoring, and publication decisions."""
import re
from typing import Dict, List, Optional

from app.core.config import settings
from app.models.article import RelevanceLevel
from app.services.nlp.processor import extractive_summary
from app.services.relevance.engine import RelevanceResult, compute_relevance


DANGLING_WORDS = {
    "to", "the", "a", "an", "in", "of", "for", "with", "by", "that", "at",
    "and", "or", "from", "as", "is", "on", "into", "onto", "about", "over",
    "after", "before", "between", "under", "but", "so", "than", "which",
    "who", "whom", "whose", "where", "when", "why", "how", "while", "though",
    "although", "because", "since", "until", "unless", "if", "new", "such",
    "its", "their", "our", "his", "her", "all", "some", "many", "several",
    "these", "those", "each", "every", "both", "few", "during", "being",
    "having", "including", "following", "across", "among", "per", "range",
}


def _clean_text_artifacts(text: str) -> str:
    if not text:
        return ""
    # Strip reading time prefixes e.g. "Reading Time: 3 minutes"
    t = re.sub(r"^Reading Time:\s*\d+\s*(?:minutes?|mins?)\s*", "", text, flags=re.I)
    # Strip publisher trailers e.g. "The post ... appeared first on ..."
    t = re.sub(r"The post .*? appeared first on .*?\.?", "", t, flags=re.I)
    # Normalize whitespaces
    return re.sub(r"\s+", " ", t).strip()


def _finish_sentence_cleanly(sentence: str) -> str:
    s = sentence.strip(" \t\r\n-–")
    if not s:
        return ""
    # Strip ellipsis
    s = re.sub(r"\[\s*\.\.\.\s*\]|\.{3,}|…", "", s).strip()
    # Strip trailing dangling words or possessives iteratively
    while True:
        s = re.sub(r"['’]s$|['’]$", "", s).strip()
        m = re.search(r"\s+([A-Za-z0-9'-]+)[.,;:\s]*$", s)
        if m and m.group(1).lower() in DANGLING_WORDS:
            s = s[:m.start()].strip(" \t\r\n-–,;:")
        else:
            break
    s = re.sub(r"[,;:\-–]+\s*$", "", s).strip()
    if not s:
        return ""
    if not re.search(r'[.!?][\"\'”’]?$', s):
        s += "."
    return s


def _clean_sentences(text: str) -> List[str]:
    cleaned = _clean_text_artifacts(text)
    if not cleaned:
        return []
    raw_pieces = re.split(r"(?<=[.!?])\s+", cleaned)
    full_sentences = []
    truncated_pieces = []
    for piece in raw_pieces:
        p = piece.strip(" -–\t\r\n")
        if len(p) < 25:
            continue
        has_ellipsis = bool(re.search(r"\[\s*\.\.\.\s*\]|\.{3,}|…", p))
        has_true_punct = bool(re.search(r'[.!?][\"\'”’]?$', p)) and not has_ellipsis
        if has_true_punct:
            s = _finish_sentence_cleanly(p)
            if s and len(s) >= 25:
                full_sentences.append(s)
        else:
            s = _finish_sentence_cleanly(p)
            if s and len(s) >= 25:
                truncated_pieces.append(s)
    if full_sentences:
        return full_sentences
    return truncated_pieces


def write_brief(title: str, description: Optional[str], excerpt: Optional[str]) -> Dict[str, object]:
    """Create a concise, readable brief and key points from collected metadata."""
    source_text = excerpt or description or ""
    sentences = _clean_sentences(source_text)
    points = []
    seen = set()
    for sentence in sentences:
        normalized = sentence.casefold()
        if normalized not in seen:
            clean_s = _finish_sentence_cleanly(sentence)
            if clean_s:
                points.append(clean_s)
                seen.add(normalized)
        if len(points) == 3:
            break

    if not points and description:
        cleaned_desc = _finish_sentence_cleanly(_clean_text_artifacts(description))
        if cleaned_desc and len(cleaned_desc) >= 25:
            points = [cleaned_desc]

    if points:
        brief = " ".join(points)
    else:
        brief = extractive_summary(title, max_sentences=2, max_chars=800)
        brief = _finish_sentence_cleanly(brief)

    brief = _finish_sentence_cleanly(brief[:settings.MAX_SUMMARY_LENGTH])

    return {
        "summary": brief,
        "key_points": points,
    }


def score_quality(title: str, description: Optional[str], excerpt: Optional[str]) -> float:
    """Score only observable title and feed/page metadata quality."""
    title_text = re.sub(r"\s+", " ", (title or "")).strip()
    body_text = re.sub(r"\s+", " ", " ".join(filter(None, [description, excerpt]))).strip()

    title_score = 0.9 if 25 <= len(title_text) <= 140 else 0.55
    if len(title_text) < 12 or title_text.isupper() or re.search(r"(?:\.\.\.|click here|watch:)", title_text, re.I):
        title_score -= 0.25

    body_score = 0.9 if len(body_text) >= 240 else 0.72 if len(body_text) >= 90 else 0.45 if body_text else 0.2
    return round(max(0.0, min(1.0, title_score * 0.35 + body_score * 0.65)), 3)


def assess_article(
    title: str,
    description: Optional[str],
    excerpt: Optional[str],
    author: Optional[str],
    source_reliability: float,
    source_url: Optional[str] = None,
    publisher: Optional[str] = None,
) -> Dict[str, object]:
    relevance = compute_relevance(
        title, description, excerpt, author,
        source_url=source_url, publisher=publisher,
    )
    quality = score_quality(title, description, excerpt)
    confidence = round(
        relevance.score * 0.7
        + quality * 0.2
        + max(0.0, min(1.0, source_reliability)) * 0.1,
        3,
    )
    brief = write_brief(title, description, excerpt)
    decision = publication_decision(relevance, quality, confidence)
    return {
        "relevance": relevance,
        "quality": quality,
        "confidence": confidence,
        "decision": decision,
        **brief,
    }


def publication_decision(
    relevance: RelevanceResult,
    quality: float,
    confidence: float,
) -> str:
    # All scraped news from configured feeds is auto-published immediately without admin approval
    if relevance.level == RelevanceLevel.NONE and relevance.score == 0.0:
        return "archive"
    return "auto_publish"
