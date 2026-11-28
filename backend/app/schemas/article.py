"""
Pydantic schemas for articles, sources, entities.
"""
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field, ConfigDict, HttpUrl

from app.models.article import ArticleStatus, RelevanceLevel
from app.models.source import SourceType, SourceStatus
from app.models.entity import EntityType
from app.models.verification import VerificationDecision


# ---------- Source ----------
class SourceBase(BaseModel):
    name: str
    url: str
    source_type: SourceType = SourceType.RSS
    description: Optional[str] = None
    language: str = "en"
    country: Optional[str] = None
    reliability_score: float = 0.5
    fetch_interval_minutes: int = 60


class SourceCreate(SourceBase):
    pass


class SourceUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    status: Optional[SourceStatus] = None
    description: Optional[str] = None
    fetch_interval_minutes: Optional[int] = None
    reliability_score: Optional[float] = None
    is_verified: Optional[bool] = None


class SourceOut(SourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: SourceStatus
    last_fetched_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    consecutive_failures: int = 0
    is_sample: bool = False
    is_verified: bool = False
    created_at: datetime


# ---------- Article ----------
class ArticleBase(BaseModel):
    title: str
    url: str
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    description: Optional[str] = None
    language: str = "en"


class ArticleOut(ArticleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: Optional[int] = None
    content_excerpt: Optional[str] = None
    summary: Optional[str] = None
    keywords: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    relevance_score: float = 0.0
    relevance_level: RelevanceLevel = RelevanceLevel.NONE
    relevance_reasons: Optional[str] = None
    status: ArticleStatus
    is_duplicate: bool = False
    is_sample: bool = False
    discovered_at: datetime
    verified_at: Optional[datetime] = None
    image_url: Optional[str] = None
    image_attribution: Optional[str] = None
    key_points: Optional[List[str]] = None
    agent_confidence: Optional[float] = None
    auto_published_at: Optional[datetime] = None
    is_featured: bool = False
    created_at: datetime

    # Nested optional
    source_name: Optional[str] = None
    discovered_via: Optional[str] = None


class ArticleListOut(BaseModel):
    items: List[ArticleOut]
    total: int
    page: int
    page_size: int
    pages: int


class ArticleReviewAction(BaseModel):
    decision: VerificationDecision
    notes: Optional[str] = None
    editorial_notes: Optional[str] = None
    relevance_confirmed: Optional[bool] = None


class ManualURLSubmit(BaseModel):
    url: str = Field(..., max_length=2048)
    notes: Optional[str] = None


# ---------- Entity ----------
class EntityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    normalized_name: str
    entity_type: EntityType
    description: Optional[str] = None
    is_eswatini_related: bool = False
    mention_count: int = 0
    country: Optional[str] = None


class ArticleEntityOut(BaseModel):
    entity: EntityOut
    mention_count: int
    confidence: float
    context_snippet: Optional[str] = None


# ---------- Stats / Dashboard ----------
class PlatformStats(BaseModel):
    total_articles: int = 0
    approved_articles: int = 0
    pending_review: int = 0
    total_sources: int = 0
    active_sources: int = 0
    total_entities: int = 0
    collection_runs_24h: int = 0
    relevance_distribution: dict = {}
    category_distribution: dict = {}
    recent_discoveries: int = 0
    auto_published_articles: int = 0


class SearchQuery(BaseModel):
    q: Optional[str] = None
    category: Optional[str] = None
    status: Optional[ArticleStatus] = None
    relevance_level: Optional[RelevanceLevel] = None
    source_id: Optional[int] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    page: int = 1
    page_size: int = 20
