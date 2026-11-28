"""
Collection run and manual submission models.
"""
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Enum as SAEnum,
    Text, Float, ForeignKey, JSON
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class CollectionRunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("sources.id"), nullable=False, index=True)
    status = Column(SAEnum(CollectionRunStatus), default=CollectionRunStatus.PENDING, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    articles_discovered = Column(Integer, default=0)
    articles_new = Column(Integer, default=0)
    articles_relevant = Column(Integer, default=0)
    articles_duplicates = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    source = relationship("Source", back_populates="collection_runs")


class ManualSubmission(Base):
    __tablename__ = "manual_submissions"

    id = Column(Integer, primary_key=True, index=True)
    url = Column(String(2048), nullable=False)
    submitter_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(64), default="pending", index=True)  # pending, processing, completed, failed
    notes = Column(Text, nullable=True)
    resulting_article_id = Column(Integer, ForeignKey("articles.id"), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    processed_at = Column(DateTime(timezone=True), nullable=True)

    submitter = relationship("User", back_populates="submitted_urls")
