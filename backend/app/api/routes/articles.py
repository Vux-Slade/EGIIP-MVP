"""
Public and authenticated article discovery endpoints.
"""
import logging
import re
from math import ceil
from typing import Optional, List, Literal
from datetime import date, datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func, desc

from app.core.database import get_db
from app.models.article import Article, ArticleStatus, RelevanceLevel
from app.models.source import Source
from app.models.entity import Entity, ArticleEntity
from app.schemas.article import ArticleOut, ArticleListOut, SearchQuery, PlatformStats
from app.api.deps import get_current_user
from app.services.collection.rss import (
    fetch_feed,
    is_aggregator_name,
    publisher_name_from_url,
    resolved_publisher_name,
)
from app.tasks.processing_tasks import process_article_task

router = APIRouter(prefix="/articles", tags=["Articles"])
logger = logging.getLogger("egiip.api.articles")

DISCOVERY_TERMS = {
    "news": "",
    "youth": "youth opportunities",
    "jobs": "jobs vacancies careers",
    "scholarships": "scholarships bursaries",
    "grants": "grants funding opportunity",
    "training": "training internships apprenticeships",
    "tenders": "tenders procurement",
    "events": "events",
}

DISCOVERY_CATEGORY_TERMS = {
    "Politics and Governance": "politics",
    "Economy and Business": "business economy",
    "International Relations": "international diplomacy",
    "Maritime": "maritime vessel",
    "Security": "security",
    "Education": "education university",
    "Health": "health hospital",
    "Technology": "technology innovation",
    "Environment": "climate conservation",
    "Sports": "sports athletics",
    "Culture": "culture heritage",
    "Youth and Opportunities": "youth opportunities",
    "Breaking & Shocking News": "breaking",
    "Global & World Intelligence": "international diplomacy Russia SADC trade",
    "Other": "",
}


LOCAL_HOST_PATTERNS = [
    "%times.co.sz%",
    "%eswatiniobserver.com%",
    "%observer.org.sz%",
    "%eswatinipositivenews.online%",
    "%independentnews.co.sz%",
    "%insidebiz.co.sz%",
    "%swazilandnews.co.za%",
    "%tertiaryhub.co.sz%",
    "%jtmmedianetwork.com%",
    "%thenation.co.sz%",
    "%eswaculturemagazine.blogspot.com%",
]

LOCAL_PUBLISHER_NAMES = [
    "%Times of Eswatini%",
    "%Eswatini Observer%",
    "%Eswatini Positive News%",
    "%Independent News Eswatini%",
    "%Swaziland News%",
    "%Inside Business%",
    "%Tertiary Hub%",
    "%Culture Magazine%",
    "%JTM Media%",
    "%The Nation%",
]


def _to_out(article: Article, source_name: Optional[str] = None) -> ArticleOut:
    data = ArticleOut.model_validate(article)
    publisher_name = resolved_publisher_name(article.publisher_name, article.url)
    if publisher_name:
        data.source_name = publisher_name
    elif source_name:
        data.source_name = source_name
    elif article.source:
        data.source_name = article.source.name
    if article.source and is_aggregator_name(article.source.name):
        data.discovered_via = "Bing News search"
    return data


def _extract_deadline(text: Optional[str]) -> Optional[date]:
    if not text:
        return None
    match = re.search(
        r"\b(?:deadline|closing date|applications close|apply by|closes on)\b"
        r"\s*(?:is|on|:|-)?\s*"
        r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    for date_format in (
        "%Y-%m-%d", "%d %B %Y", "%d %b %Y",
        "%B %d %Y", "%b %d %Y", "%B %d, %Y", "%b %d, %Y",
    ):
        try:
            return datetime.strptime(match.group(1), date_format).date()
        except ValueError:
            continue
    return None


@router.get("", response_model=ArticleListOut)
def list_articles(
    q: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[ArticleStatus] = ArticleStatus.APPROVED,
    relevance_level: Optional[RelevanceLevel] = None,
    source_id: Optional[int] = None,
    scope: Optional[Literal["all", "international", "national"]] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Public discovery: by default returns only APPROVED articles.
    Analysts/admins can request other statuses via auth (checked in admin routes).
    """
    from sqlalchemy import not_
    query = db.query(Article).options(joinedload(Article.source))

    # Public discovery never exposes review, draft, or archived statuses.
    query = query.filter(Article.status == ArticleStatus.APPROVED)

    if scope == "international":
        for pat in LOCAL_HOST_PATTERNS:
            query = query.filter(not_(Article.url.ilike(pat)))
        for name in LOCAL_PUBLISHER_NAMES:
            query = query.filter(not_(Article.publisher_name.ilike(name)))
    elif scope == "national":
        local_conds = [Article.url.ilike(pat) for pat in LOCAL_HOST_PATTERNS] + [
            Article.publisher_name.ilike(name) for name in LOCAL_PUBLISHER_NAMES
        ]
        query = query.filter(or_(*local_conds))

    if q:
        q_raw = q.strip()
        words = re.findall(r"\b[\w'-]+\b", q_raw.lower())
        rel_words = [w for w in words if w in {level.value for level in RelevanceLevel}]
        if rel_words and not relevance_level:
            try:
                relevance_level = RelevanceLevel(rel_words[0])
            except ValueError:
                pass

        meaningful = [
            w for w in words
            if w not in {level.value for level in RelevanceLevel}
            and w not in {"and", "information", "info", "the", "a", "an", "all"}
        ]
        if not meaningful:
            meaningful = [
                w for w in words
                if w not in {"and", "the", "a", "an", "all", "information", "info", "news", "incidental", "direct", "indirect"}
            ]

        from sqlalchemy import and_, cast, String
        if meaningful:
            token_clauses = []
            for word in meaningful:
                like_word = f"%{word}%"
                token_clauses.append(
                    or_(
                        Article.title.ilike(like_word),
                        Article.summary.ilike(like_word),
                        Article.description.ilike(like_word),
                        Article.publisher_name.ilike(like_word),
                        cast(Article.categories, String).ilike(like_word),
                        cast(Article.keywords, String).ilike(like_word),
                    )
                )
            query = query.filter(and_(*token_clauses))
        elif not rel_words:
            like = f"%{q_raw}%"
            query = query.filter(
                or_(
                    Article.title.ilike(like),
                    Article.summary.ilike(like),
                    Article.description.ilike(like),
                    Article.publisher_name.ilike(like),
                )
            )
    if category:
        from sqlalchemy import cast, String
        if "Breaking" in category:
            query = query.filter(
                or_(
                    cast(Article.categories, String).ilike("%Breaking%"),
                    cast(Article.categories, String).ilike("%Shocking%"),
                    Article.is_featured.is_(True),
                    Article.title.ilike("%breaking%"),
                    Article.title.ilike("%tragedy%"),
                    Article.title.ilike("%marathon%"),
                    Article.title.ilike("%scandal%"),
                    Article.title.ilike("%crisis%"),
                    Article.title.ilike("%urgent%"),
                    Article.title.ilike("%investigation%"),
                    Article.title.ilike("%died%"),
                    Article.title.ilike("%arrest%"),
                )
            )
        elif "Global" in category or "World" in category:
            query = query.filter(
                or_(
                    cast(Article.categories, String).ilike("%International%"),
                    cast(Article.categories, String).ilike("%Global%"),
                    Article.title.ilike("%Russia%"),
                    Article.title.ilike("%Moscow%"),
                    Article.title.ilike("%SADC%"),
                    Article.title.ilike("%UN%"),
                    Article.title.ilike("%diplomacy%"),
                    Article.title.ilike("%trade%"),
                )
            )
        else:
            query = query.filter(cast(Article.categories, String).ilike(f"%{category}%"))
    if relevance_level:
        query = query.filter(Article.relevance_level == relevance_level)
    if source_id:
        query = query.filter(Article.source_id == source_id)
    if date_from:
        query = query.filter(Article.published_at >= date_from)
    if date_to:
        query = query.filter(Article.published_at <= date_to)

    total = query.count()
    items = (
        query.order_by(desc(Article.published_at).nullslast(), desc(Article.discovered_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return ArticleListOut(
        items=[_to_out(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if page_size else 1,
    )


@router.get("/latest", response_model=List[ArticleOut])
def latest_articles(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.status == ArticleStatus.APPROVED)
        .filter(Article.relevance_score >= 0.35)
        .order_by(desc(Article.discovered_at))
        .limit(limit)
        .all()
    )
    return [_to_out(a) for a in items]


@router.get("/national", response_model=List[ArticleOut])
def national_articles(
    limit: int = Query(6, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """
    Returns only articles from LOCAL Eswatini publishers (Times, Observer, Positive News, etc.).
    Used for the homepage lead story so the In Focus slot always shows domestic coverage.
    """
    from sqlalchemy import or_
    local_conds = [Article.url.ilike(pat) for pat in LOCAL_HOST_PATTERNS] + [
        Article.publisher_name.ilike(name) for name in LOCAL_PUBLISHER_NAMES
    ]
    items = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.status == ArticleStatus.APPROVED)
        .filter(or_(*local_conds))
        .order_by(desc(Article.discovered_at))
        .limit(limit)
        .all()
    )
    return [_to_out(a) for a in items]


@router.get("/international", response_model=List[ArticleOut])
def international_articles(
    limit: int = Query(6, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """
    Exclusively returns genuine reporting about Eswatini by publishers OUTSIDE Eswatini
    (e.g., France 24, SABC, BBC, Daily Maverick, Reuters, UN, Seattle Times, Herald).
    Strictly excludes domestic Eswatini publishers AND excludes incidental/irrelevant mentions.
    """
    from sqlalchemy import not_, func, or_

    query = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.status == ArticleStatus.APPROVED)
        .filter(Article.relevance_level.in_([RelevanceLevel.DIRECT, RelevanceLevel.INDIRECT]))
        .filter(Article.relevance_score >= 0.5)
    )
    for pat in LOCAL_HOST_PATTERNS:
        query = query.filter(not_(Article.url.ilike(pat)))
    for name in LOCAL_PUBLISHER_NAMES:
        query = query.filter(not_(Article.publisher_name.ilike(name)))

    query = query.filter(func.length(Article.title) >= 15)
    query = query.filter(not_(Article.title.ilike("Welcome%")))
    query = query.filter(not_(Article.title.ilike("MSN%")))
    query = query.filter(not_(Article.title.ilike("Home%")))
    query = query.filter(not_(Article.title.ilike("Index%")))
    query = query.filter(not_(Article.title.ilike("%Become an Independent%")))
    query = query.filter(not_(Article.title.ilike("%More news%")))
    query = query.filter(not_(Article.title.ilike("%Baltimore News%")))
    query = query.filter(not_(Article.title.ilike("%Business Technology Media%")))
    query = query.filter(not_(Article.title.ilike("%Videos and Sports Live Stream%")))
    query = query.filter(not_(Article.summary.ilike("%no matches found%")))
    query = query.filter(not_(Article.title.ilike("%no matches found%")))

    # Must specifically mention Eswatini / Swazi terms in title or high-confidence summary
    esw_title_clauses = [
        Article.title.ilike("%eswatini%"),
        Article.title.ilike("%swaziland%"),
        Article.title.ilike("%swazi%"),
        Article.title.ilike("%mswati%"),
        Article.title.ilike("%mbabane%"),
        Article.title.ilike("%manzini%"),
        Article.title.ilike("%sadc%"),
    ]
    esw_summary_clauses = [
        Article.summary.ilike("%eswatini%"),
        Article.summary.ilike("%swaziland%"),
        Article.summary.ilike("%swazi%"),
        Article.summary.ilike("%mswati%"),
    ]
    query = query.filter(or_(*esw_title_clauses, *esw_summary_clauses))

    items = (
        query
        .order_by(desc(Article.published_at).nullslast(), desc(Article.discovered_at))
        .limit(limit)
        .all()
    )
    return [_to_out(a) for a in items]


@router.get("/trending")
def trending(db: Session = Depends(get_db)):
    """Dynamic trending topics and full category counts across all approved articles."""
    articles = (
        db.query(Article.categories, Article.keywords, Article.title, Article.is_featured)
        .filter(Article.status == ArticleStatus.APPROVED)
        .all()
    )
    cat_counts = {}
    kw_counts = {}
    breaking_keywords = ("breaking", "tragedy", "marathon", "scandal", "crisis", "urgent", "investigation", "died", "arrest")
    breaking_count = 0

    for cats, kws, title, is_featured in articles:
        cats_list = cats or []
        for c in cats_list:
            cat_counts[c] = cat_counts.get(c, 0) + 1
        for k in (kws or [])[:5]:
            kw_counts[k] = kw_counts.get(k, 0) + 1

        t_lower = (title or "").lower()
        if (
            any("breaking" in c.lower() or "shocking" in c.lower() for c in cats_list)
            or is_featured
            or any(w in t_lower for w in breaking_keywords)
        ):
            breaking_count += 1

    if breaking_count > 0:
        cat_counts["Breaking & Shocking News"] = breaking_count

    all_cats = sorted(cat_counts.items(), key=lambda x: -x[1])
    top_cats = all_cats[:8]
    top_kws = sorted(kw_counts.items(), key=lambda x: -x[1])[:15]
    stories = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.status == ArticleStatus.APPROVED)
        .order_by(desc(Article.is_featured), desc(Article.relevance_score), desc(Article.discovered_at))
        .limit(6)
        .all()
    )
    return {
        "categories": [{"name": n, "count": c} for n, c in top_cats],
        "category_counts": [{"name": n, "count": c} for n, c in all_cats],
        "keywords": [{"name": n, "count": c} for n, c in top_kws],
        "stories": [_to_out(article) for article in stories],
    }


@router.get("/discover")
def discover_live_stories(
    q: Optional[str] = Query(None, max_length=100),
    kind: Literal["news", "youth", "jobs", "scholarships", "grants", "training", "tenders", "events"] = "news",
    category: Optional[str] = Query(None, max_length=64),
    location: Optional[str] = Query(None, max_length=80),
    closing_before: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Search public RSS discovery results for uncached news and opportunities."""
    search_query = (q or "").strip()
    if search_query and len(search_query) < 2:
        raise HTTPException(status_code=422, detail="Search query must contain at least 2 characters")
    interpreted_as_relevance = None
    relevance_terms = {level.value for level in RelevanceLevel}
    if search_query.casefold() in relevance_terms:
        interpreted_as_relevance = search_query.casefold()
        search_query = ""
    else:
        words = re.findall(r"\b[\w'-]+\b", search_query.lower())
        rel_in_words = [w for w in words if w in relevance_terms]
        if rel_in_words:
            interpreted_as_relevance = rel_in_words[0]
            non_noise = [
                w for w in words
                if w not in relevance_terms and w not in {"news", "and", "information", "info", "the", "a", "an", "all", "latest"}
            ]
            search_query = " ".join(non_noise)
        elif all(w in {"news", "and", "information", "info", "the", "a", "an", "all", "latest"} for w in words):
            search_query = ""

    location = (location or "").strip()
    category_term = DISCOVERY_CATEGORY_TERMS.get(category, category or "")
    query_parts = [
        part
        for part in (search_query, DISCOVERY_TERMS[kind], category_term, location)
        if part
    ]
    if not query_parts:
        query_parts.append("news")
    base_search_term = " ".join(query_parts)
    if not base_search_term:
        base_search_term = "news"
    has_country_term = any(
        country in base_search_term.casefold()
        for country in ("eswatini", "swaziland")
    )
    search_term = (
        base_search_term if has_country_term else f"{base_search_term} Eswatini"
    )
    alternate_search_term = (
        None if has_country_term else f"{base_search_term} Swaziland"
    )

    def search_feed(term: str, timeout: int):
        feed_url = "https://www.bing.com/news/search?" + urlencode({
            "q": term,
            "format": "rss",
        })
        return fetch_feed(feed_url, timeout=timeout)

    feed_result = search_feed(search_term, timeout=15)
    searched_terms = [search_term]
    entries = list(feed_result["entries"])
    if feed_result["error"] and alternate_search_term:
        alternate_result = search_feed(alternate_search_term, timeout=8)
        if not alternate_result["error"]:
            feed_result = alternate_result
            search_term = alternate_search_term
            entries = list(alternate_result["entries"])
            searched_terms = [alternate_search_term]
    elif (
        not feed_result["error"]
        and alternate_search_term
        and len(entries) < 10
    ):
        alternate_result = search_feed(alternate_search_term, timeout=8)
        if not alternate_result["error"]:
            entries.extend(alternate_result["entries"])
            searched_terms.append(alternate_search_term)
        else:
            logger.info(
                "Legacy-name search failed for %r: %s",
                alternate_search_term,
                alternate_result["error"],
            )

    unique_entries = []
    seen_urls = set()
    for entry in entries:
        entry_url = entry.get("url")
        if entry_url and entry_url not in seen_urls:
            unique_entries.append(entry)
            seen_urls.add(entry_url)

    if feed_result["error"]:
        logger.warning("Live search failed for %r: %s", search_term, feed_result["error"])
        raise HTTPException(status_code=502, detail="Live news search is temporarily unavailable")

    discovery_source = db.query(Source).filter(Source.name == "Bing News — Eswatini").first()
    items = []
    article_ids_to_process = []
    today = date.today()
    for entry in unique_entries:
        deadline = _extract_deadline(entry.get("description"))
        if closing_before and (
            deadline is None or deadline < today or deadline > closing_before
        ):
            continue
        existing = db.query(Article).filter(Article.url == entry["url"]).first()
        if existing:
            if existing.status == ArticleStatus.ARCHIVED or existing.is_duplicate:
                continue
            article = existing
            article.publisher_name = resolved_publisher_name(
                article.publisher_name or entry.get("publisher_name"),
                article.url,
            )
            if article.status == ArticleStatus.DISCOVERED:
                article_ids_to_process.append(article.id)
        else:
            # Pick best image from RSS feed entry (never from Unsplash or invented URLs)
            feed_image = None
            for candidate in (entry.get("image_candidates") or []):
                if candidate and candidate.strip().startswith(("http://", "https://")):
                    feed_image = candidate.strip()
                    break
            article = Article(
                source_id=discovery_source.id if discovery_source else None,
                external_id=entry.get("external_id"),
                title=entry["title"][:1020],
                url=entry["url"],
                publisher_name=resolved_publisher_name(
                    entry.get("publisher_name"), entry["url"]
                ),
                author=entry.get("author"),
                published_at=entry.get("published_at"),
                description=entry.get("description"),
                content_excerpt=entry.get("content_excerpt"),
                image_url=feed_image,
                status=ArticleStatus.DISCOVERED,
                is_sample=False,
            )
            db.add(article)
            db.flush()
            article_ids_to_process.append(article.id)

        items.append({
            "id": article.id,
            "title": article.title,
            "url": article.url,
            "source_name": resolved_publisher_name(
                article.publisher_name, article.url
            ) or (
                discovery_source.name if discovery_source else "Original publisher"
            ),
            "discovered_via": "Bing News",
            "deadline": deadline.isoformat() if deadline else None,
            "description": article.description,
            "image_url": article.image_url or (
                # pick first real candidate from feed entry (live call)
                next(
                    (c for c in (entry.get("image_candidates") or []) if c and c.strip().startswith(("http://", "https://"))),
                    None,
                )
            ),
            "categories": article.categories or ([category] if category else []),
            "published_at": article.published_at,
            "relevance_level": article.relevance_level.value if article.relevance_level else None,
            "status": article.status.value,
        })
        if len(items) == 10:
            break

    db.commit()
    try:
        for article_id in article_ids_to_process:
            process_article_task.delay(article_id)
    except Exception as exc:
        # Celery worker may be temporarily unavailable — still return results to users
        logger.warning("Could not queue processing for %r (Celery unavailable): %s", search_term, exc)

    return {
        "query": (q or "").strip(),
        "interpreted_as_relevance": interpreted_as_relevance,
        "search_term": search_term,
        "searched_terms": searched_terms,
        "kind": kind,
        "total": len(items),
        "items": items,
    }


@router.get("/stats", response_model=PlatformStats)
def platform_stats(db: Session = Depends(get_db)):
    total = db.query(func.count(Article.id)).scalar() or 0
    approved = db.query(func.count(Article.id)).filter(Article.status == ArticleStatus.APPROVED).scalar() or 0
    auto_published = (
        db.query(func.count(Article.id))
        .filter(Article.auto_published_at.isnot(None), Article.status == ArticleStatus.APPROVED)
        .scalar()
        or 0
    )
    pending = db.query(func.count(Article.id)).filter(Article.status == ArticleStatus.PENDING_REVIEW).scalar() or 0
    sources = db.query(func.count(Source.id)).scalar() or 0
    active_sources = db.query(func.count(Source.id)).filter(Source.status == "active").scalar() or 0
    entities = db.query(func.count(Entity.id)).scalar() or 0

    # Relevance distribution (approved)
    rel_dist = {}
    for level in RelevanceLevel:
        cnt = (
            db.query(func.count(Article.id))
            .filter(Article.status == ArticleStatus.APPROVED, Article.relevance_level == level)
            .scalar()
            or 0
        )
        rel_dist[level.value] = cnt

    return PlatformStats(
        total_articles=total,
        approved_articles=approved,
        auto_published_articles=auto_published,
        pending_review=pending,
        total_sources=sources,
        active_sources=active_sources,
        total_entities=entities,
        relevance_distribution=rel_dist,
        recent_discoveries=approved,
    )


@router.get("/{article_id}", response_model=ArticleOut)
def get_article(article_id: int, db: Session = Depends(get_db)):
    article = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.id == article_id)
        .first()
    )
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    # Public can only see approved
    if article.status != ArticleStatus.APPROVED:
        raise HTTPException(status_code=404, detail="Article not found")
    return _to_out(article)


@router.get("/{article_id}/entities")
def article_entities(article_id: int, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article or article.status != ArticleStatus.APPROVED:
        raise HTTPException(status_code=404, detail="Article not found")
    links = (
        db.query(ArticleEntity)
        .options(joinedload(ArticleEntity.entity))
        .filter(ArticleEntity.article_id == article_id)
        .all()
    )
    return [
        {
            "entity": {
                "id": l.entity.id,
                "name": l.entity.name,
                "type": l.entity.entity_type.value,
                "is_eswatini_related": l.entity.is_eswatini_related,
            },
            "mention_count": l.mention_count,
            "confidence": l.confidence,
        }
        for l in links
    ]
