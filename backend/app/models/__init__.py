"""
SQLAlchemy models package.
"""
from app.models.user import User, UserRole
from app.models.source import Source, SourceType, SourceStatus
from app.models.article import (
    Article, ArticleStatus, RelevanceLevel,
    Category, ArticleCategory
)
from app.models.entity import (
    Entity, EntityType, ArticleEntity, EntityRelationship
)
from app.models.collection import CollectionRun, CollectionRunStatus, ManualSubmission
from app.models.verification import (
    VerificationRecord, VerificationDecision,
    Claim, ClaimEvidence, Event, EventArticle,
    Correction, AuditLog
)

__all__ = [
    "User", "UserRole",
    "Source", "SourceType", "SourceStatus",
    "Article", "ArticleStatus", "RelevanceLevel",
    "Category", "ArticleCategory",
    "Entity", "EntityType", "ArticleEntity", "EntityRelationship",
    "CollectionRun", "CollectionRunStatus", "ManualSubmission",
    "VerificationRecord", "VerificationDecision",
    "Claim", "ClaimEvidence", "Event", "EventArticle",
    "Correction", "AuditLog",
]
