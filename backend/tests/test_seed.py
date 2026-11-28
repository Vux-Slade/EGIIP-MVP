from app.core.security import get_password_hash, verify_password
from app.models.article import Article, ArticleStatus
from app.models.source import Source, SourceStatus, SourceType
from app.models.user import User, UserRole
from app.utils import seed as seed_module
from app.utils.seed import _remove_sample_data, _sync_admin_password
from app.core.config import settings
from sqlalchemy.orm import sessionmaker


def test_admin_password_sync_updates_existing_password_only_when_configured():
    original_hash = get_password_hash("old-password")
    admin = User(
        email="admin@example.com",
        full_name="Admin",
        hashed_password=original_hash,
    )

    assert _sync_admin_password(admin, "") is False
    assert admin.hashed_password == original_hash

    assert _sync_admin_password(admin, "new-password") is True
    assert verify_password("new-password", admin.hashed_password)
    assert not verify_password("old-password", admin.hashed_password)


def test_sample_cleanup_deletes_demo_records_but_keeps_live_articles(db):
    sample_source = Source(
        name="Old demo feed",
        url="https://example.com/sample/rss/eswatini-demo.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.PAUSED,
        is_sample=True,
    )
    live_source = Source(
        name="Live publisher",
        url="https://publisher.example/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add_all([sample_source, live_source])
    db.flush()
    sample_article = Article(
        source_id=sample_source.id,
        title="Old fictional story",
        url="https://example.com/sample/story",
        status=ArticleStatus.APPROVED,
        is_sample=True,
    )
    live_article = Article(
        source_id=live_source.id,
        title="Real collected story",
        url="https://publisher.example/story",
        status=ArticleStatus.APPROVED,
        is_sample=False,
    )
    db.add_all([sample_article, live_article])
    db.commit()
    sample_article_id = sample_article.id
    sample_source_id = sample_source.id
    live_article_id = live_article.id
    live_source_id = live_source.id

    _remove_sample_data(db)
    db.commit()

    assert db.query(Article).filter(Article.id == sample_article_id).first() is None
    assert db.query(Source).filter(Source.id == sample_source_id).first() is None
    assert db.query(Article).filter(Article.id == live_article_id).first() is not None
    assert db.query(Source).filter(Source.id == live_source_id).first() is not None


def test_seed_registers_real_feeds_and_manual_references_idempotently(
    db, db_engine, monkeypatch
):
    admin = User(
        email=settings.ADMIN_EMAIL,
        full_name=settings.ADMIN_FULL_NAME,
        hashed_password=get_password_hash("configured-admin-password"),
        role=UserRole.ADMINISTRATOR,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    db.commit()
    monkeypatch.setattr(seed_module, "engine", db_engine)
    monkeypatch.setattr(
        seed_module, "SessionLocal", sessionmaker(bind=db_engine, expire_on_commit=False)
    )

    seed_module.seed()
    seed_module.seed()

    sources = db.query(Source).all()
    assert len(sources) == len(seed_module.REAL_RSS_SOURCES) + len(seed_module.MANUAL_REFERENCES)
    assert all(not source.is_sample for source in sources)
    assert db.query(Article).filter(Article.is_sample.is_(True)).count() == 0
    facebook = db.query(Source).filter(
        Source.url == "https://www.facebook.com/eswatinipositivenews/"
    ).one()
    assert facebook.source_type == SourceType.MANUAL
    assert facebook.status == SourceStatus.PAUSED
    culture_magazine = db.query(Source).filter(
        Source.url == "https://eswaculturemagazine.blogspot.com/feeds/posts/default?alt=rss"
    ).one()
    assert culture_magazine.source_type == SourceType.RSS
    assert culture_magazine.status == SourceStatus.ACTIVE
    observer_feed = db.query(Source).filter(
        Source.url == "https://www.eswatiniobserver.com/feed/"
    ).one()
    assert observer_feed.source_type == SourceType.RSS
    assert observer_feed.status == SourceStatus.ACTIVE
    observer_website = db.query(Source).filter(
        Source.url == "https://www.eswatiniobserver.com/"
    ).one()
    assert observer_website.source_type == SourceType.MANUAL
    assert observer_website.status == SourceStatus.PAUSED
