"""
Entity and relationship models.
"""
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Enum as SAEnum,
    Text, Float, ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class EntityType(str, enum.Enum):
    PERSON = "person"
    ORGANIZATION = "organization"
    LOCATION = "location"
    GOVERNMENT = "government"
    COMPANY = "company"
    EVENT = "event"
    VESSEL = "vessel"
    OTHER = "other"


class Entity(Base):
    __tablename__ = "entities"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(512), nullable=False, index=True)
    normalized_name = Column(String(512), nullable=False, index=True)
    entity_type = Column(SAEnum(EntityType), default=EntityType.OTHER, index=True)
    description = Column(Text, nullable=True)
    aliases = Column(Text, nullable=True)  # comma or JSON list
    country = Column(String(64), nullable=True)
    is_eswatini_related = Column(Boolean, default=False, index=True)
    metadata_json = Column(Text, nullable=True)
    mention_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    article_links = relationship("ArticleEntity", back_populates="entity")
    relationships_from = relationship(
        "EntityRelationship",
        foreign_keys="EntityRelationship.source_entity_id",
        back_populates="source_entity",
    )
    relationships_to = relationship(
        "EntityRelationship",
        foreign_keys="EntityRelationship.target_entity_id",
        back_populates="target_entity",
    )

    __table_args__ = (
        UniqueConstraint("normalized_name", "entity_type", name="uq_entity_norm_type"),
    )


class ArticleEntity(Base):
    __tablename__ = "article_entities"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False, index=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False, index=True)
    mention_count = Column(Integer, default=1)
    context_snippet = Column(Text, nullable=True)
    confidence = Column(Float, default=1.0)

    article = relationship("Article", back_populates="entities")
    entity = relationship("Entity", back_populates="article_links")

    __table_args__ = (
        UniqueConstraint("article_id", "entity_id", name="uq_article_entity"),
    )


class EntityRelationship(Base):
    __tablename__ = "entity_relationships"

    id = Column(Integer, primary_key=True)
    source_entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False, index=True)
    target_entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False, index=True)
    relationship_type = Column(String(128), nullable=False)  # e.g. "located_in", "owns", "reported_on"
    description = Column(Text, nullable=True)
    confidence = Column(Float, default=0.5)
    evidence_article_id = Column(Integer, ForeignKey("articles.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    source_entity = relationship("Entity", foreign_keys=[source_entity_id], back_populates="relationships_from")
    target_entity = relationship("Entity", foreign_keys=[target_entity_id], back_populates="relationships_to")
