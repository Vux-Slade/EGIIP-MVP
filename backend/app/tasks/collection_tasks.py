"""
Celery tasks for information collection.
"""
import logging
from datetime import datetime, timezone, timedelta

from app.tasks.celery_app import celery_app
from app.core.database import SessionLocal
from app.models.source import Source, SourceStatus, SourceType
from app.models.collection import CollectionRun, CollectionRunStatus
from app.models.article import Article, ArticleStatus
from app.services.collection.rss import fetch_feed, is_url_safe
from app.services.collection.extract import extract_article_content
from app.services.relevance.engine import compute_relevance, is_relevant
from app.models.article import RelevanceLevel
from app.core.config import settings
from app.services.agents.media_agent import select_image
from app.tasks.processing_tasks import process_article_task

logger = logging.getLogger("egiip.tasks.collection")


def _source_is_due(source: Source, now: datetime) -> bool:
    last_fetched_at = source.last_fetched_at
    if last_fetched_at is None:
        return True
    if last_fetched_at.tzinfo is None:
        last_fetched_at = last_fetched_at.replace(tzinfo=timezone.utc)
    interval = max(source.fetch_interval_minutes or 60, 1)
    return last_fetched_at <= now - timedelta(minutes=interval)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def collect_source(self, source_id: int):
    """Fetch articles from a single source and enqueue processing."""
    db = SessionLocal()
    run = None
    try:
        source = db.query(Source).filter(Source.id == source_id).first()
        if not source or source.status != SourceStatus.ACTIVE:
            return {"status": "skipped", "reason": "source not active"}
        if source.source_type != SourceType.RSS:
            return {"status": "skipped", "reason": "source type is not supported for collection"}

        run = CollectionRun(
            source_id=source.id,
            status=CollectionRunStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        if not is_url_safe(source.url):
            source.last_error = "URL failed safety check"
            source.consecutive_failures += 1
            run.status = CollectionRunStatus.FAILED
            run.error_message = source.last_error
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            logger.error("Collection blocked for source %s: unsafe feed URL", source.id)
            return {"status": "error", "reason": "unsafe url"}

        result = fetch_feed(source.url)
        if result["error"]:
            run.status = CollectionRunStatus.FAILED
            run.error_message = result["error"]
            run.finished_at = datetime.now(timezone.utc)
            source.last_error = result["error"]
            source.consecutive_failures += 1
            if source.consecutive_failures >= 5:
                source.status = SourceStatus.ERROR
            db.commit()
            logger.error("Feed fetch failed for source %s (%s): %s", source.id, source.url, result["error"])
            return {"status": "failed", "error": result["error"]}

        new_count = 0
        dup_count = 0
        skipped_old = 0
        to_process = []
        # Only accept articles published within the last 90 days.
        # RSS archives can include very old articles that pollute the feed.
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=90)
        for entry in result["entries"]:
            # Drop articles with an explicit published_at that is older than 90 days.
            pub = entry.get("published_at")
            if pub is not None:
                pub_dt = pub if hasattr(pub, "tzinfo") else pub
                if hasattr(pub_dt, "tzinfo"):
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                    if pub_dt < cutoff_date:
                        skipped_old += 1
                        continue

            existing = db.query(Article).filter(Article.url == entry["url"]).first()
            if existing:
                dup_count += 1
                if existing.status == ArticleStatus.DISCOVERED:
                    to_process.append(existing.id)
                continue

            initial_relevance = compute_relevance(
                title=entry["title"],
                description=entry.get("description"),
                content=entry.get("content_excerpt"),
                author=entry.get("author"),
                source_url=source.url,
                publisher=entry.get("publisher_name") or source.name,
            )
            # Drop bare homepages (e.g. https://todaypress.tv) that are not actual article links
            url_clean = (entry["url"] or "").rstrip("/")
            if url_clean.count("/") <= 2 and not is_national_feed:
                continue

            # Drop non-English or foreign character sets (Cyrillic, Azerbaijani, etc.)
            t_raw = entry.get("title") or ""
            if len([c for c in t_raw if ord(c) > 127]) > 3:
                continue

            is_national_feed = any(m in (source.url or "").lower() for m in ("observer", "times.co.sz", "swazilandnews", "positivenews", "independentnews", "insidebiz", ".sz"))
            if not is_national_feed:
                # For international feeds, require at least INDIRECT relevance with score >= 0.45.
                # Never accept purely incidental mentions from global feeds.
                if not is_relevant(initial_relevance, min_level=RelevanceLevel.INDIRECT) or initial_relevance.score < 0.45:
                    continue
                t_lower = (entry.get("title") or "").lower()
                d_lower = (entry.get("description") or "").lower()
                if any(w in t_lower for w in ("no matches found", "welcome to", "home -", "homepage", "become an independent", "live stream")):
                    continue
                if "no matches found" in d_lower:
                    continue
            elif not is_relevant(initial_relevance, min_level=RelevanceLevel.INCIDENTAL):
                continue

            excerpt = entry.get("content_excerpt")
            image_candidates = list(entry.get("image_candidates") or [])
            image_attribution = entry.get("publisher_name") or source.name
            extracted_title = None
            extracted_author = None
            if entry.get("robots_allowed"):
                extracted = extract_article_content(
                    entry["url"],
                    max_excerpt=settings.MAX_CONTENT_LENGTH,
                )
                if extracted.get("excerpt"):
                    excerpt = extracted["excerpt"]
                extracted_title = extracted.get("title")
                extracted_author = extracted.get("author")
                if extracted.get("image_url"):
                    image_candidates.insert(0, extracted["image_url"])
                    image_attribution = extracted.get("image_attribution") or source.name
            image_url, image_attribution = select_image(image_candidates, image_attribution)

            article = Article(
                source_id=source.id,
                external_id=entry.get("external_id"),
                title=(extracted_title or entry["title"])[:1020],
                url=entry["url"],
                publisher_name=entry.get("publisher_name"),
                author=(extracted_author or entry.get("author")),
                published_at=entry.get("published_at"),
                description=entry.get("description"),
                content_excerpt=excerpt,
                image_url=image_url,
                image_attribution=image_attribution,
                status=ArticleStatus.APPROVED,
                auto_published_at=datetime.now(timezone.utc),
                relevance_score=initial_relevance.score,
                relevance_level=initial_relevance.level,
                categories=initial_relevance.categories,
                is_sample=bool(source.is_sample),
            )
            db.add(article)
            db.flush()
            new_count += 1
            to_process.append(article.id)

        run.status = CollectionRunStatus.COMPLETED
        run.articles_discovered = len(result["entries"])
        run.articles_new = new_count
        run.articles_duplicates = dup_count
        run.finished_at = datetime.now(timezone.utc)
        source.last_fetched_at = datetime.now(timezone.utc)
        source.last_success_at = datetime.now(timezone.utc)
        source.last_error = None
        source.consecutive_failures = 0
        db.commit()

        # Commit before publishing: workers must be able to read these rows.
        for article_id in to_process:
            process_article_task.delay(article_id)

        return {
            "status": "completed",
            "discovered": len(result["entries"]),
            "new": new_count,
            "duplicates": dup_count,
        }
    except Exception as e:
        logger.exception("collect_source failed")
        if run:
            run.status = CollectionRunStatus.FAILED
            run.error_message = str(e)[:500]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
        raise self.retry(exc=e)
    finally:
        db.close()


@celery_app.task
def collect_all_sources():
    """Schedule collection for all active sources."""
    db = SessionLocal()
    try:
        sources = db.query(Source).filter(
            Source.status == SourceStatus.ACTIVE,
            Source.source_type == SourceType.RSS,
        ).all()
        scheduled = 0
        now = datetime.now(timezone.utc)
        for src in sources:
            if _source_is_due(src, now):
                collect_source.delay(src.id)
                scheduled += 1
        return {"scheduled": scheduled}
    finally:
        db.close()
