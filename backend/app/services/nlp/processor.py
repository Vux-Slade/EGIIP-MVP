"""
Local NLP processing: NER (spaCy or fallback), summarization, keywords, dedup.
Falls back gracefully if spaCy model is unavailable.
"""
import hashlib
import re
from typing import List, Optional, Dict, Any, Tuple
from collections import Counter

from app.core.config import settings

# Attempt to load spaCy
_nlp = None
_SPACY_AVAILABLE = False

try:
    import spacy
    try:
        _nlp = spacy.load(settings.SPACY_MODEL)
        _SPACY_AVAILABLE = True
    except OSError:
        # Model not downloaded; try blank English for basic tokenization
        try:
            _nlp = spacy.blank("en")
            _SPACY_AVAILABLE = False
        except Exception:
            _nlp = None
except ImportError:
    _nlp = None


STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "was", "are", "were", "been", "be", "have",
    "has", "had", "do", "does", "did", "will", "would", "could", "should", "may",
    "might", "must", "shall", "can", "this", "that", "these", "those", "it", "its",
    "they", "them", "their", "we", "our", "you", "your", "he", "she", "his", "her",
    "not", "no", "yes", "if", "then", "than", "so", "such", "into", "over", "after",
    "before", "between", "under", "again", "further", "once", "here", "there",
    "when", "where", "why", "how", "all", "each", "few", "more", "most", "other",
    "some", "such", "only", "own", "same", "too", "very", "just", "also", "now",
}


def content_hash(text: str) -> str:
    """SHA-256 hash of normalized text for duplicate detection."""
    normalized = re.sub(r"\s+", " ", (text or "").lower().strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extractive_summary(text: str, max_sentences: int = 3, max_chars: int = 1500) -> str:
    """
    Simple extractive summarization: pick highest-scoring sentences
    based on word frequency (TF-like).
    """
    if not text or len(text.strip()) < 50:
        return (text or "")[:max_chars]

    # Split into sentences
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    sentences = [s.strip() for s in sentences if len(s.strip()) > 20]
    if not sentences:
        return text[:max_chars]

    if len(sentences) <= max_sentences:
        summary = " ".join(sentences)
        return summary[:max_chars]

    # Word frequency
    words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
    freq = Counter(w for w in words if w not in STOPWORDS)
    if not freq:
        return " ".join(sentences[:max_sentences])[:max_chars]

    max_f = max(freq.values())
    # Score sentences
    scored = []
    for i, sent in enumerate(sentences):
        sent_words = re.findall(r"\b[a-zA-Z]{3,}\b", sent.lower())
        score = sum(freq.get(w, 0) / max_f for w in sent_words if w not in STOPWORDS)
        # Prefer earlier sentences slightly
        score += 0.1 * (1.0 / (i + 1))
        scored.append((score, i, sent))

    scored.sort(key=lambda x: (-x[0], x[1]))
    selected = sorted(scored[:max_sentences], key=lambda x: x[1])
    summary = " ".join(s[2] for s in selected)
    return summary[:max_chars]


def extract_keywords(text: str, top_n: int = 12) -> List[str]:
    """Simple keyword extraction via frequency + basic filtering."""
    if not text:
        return []
    words = re.findall(r"\b[a-zA-Z][a-zA-Z\-]{2,}\b", text.lower())
    filtered = [w for w in words if w not in STOPWORDS and len(w) > 2]
    counts = Counter(filtered)
    return [w for w, _ in counts.most_common(top_n)]


def extract_entities(text: str) -> List[Dict[str, Any]]:
    """
    Named entity recognition.
    Uses spaCy if available; otherwise heuristic patterns for key Eswatini entities.
    """
    entities: List[Dict[str, Any]] = []
    seen = set()

    if _nlp is not None and _SPACY_AVAILABLE:
        # Limit text length for performance
        doc = _nlp(text[:10000] if text else "")
        for ent in doc.ents:
            if ent.label_ in ("PERSON", "ORG", "GPE", "LOC", "FAC", "EVENT", "PRODUCT"):
                key = (ent.text.lower(), ent.label_)
                if key not in seen and len(ent.text) > 1:
                    seen.add(key)
                    entities.append({
                        "name": ent.text.strip(),
                        "type": _map_spacy_label(ent.label_),
                        "label": ent.label_,
                        "start": ent.start_char,
                        "end": ent.end_char,
                    })
    else:
        # Fallback heuristic NER for common patterns
        entities.extend(_heuristic_entities(text or ""))

    return entities


def _map_spacy_label(label: str) -> str:
    mapping = {
        "PERSON": "person",
        "ORG": "organization",
        "GPE": "location",
        "LOC": "location",
        "FAC": "organization",
        "EVENT": "event",
        "PRODUCT": "other",
    }
    return mapping.get(label, "other")


def _heuristic_entities(text: str) -> List[Dict[str, Any]]:
    """Regex-based entity extraction when spaCy is unavailable."""
    results = []
    patterns = [
        (r"\b(King Mswati(?:\s+III)?)\b", "person"),
        (r"\b(Eswatini|Swaziland)\b", "location"),
        (r"\b(Mbabane|Manzini|Lobamba|Ezulwini)\b", "location"),
        (r"\b(University of Eswatini|UNISWA)\b", "organization"),
        (r"\b(Central Bank of Eswatini)\b", "organization"),
        (r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", "person"),  # simple proper names
    ]
    seen = set()
    for pat, etype in patterns:
        for m in re.finditer(pat, text):
            name = m.group(1) if m.lastindex else m.group(0)
            key = name.lower()
            if key not in seen and len(name) > 2:
                seen.add(key)
                results.append({
                    "name": name,
                    "type": etype,
                    "label": etype.upper(),
                    "start": m.start(),
                    "end": m.end(),
                })
    return results[:30]


def detect_duplicate(hash1: str, existing_hashes: set) -> bool:
    return hash1 in existing_hashes


def process_article_text(
    title: str,
    description: Optional[str] = None,
    content: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Full NLP pipeline for an article.
    Returns summary, keywords, entities, content_hash.
    Prefers TF-IDF keywords when scikit-learn is available.
    """
    combined = " ".join(filter(None, [title, description, content]))
    summary_source = content or description or title or ""

    try:
        from app.services.nlp.similarity import tfidf_keywords, SKLEARN_AVAILABLE
        if SKLEARN_AVAILABLE and combined.strip():
            kws = tfidf_keywords([combined], top_n=12)[0]
        else:
            kws = extract_keywords(combined)
    except Exception:
        kws = extract_keywords(combined)

    return {
        "summary": extractive_summary(summary_source),
        "keywords": kws,
        "entities": extract_entities(combined),
        "content_hash": content_hash(combined),
        "spacy_available": _SPACY_AVAILABLE,
    }
