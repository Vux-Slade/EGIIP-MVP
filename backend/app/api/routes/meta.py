"""
Claims, corrections, audit logs, collection runs, related stories.
"""
from typing import Optional, List, Literal
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.models.verification import Claim, ClaimEvidence, Correction, AuditLog
from app.models.collection import CollectionRun
from app.models.article import Article, ArticleStatus
from app.models.user import User
from app.api.deps import require_analyst, require_admin, require_user
from app.services.nlp.similarity import find_related_stories

router = APIRouter(tags=["Meta"])


class ClaimCreate(BaseModel):
    article_id: int
    claim_text: str
    claim_type: Optional[str] = "factual"
    confidence: float = 0.5


class CorrectionCreate(BaseModel):
    article_id: int
    field_name: Literal["title", "summary", "description", "author"]
    old_value: Optional[str] = None
    new_value: str = Field(..., min_length=1, max_length=4000)
    reason: Optional[str] = None


@router.get("/claims")
def list_claims(
    article_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 30,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    q = db.query(Claim)
    if article_id:
        q = q.filter(Claim.article_id == article_id)
    total = q.count()
    items = q.order_by(desc(Claim.created_at)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "id": c.id,
                "article_id": c.article_id,
                "claim_text": c.claim_text,
                "claim_type": c.claim_type,
                "confidence": c.confidence,
                "is_disputed": c.is_disputed,
            }
            for c in items
        ],
        "total": total,
    }


@router.post("/claims", status_code=201)
def create_claim(
    payload: ClaimCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    article = db.query(Article).filter(Article.id == payload.article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    claim = Claim(**payload.model_dump())
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return {"id": claim.id}


@router.get("/corrections")
def list_corrections(
    article_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    q = db.query(Correction)
    if article_id:
        q = q.filter(Correction.article_id == article_id)
    items = q.order_by(desc(Correction.created_at)).limit(100).all()
    return {
        "items": [
            {
                "id": c.id,
                "article_id": c.article_id,
                "field_name": c.field_name,
                "old_value": c.old_value,
                "new_value": c.new_value,
                "reason": c.reason,
                "created_at": c.created_at,
            }
            for c in items
        ]
    }


@router.post("/corrections", status_code=201)
def create_correction(
    payload: CorrectionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    article = db.query(Article).filter(Article.id == payload.article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    field_limits = {"title": 1024, "author": 512, "summary": 4000, "description": 4000}
    if len(payload.new_value) > field_limits[payload.field_name]:
        raise HTTPException(status_code=422, detail=f"{payload.field_name} exceeds its maximum length")
    corr = Correction(
        **payload.model_dump(exclude={"old_value"}),
        old_value=getattr(article, payload.field_name),
        corrected_by_id=user.id,
    )
    db.add(corr)
    setattr(article, payload.field_name, payload.new_value)
    db.commit()
    db.refresh(corr)
    return {"id": corr.id}


@router.get("/audit-logs")
def audit_logs(
    action: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    q = db.query(AuditLog).options(joinedload(AuditLog.user))
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    items = q.order_by(desc(AuditLog.created_at)).limit(limit).all()
    return {
        "items": [
            {
                "id": a.id,
                "user_id": a.user_id,
                "user_email": a.user.email if a.user else None,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "details": a.details,
                "created_at": a.created_at,
            }
            for a in items
        ]
    }


@router.get("/collection-runs")
def collection_runs_public_admin(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    runs = (
        db.query(CollectionRun)
        .options(joinedload(CollectionRun.source))
        .order_by(desc(CollectionRun.created_at))
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "source_id": r.source_id,
                "source_name": r.source.name if r.source else None,
                "status": r.status.value if r.status else None,
                "articles_discovered": r.articles_discovered,
                "articles_new": r.articles_new,
                "articles_duplicates": r.articles_duplicates,
                "articles_relevant": r.articles_relevant,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
                "error_message": r.error_message,
            }
            for r in runs
        ]
    }


@router.get("/articles/{article_id}/related")
def related_articles(
    article_id: int,
    top_k: int = 5,
    db: Session = Depends(get_db),
):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    # Public: only related approved
    candidates = (
        db.query(Article)
        .filter(Article.status == ArticleStatus.APPROVED, Article.id != article_id)
        .order_by(desc(Article.discovered_at))
        .limit(100)
        .all()
    )
    query_text = " ".join(filter(None, [article.title, article.summary, article.content_excerpt]))
    texts = [" ".join(filter(None, [c.title, c.summary, c.content_excerpt])) for c in candidates]
    ids = [c.id for c in candidates]
    related = find_related_stories(query_text, texts, ids, threshold=0.25, top_k=top_k)
    id_map = {c.id: c for c in candidates}
    return {
        "items": [
            {
                "id": r["id"],
                "score": r["score"],
                "title": id_map[r["id"]].title,
                "url": id_map[r["id"]].url,
            }
            for r in related
            if r["id"] in id_map
        ]
    }
