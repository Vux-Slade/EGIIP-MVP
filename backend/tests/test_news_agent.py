from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.article import Article, ArticleStatus, RelevanceLevel
from app.models.source import Source, SourceStatus, SourceType
from app.models.verification import AuditLog
from app.services.agents.news_agent import (
    assess_article,
    publication_decision,
    score_quality,
)
from app.tasks import processing_tasks


STRONG_TITLE = "Eswatini central bank cuts rates as inflation eases"
STRONG_TEXT = (
    "The Central Bank of Eswatini announced a policy rate cut in Mbabane after inflation slowed. "
    "Officials said the decision followed new economic data and a review of regional market conditions. "
    "The move is expected to affect borrowing costs for households and businesses across Eswatini."
)


def test_high_confidence_direct_story_auto_publishes():
    assessment = assess_article(
        title=STRONG_TITLE,
        description=STRONG_TEXT,
        excerpt=STRONG_TEXT,
        author="Business desk",
        source_reliability=0.9,
    )

    assert assessment["relevance"].level == RelevanceLevel.DIRECT
    assert assessment["quality"] >= settings.AUTO_PUBLISH_MIN_QUALITY
    assert assessment["confidence"] >= settings.AUTO_PUBLISH_MIN_CONFIDENCE
    assert assessment["decision"] == "auto_publish"
    assert assessment["key_points"]
    assert len(assessment["summary"]) < 1500


def test_low_relevance_archives_and_medium_confidence_requires_review():
    unrelated = assess_article(
        title="A new technology product launches in Europe",
        description="A company announced a software update for European customers.",
        excerpt="The new product adds several features and will be available later this year.",
        author=None,
        source_reliability=0.9,
    )
    uncertain = assess_article(
        title="Eswatini mentioned in a regional report",
        description="The report included Eswatini among several countries.",
        excerpt="The wider report focuses on trade patterns and does not provide specific country analysis.",
        author=None,
        source_reliability=0.5,
    )

    assert unrelated["decision"] == "archive"
    assert uncertain["decision"] == "needs_review"


def test_processing_auto_publishes_and_logs_agent_decision(db, db_engine, monkeypatch):
    source = Source(
        name="Trusted news source",
        url="https://publisher.example.com/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        reliability_score=0.9,
        is_sample=False,
    )
    db.add(source)
    db.flush()
    article = Article(
        source_id=source.id,
        title=STRONG_TITLE,
        url="https://publisher.example.com/eswatini-policy",
        description=STRONG_TEXT,
        content_excerpt=STRONG_TEXT,
        discovered_at=datetime.now(timezone.utc),
        status=ArticleStatus.DISCOVERED,
        is_sample=False,
    )
    db.add(article)
    db.commit()
    article_id = article.id

    TestSession = sessionmaker(bind=db_engine, expire_on_commit=False)
    monkeypatch.setattr(processing_tasks, "SessionLocal", TestSession)

    result = processing_tasks.process_article_task.apply(args=[article_id]).get()

    db.expire_all()
    processed = db.query(Article).filter(Article.id == article_id).one()
    decision_log = (
        db.query(AuditLog)
        .filter(AuditLog.action == "agent.article_decision", AuditLog.resource_id == article_id)
        .one()
    )
    assert result["decision"] == "auto_publish"
    assert processed.status == ArticleStatus.APPROVED
    assert processed.auto_published_at is not None
    assert decision_log.details["agent"] == "news"
    assert decision_log.details["final_status"] == ArticleStatus.APPROVED.value


def test_low_quality_titles_score_lower():
    assert score_quality("WATCH: NEW UPDATES...", "A useful description", STRONG_TEXT) < score_quality(
        STRONG_TITLE, STRONG_TEXT, STRONG_TEXT
    )
