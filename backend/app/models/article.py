"""
Article and related content models.
"""
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Enum as SAEnum,
    Text, Float, ForeignKey, Index, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy import JSON

from app.core.database import Base


class ArticleStatus(str, enum.Enum):
    DISCOVERED = "discovered"
    PROCESSING = "processing"
    PENDING_REVIEW = "pending_review"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class RelevanceLevel(str, enum.Enum):
    DIRECT = "direct"
    INDIRECT = "indirect"
    INCIDENTAL = "incidental"
    NONE = "none"


class Article(Base):
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("sources.id"), nullable=True, index=True)
    external_id = Column(String(512), nullable=True)  # guid / hash from feed
    title = Column(String(1024), nullable=False)
    url = Column(String(2048), nullable=False, unique=True, index=True)
    canonical_url = Column(String(2048), nullable=True)
    publisher_name = Column(String(255), nullable=True)
    author = Column(String(512), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)
    discovered_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    description = Column(Text, nullable=True)
    content_excerpt = Column(Text, nullable=True)  # limited excerpt only
    content_hash = Column(String(64), nullable=True, index=True)  # for dedup
    language = Column(String(16), default="en")
    image_url = Column(String(2048), nullable=True)
    image_attribution = Column(String(512), nullable=True)
    key_points = Column(JSON, nullable=True)

    # Relevance
    relevance_score = Column(Float, default=0.0, index=True)
    agent_confidence = Column(Float, nullable=True)
    auto_published_at = Column(DateTime(timezone=True), nullable=True)
    is_featured = Column(Boolean, default=False, nullable=False, index=True)
    relevance_level = Column(SAEnum(RelevanceLevel), default=RelevanceLevel.NONE, index=True)
    relevance_reasons = Column(Text, nullable=True)  # JSON-ish explanation

    # NLP outputs
    summary = Column(Text, nullable=True)
    keywords = Column(JSON, nullable=True)
    categories = Column(JSON, nullable=True)

    # Status & workflow
    status = Column(SAEnum(ArticleStatus), default=ArticleStatus.DISCOVERED, nullable=False, index=True)
    is_duplicate = Column(Boolean, default=False)
    duplicate_of_id = Column(Integer, ForeignKey("articles.id"), nullable=True)
    is_sample = Column(Boolean, default=False)

    # Verification
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verified_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    source = relationship("Source", back_populates="articles")
    entities = relationship("ArticleEntity", back_populates="article", cascade="all, delete-orphan")
    verification_records = relationship("VerificationRecord", back_populates="article")
    claims = relationship("Claim", back_populates="article")
    event_links = relationship("EventArticle", back_populates="article")
    category_links = relationship("ArticleCategory", back_populates="article")

    __table_args__ = (
        Index("ix_articles_status_relevance", "status", "relevance_score"),
        Index("ix_articles_published_status", "published_at", "status"),
    )

    def __repr__(self):
        return f"<Article {self.id}: {self.title[:50]}...>"


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), unique=True, nullable=False)
    slug = Column(String(128), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    parent_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    articles = relationship("ArticleCategory", back_populates="category")
    children = relationship("Category")


class ArticleCategory(Base):
    __tablename__ = "article_categories"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False, index=True)
    confidence = Column(Float, default=1.0)

    article = relationship("Article", back_populates="category_links")
    category = relationship("Category", back_populates="articles")

    __table_args__ = (
        UniqueConstraint("article_id", "category_id", name="uq_article_category"),
    )
