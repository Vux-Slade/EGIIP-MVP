"""
Information source model.
"""
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Enum as SAEnum,
    Text, Float, JSON
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class SourceType(str, enum.Enum):
    RSS = "rss"
    API = "api"
    MANUAL = "manual"
    WEB = "web"


class SourceStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    ERROR = "error"
    DISABLED = "disabled"


class Source(Base):
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    url = Column(String(1024), nullable=False)
    source_type = Column(SAEnum(SourceType), default=SourceType.RSS, nullable=False)
    status = Column(SAEnum(SourceStatus), default=SourceStatus.ACTIVE, nullable=False, index=True)
    description = Column(Text, nullable=True)
    language = Column(String(16), default="en")
    country = Column(String(64), nullable=True)
    reliability_score = Column(Float, default=0.5)  # 0-1
    fetch_interval_minutes = Column(Integer, default=60)
    last_fetched_at = Column(DateTime(timezone=True), nullable=True)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    consecutive_failures = Column(Integer, default=0)
    headers = Column(JSON, nullable=True)  # optional custom headers
    is_sample = Column(Boolean, default=False)  # marks sample/demo sources
    is_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    articles = relationship("Article", back_populates="source")
    collection_runs = relationship("CollectionRun", back_populates="source")

    def __repr__(self):
        return f"<Source {self.name} ({self.source_type})>"
