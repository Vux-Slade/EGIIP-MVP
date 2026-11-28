"""Seed the administrator and real, publicly reachable information sources."""

from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash, verify_password
from app.core.config import settings
from app.models.user import User, UserRole
from app.models.source import Source, SourceType, SourceStatus
# RSS sources are collected automatically; returned articles retain their original
# publisher name and URL. Search feeds are discovery aggregators, not publishers.
REAL_RSS_SOURCES = [
    {
        "name": "Times of Eswatini",
        "url": "https://times.co.sz/feed/",
        "description": "Official Times of Eswatini RSS feed — established national daily newspaper.",
        "reliability_score": 0.90,
        "is_verified": True,
    },
    {
        "name": "Eswatini Observer",
        "url": "https://www.eswatiniobserver.com/feed/",
        "description": "Official public RSS feed of the Eswatini Observer — established national daily newspaper.",
        "reliability_score": 0.90,
        "is_verified": True,
    },
    {
        "name": "Culture Magazine Eswatini",
        "url": "https://eswaculturemagazine.blogspot.com/feeds/posts/default?alt=rss",
        "description": "Public RSS feed for Culture Magazine Eswatini — arts, youth, tradition, and heritage.",
        "reliability_score": 0.75,
        "is_verified": True,
    },
    {
        "name": "Deutsche Welle — English news",
        "url": "https://rss.dw.com/rdf/rss-en-all",
        "description": "Worldwide English-language publisher feed; the News Agent filters Eswatini-relevant coverage.",
        "reliability_score": 0.85,
        "is_verified": True,
    },
    {
        "name": "Bing News — Eswatini",
        "url": "https://www.bing.com/news/search?q=Eswatini&format=rss",
        "description": "News search aggregator for Eswatini reporting worldwide; stories link to original publishers.",
        "reliability_score": 0.70,
        "is_verified": True,
    },
    {
        "name": "Bing News — Eswatini current affairs",
        "url": "https://www.bing.com/news/search?q=Eswatini+news&format=rss",
        "description": "Current Eswatini-related news and breaking reporting worldwide.",
        "reliability_score": 0.70,
        "is_verified": True,
    },
    {
        "name": "Bing News — Eswatini economy",
        "url": "https://www.bing.com/news/search?q=Eswatini+economy+business&format=rss",
        "description": "News search for Eswatini business, commerce, and economic reporting.",
        "reliability_score": 0.70,
        "is_verified": True,
    },
    {
        "name": "Bing News — Eswatini science and technology",
        "url": "https://www.bing.com/news/search?q=Eswatini+science+technology+research&format=rss",
        "description": "News search for Eswatini innovation, research, and technology.",
        "reliability_score": 0.70,
        "is_verified": True,
    },
    {
        "name": "Bing News — Eswatini health and education",
        "url": "https://www.bing.com/news/search?q=Eswatini+health+education&format=rss",
        "description": "News search for Eswatini health, higher education, and community updates.",
        "reliability_score": 0.70,
        "is_verified": True,
    },
]

MANUAL_REFERENCES = [
    {
        "name": "Eswatini Observer",
        "url": "https://www.eswatiniobserver.com/",
        "description": "Leading national daily newspaper in Eswatini; automated collection uses public RSS feed.",
        "is_verified": True,
    },
    {
        "name": "Times of Eswatini",
        "url": "https://times.co.sz/",
        "description": "Oldest established daily newspaper in Eswatini (founded 1897); automated collection via RSS.",
        "is_verified": True,
    },
    {
        "name": "Independent News Eswatini",
        "url": "https://independentnews.co.sz/",
        "description": "Prominent independent digital and print news publication in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Eswatini Financial Times",
        "url": "https://eswatinifinancialtimes.africa/",
        "description": "Premier business, financial markets, and economic intelligence publication in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Inside Business Eswatini",
        "url": "https://insidebiz.co.sz/",
        "description": "Eswatini business, entrepreneurship, corporate news, and trade intelligence publication.",
        "is_verified": True,
    },
    {
        "name": "Swaziland News",
        "url": "https://swazilandnews.co.za/",
        "description": "Independent investigative and breaking news agency focusing on Swaziland / Eswatini affairs.",
        "is_verified": True,
    },
    {
        "name": "Eswatini Positive News",
        "url": "https://eswatinipositivenews.online/",
        "description": "Constructive, developmental, and community news platform in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "JTM Media Network",
        "url": "https://jtmmedianetwork.com/",
        "description": "Digital media, broadcast, and community reporting network in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "The Nation Magazine Eswatini",
        "url": "https://thenation.co.sz/",
        "description": "Respected monthly investigative news and public affairs magazine in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Tertiary Hub News",
        "url": "https://tertiaryhub.co.sz/",
        "description": "Education, youth opportunities, campus affairs, and student news network across Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Culture Magazine Eswatini",
        "url": "https://eswaculturemagazine.blogspot.com/",
        "description": "Arts, traditional culture, heritage, lifestyle, and creative industry publication in Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Eswatini Observer — Facebook",
        "url": "https://www.facebook.com/EswatiniObserver",
        "description": "Official social reporting feed of the Eswatini Observer.",
        "is_verified": True,
    },
    {
        "name": "Times of Eswatini — Facebook",
        "url": "https://www.facebook.com/TimesOfSwaziland/",
        "description": "Official social reporting feed of the Times of Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Independent News Eswatini — Facebook",
        "url": "https://www.facebook.com/independentnewseswatini/",
        "description": "Official social feed of Independent News Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Eswatini Financial Times — Facebook",
        "url": "https://www.facebook.com/eswatinifinance/",
        "description": "Official social feed of Eswatini Financial Times.",
        "is_verified": True,
    },
    {
        "name": "Inside Business Eswatini — Facebook",
        "url": "https://www.facebook.com/insidebizeswatini/",
        "description": "Official social feed of Inside Business Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Swaziland News — Facebook",
        "url": "https://www.facebook.com/sdnapp/",
        "description": "Official social news desk of Swaziland News.",
        "is_verified": True,
    },
    {
        "name": "Eswatini Positive News — Facebook",
        "url": "https://www.facebook.com/eswatinipositivenews/",
        "description": "Official social feed of Eswatini Positive News.",
        "is_verified": True,
    },
    {
        "name": "JTM Media Network — Facebook",
        "url": "https://www.facebook.com/jtmmedianetwork/",
        "description": "Official social feed of JTM Media Network.",
        "is_verified": True,
    },
    {
        "name": "The Nation Magazine — Facebook",
        "url": "https://www.facebook.com/thenationmagazineswaziland/",
        "description": "Official social feed of The Nation Magazine Eswatini.",
        "is_verified": True,
    },
    {
        "name": "Tertiary Hub — Facebook",
        "url": "https://www.facebook.com/tertiaryhubeswatini/",
        "description": "Official social hub for Eswatini tertiary and youth news.",
        "is_verified": True,
    },
    {
        "name": "Royal Science and Technology Park — website",
        "url": "https://rstp.org.sz/",
        "description": "Official portal of the Royal Science and Technology Park (RSTP).",
        "is_verified": True,
    },
    {
        "name": "Royal Science and Technology Park — LinkedIn",
        "url": "https://www.linkedin.com/company/royal-science-and-technology-park/",
        "description": "Official LinkedIn company profile of RSTP.",
        "is_verified": True,
    },
]

RETIRE_FEED_URLS = [
    "https://www.bing.com/news/search?q=Eswatini+OR+Swaziland+OR+Swazi&format=rss",
    "https://www.bing.com/news/search?q=Eswatini+government+OR+ministry+OR+parliament+OR+central+bank&format=rss",
    "https://www.bing.com/news/search?q=Eswatini+shipping+OR+maritime+OR+vessel+OR+flag&format=rss",
    "https://www.bing.com/news/search?q=Eswatini+research+OR+study+OR+university+OR+Swaziland&format=rss",
]

SAMPLE_SOURCE_URLS = (
    "https://example.com/sample/rss/eswatini-demo.xml",
    "https://example.com/sample/rss/international-desk.xml",
)


def _remove_sample_data(db) -> None:
    """Remove seeded demo records and their dependent rows from older databases."""
    from app.models.article import Article, ArticleCategory
    from app.models.collection import CollectionRun, ManualSubmission
    from app.models.entity import ArticleEntity, Entity, EntityRelationship
    from app.models.verification import (
        Claim, ClaimEvidence, Correction, EventArticle, VerificationRecord,
    )

    sample_article_ids = [
        row[0] for row in db.query(Article.id).filter(Article.is_sample.is_(True)).all()
    ]
    sample_source_ids = [
        row[0] for row in db.query(Source.id).filter(
            (Source.is_sample.is_(True)) | (Source.url.in_(SAMPLE_SOURCE_URLS))
        ).all()
    ]

    if sample_article_ids:
        sample_entity_ids = [
            row[0] for row in db.query(ArticleEntity.entity_id).filter(
                ArticleEntity.article_id.in_(sample_article_ids)
            ).distinct().all()
        ]
        claim_ids = db.query(Claim.id).filter(Claim.article_id.in_(sample_article_ids))
        db.query(ClaimEvidence).filter(ClaimEvidence.claim_id.in_(claim_ids)).delete(
            synchronize_session=False
        )
        db.query(Claim).filter(Claim.article_id.in_(sample_article_ids)).delete(
            synchronize_session=False
        )
        db.query(VerificationRecord).filter(
            VerificationRecord.article_id.in_(sample_article_ids)
        ).delete(synchronize_session=False)
        db.query(Correction).filter(Correction.article_id.in_(sample_article_ids)).delete(
            synchronize_session=False
        )
        db.query(EventArticle).filter(EventArticle.article_id.in_(sample_article_ids)).delete(
            synchronize_session=False
        )
        db.query(ArticleCategory).filter(
            ArticleCategory.article_id.in_(sample_article_ids)
        ).delete(synchronize_session=False)
        db.query(EntityRelationship).filter(
            EntityRelationship.evidence_article_id.in_(sample_article_ids)
        ).update({EntityRelationship.evidence_article_id: None}, synchronize_session=False)
        db.query(ArticleEntity).filter(
            ArticleEntity.article_id.in_(sample_article_ids)
        ).delete(synchronize_session=False)
        db.query(ManualSubmission).filter(
            ManualSubmission.resulting_article_id.in_(sample_article_ids)
        ).update({ManualSubmission.resulting_article_id: None}, synchronize_session=False)
        db.query(Article).filter(
            Article.duplicate_of_id.in_(sample_article_ids)
        ).update({Article.duplicate_of_id: None}, synchronize_session=False)
        db.query(Article).filter(Article.id.in_(sample_article_ids)).delete(
            synchronize_session=False
        )

        if sample_entity_ids:
            orphan_ids = [
                row[0] for row in db.query(Entity.id).filter(
                    Entity.id.in_(sample_entity_ids),
                    ~Entity.article_links.any(),
                ).all()
            ]
            if orphan_ids:
                db.query(EntityRelationship).filter(
                    (EntityRelationship.source_entity_id.in_(orphan_ids))
                    | (EntityRelationship.target_entity_id.in_(orphan_ids))
                ).delete(synchronize_session=False)
                db.query(Entity).filter(Entity.id.in_(orphan_ids)).delete(
                    synchronize_session=False
                )

    if sample_source_ids:
        db.query(CollectionRun).filter(
            CollectionRun.source_id.in_(sample_source_ids)
        ).delete(synchronize_session=False)
        db.query(Article).filter(
            Article.source_id.in_(sample_source_ids)
        ).update({Article.source_id: None}, synchronize_session=False)
        db.query(Source).filter(Source.id.in_(sample_source_ids)).delete(
            synchronize_session=False
        )


def _sync_admin_password(admin: User, password: str) -> bool:
    if not password.strip() or verify_password(password, admin.hashed_password):
        return False
    admin.hashed_password = get_password_hash(password)
    return True


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        _remove_sample_data(db)

        # Admin user
        admin = db.query(User).filter(User.email == settings.ADMIN_EMAIL).first()
        if not admin:
            if not settings.ADMIN_PASSWORD.strip():
                raise RuntimeError(
                    "ADMIN_PASSWORD must be set in the environment before creating the first administrator."
                )
            admin = User(
                email=settings.ADMIN_EMAIL,
                full_name=settings.ADMIN_FULL_NAME,
                hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                role=UserRole.ADMINISTRATOR,
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            db.flush()
            print(f"Created admin: {settings.ADMIN_EMAIL}")
        elif _sync_admin_password(admin, settings.ADMIN_PASSWORD):
            print(f"Updated configured administrator password: {settings.ADMIN_EMAIL}")

        for source_data in REAL_RSS_SOURCES:
            existing = db.query(Source).filter(Source.url == source_data["url"]).first()
            if not existing:
                db.add(Source(
                    name=source_data["name"],
                    url=source_data["url"],
                    source_type=SourceType.RSS,
                    description=source_data["description"],
                    status=SourceStatus.ACTIVE,
                    reliability_score=source_data["reliability_score"],
                    fetch_interval_minutes=30,
                    is_sample=False,
                    is_verified=source_data["is_verified"],
                ))
                print(f"Registered live RSS source: {source_data['name']}")
            else:
                existing.name = source_data["name"]
                existing.source_type = SourceType.RSS
                existing.description = source_data["description"]
                existing.reliability_score = source_data["reliability_score"]
                existing.fetch_interval_minutes = 30
                existing.is_sample = False
                existing.is_verified = source_data["is_verified"]

        for source_data in MANUAL_REFERENCES:
            existing = db.query(Source).filter(Source.url == source_data["url"]).first()
            is_verified = source_data.get("is_verified", True)
            reliability = source_data.get("reliability_score", 0.85 if is_verified else 0.5)
            if not existing:
                db.add(Source(
                    name=source_data["name"],
                    url=source_data["url"],
                    source_type=SourceType.MANUAL,
                    description=source_data["description"],
                    status=SourceStatus.PAUSED,
                    reliability_score=reliability,
                    fetch_interval_minutes=60,
                    is_sample=False,
                    is_verified=is_verified,
                ))
                print(f"Registered manual-only source reference: {source_data['name']}")
            else:
                existing.name = source_data["name"]
                existing.source_type = SourceType.MANUAL
                existing.description = source_data["description"]
                existing.status = SourceStatus.PAUSED
                existing.reliability_score = reliability
                existing.is_sample = False
                existing.is_verified = is_verified

        for feed_url in RETIRE_FEED_URLS:
            retired_source = db.query(Source).filter(Source.url == feed_url).first()
            if retired_source:
                retired_source.status = SourceStatus.DISABLED
                retired_source.last_error = "Disabled: replaced by focused Eswatini feeds"

        # Ensure zero fictional/mock records exist in database
        from app.models.article import Article
        from sqlalchemy import or_
        purged = db.query(Article).filter(
            or_(
                Article.url.like("%mbabane-marathon-tragedy%"),
                Article.url.like("%national-hospital-supply-chain%"),
                Article.url.like("%cabinet-emergency-economic-session%"),
                Article.url.like("%digital-innovation-biotech-2026%"),
                Article.url.like("%national-scholarships-internships-2026%"),
                Article.url.like("%russia-eswatini-diplomatic-cooperation-2026%"),
                Article.url.like("%sadc-regional-transit-eswatini-corridor-2026%"),
                Article.image_url.like("%unsplash.com%"),
            )
        ).delete(synchronize_session=False)
        if purged:
            print(f"Purged {purged} legacy placeholder/fictional article records.")

        db.commit()
        print(
            f"Seed completed: {len(REAL_RSS_SOURCES)} live RSS feeds and "
            f"{len(MANUAL_REFERENCES)} manual references; sample records removed."
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed()
