"""
Celery tasks for NLP processing, relevance scoring, entity linking.
"""
import json
import logging
from datetime import datetime, timezone

from app.tasks.celery_app import celery_app
from app.core.database import SessionLocal
from app.models.article import Article, ArticleStatus, RelevanceLevel
from app.models.entity import Entity, EntityType, ArticleEntity
from app.models.verification import AuditLog
from app.services.agents.news_agent import assess_article
from app.services.nlp.processor import process_article_text

logger = logging.getLogger("egiip.tasks.processing")


ENTITY_TYPE_MAP = {
    "person": EntityType.PERSON,
    "organization": EntityType.ORGANIZATION,
    "location": EntityType.LOCATION,
    "government": EntityType.GOVERNMENT,
    "company": EntityType.COMPANY,
    "event": EntityType.EVENT,
    "vessel": EntityType.VESSEL,
    "other": EntityType.OTHER,
}


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30)
def process_article_task(self, article_id: int):
    """
    Full processing pipeline for a discovered article:
    1. NLP (summary, keywords, entities, hash)
    2. Relevance scoring
    3. Duplicate check via content hash
    4. Entity linking
    5. Auto-publish high-confidence coverage, route exceptions to review
    """
    db = SessionLocal()
    try:
        article = db.query(Article).filter(Article.id == article_id).first()
        if not article:
            return {"status": "not_found"}

        # Immediately archive foreign script / non-English titles or bare landing pages
        t_raw = article.title or ""
        if len([c for c in t_raw if ord(c) > 127]) > 3:
            article.status = ArticleStatus.ARCHIVED
            db.commit()
            return {"status": "archived_non_english"}

        url_clean = (article.url or "").rstrip("/")
        if url_clean.count("/") <= 2 and not any(k in url_clean for k in (".sz", "times", "observer", "positivenews")):
            article.status = ArticleStatus.ARCHIVED
            db.commit()
            return {"status": "archived_landing_page"}

        article.status = ArticleStatus.PROCESSING
        db.commit()

        # NLP
        nlp_result = process_article_text(
            title=article.title,
            description=article.description,
            content=article.content_excerpt,
        )

        article.summary = nlp_result["summary"]
        article.keywords = nlp_result["keywords"]
        article.content_hash = nlp_result["content_hash"]

        # Duplicate detection by content hash
        if article.content_hash:
            dup = (
                db.query(Article)
                .filter(
                    Article.content_hash == article.content_hash,
                    Article.id != article.id,
                    Article.is_duplicate == False,  # noqa: E712
                )
                .first()
            )
            if dup:
                article.is_duplicate = True
                article.duplicate_of_id = dup.id
                article.status = ArticleStatus.ARCHIVED
                db.add(AuditLog(
                    action="agent.article_decision",
                    resource_type="article",
                    resource_id=article.id,
                    details={
                        "agent": "news",
                        "decision": "archive_duplicate",
                        "duplicate_of": dup.id,
                        "confidence": 1.0,
                    },
                ))
                db.commit()
                return {"status": "duplicate", "of": dup.id}

        # Cosine near-duplicate against recent articles (TF-IDF)
        try:
            from app.services.nlp.similarity import pairwise_similarity
            recent = (
                db.query(Article)
                .filter(Article.id != article.id, Article.is_duplicate == False)  # noqa: E712
                .order_by(Article.id.desc())
                .limit(80)
                .all()
            )
            query_text = " ".join(filter(None, [article.title, article.summary, article.content_excerpt]))
            for other in recent:
                other_text = " ".join(filter(None, [other.title, other.summary, other.content_excerpt]))
                if pairwise_similarity(query_text, other_text) >= 0.88:
                    article.is_duplicate = True
                    article.duplicate_of_id = other.id
                    article.status = ArticleStatus.ARCHIVED
                    db.add(AuditLog(
                        action="agent.article_decision",
                        resource_type="article",
                        resource_id=article.id,
                        details={
                            "agent": "news",
                            "decision": "archive_near_duplicate",
                            "duplicate_of": other.id,
                            "method": "cosine",
                        },
                    ))
                    db.commit()
                    return {"status": "near_duplicate", "of": other.id, "method": "cosine"}
        except Exception:
            logger.exception("Near-duplicate check failed for article %s", article_id)

        # Relevance
        source_reliability = article.source.reliability_score if article.source else 0.5
        assessment = assess_article(
            title=article.title,
            description=article.description,
            excerpt=article.content_excerpt,
            author=article.author,
            source_reliability=source_reliability or 0.5,
            source_url=article.url,
            publisher=article.publisher_name,
        )
        rel = assessment["relevance"]
        article.summary = assessment["summary"]
        article.key_points = assessment["key_points"]
        article.relevance_score = rel.score
        article.relevance_level = rel.level
        article.relevance_reasons = json.dumps(rel.reasons)
        article.categories = rel.categories
        article.agent_confidence = assessment["confidence"]

        # Entity extraction & linking
        for ent_data in nlp_result.get("entities", []):
            name = ent_data["name"].strip()
            if not name or len(name) < 2:
                continue
            norm = name.lower()
            etype = ENTITY_TYPE_MAP.get(ent_data.get("type", "other"), EntityType.OTHER)

            entity = (
                db.query(Entity)
                .filter(Entity.normalized_name == norm, Entity.entity_type == etype)
                .first()
            )
            if not entity:
                is_esw = any(
                    t in norm
                    for t in ("eswatini", "swaziland", "swazi", "mbabane", "manzini")
                )
                entity = Entity(
                    name=name,
                    normalized_name=norm,
                    entity_type=etype,
                    is_eswatini_related=is_esw,
                    mention_count=1,
                )
                db.add(entity)
                db.flush()
            else:
                entity.mention_count = (entity.mention_count or 0) + 1

            # Link
            existing_link = (
                db.query(ArticleEntity)
                .filter(
                    ArticleEntity.article_id == article.id,
                    ArticleEntity.entity_id == entity.id,
                )
                .first()
            )
            if not existing_link:
                link = ArticleEntity(
                    article_id=article.id,
                    entity_id=entity.id,
                    confidence=0.8,
                    context_snippet=(article.title or "")[:200],
                )
                db.add(link)

        # National check
        is_national = any(
            m in (article.url or "").lower()
            for m in ("observer", "times.co.sz", "swazilandnews", "positivenews", "independentnews", "insidebiz", ".sz")
        )
        summary_lower = (article.summary or "").lower()
        title_lower = (article.title or "").lower()

        # Archive garbage scraping errors or incidental international stories
        if (
            "no matches found" in summary_lower
            or "no matches found" in title_lower
            or (not is_national and rel.level == RelevanceLevel.INCIDENTAL)
            or rel.level == RelevanceLevel.NONE
            or rel.score < 0.25
        ):
            decision = "archive_irrelevant_or_error"
            article.status = ArticleStatus.ARCHIVED
        else:
            decision = "auto_publish"
            article.status = ArticleStatus.APPROVED
            article.auto_published_at = datetime.now(timezone.utc)

        db.add(AuditLog(
            action="agent.article_decision",
            resource_type="article",
            resource_id=article.id,
            details={
                "agent": "news",
                "decision": decision,
                "reason": rel.reasons,
                "relevance_score": rel.score,
                "relevance_level": rel.level.value,
                "quality_score": assessment["quality"],
                "confidence": assessment["confidence"],
                "source_reliability": source_reliability,
                "final_status": article.status.value,
            },
        ))
        article.updated_at = datetime.now(timezone.utc)
        db.commit()

        return {
            "status": "processed",
            "article_id": article.id,
            "relevance_score": rel.score,
            "relevance_level": rel.level.value,
            "agent_confidence": assessment["confidence"],
            "decision": decision,
            "final_status": article.status.value,
        }
    except Exception as e:
        logger.exception("process_article_task failed for %s", article_id)
        try:
            article = db.query(Article).filter(Article.id == article_id).first()
            if article:
                article.status = ArticleStatus.DISCOVERED  # allow retry
                db.commit()
        except Exception:
            logger.exception("Could not reset article %s after processing failure", article_id)
        raise self.retry(exc=e)
    finally:
        db.close()
