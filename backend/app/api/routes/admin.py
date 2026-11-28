"""
Administration and review endpoints.
"""
import logging
from datetime import datetime, timezone
from math import ceil
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, func

from app.core.database import get_db
from app.core.security import get_password_hash
from app.models.user import User, UserRole
from app.models.source import Source, SourceStatus, SourceType
from app.models.article import Article, ArticleStatus
from app.models.collection import CollectionRun, ManualSubmission
from app.models.verification import VerificationRecord, VerificationDecision, AuditLog
from app.models.entity import Entity
from app.schemas.article import (
    SourceCreate, SourceUpdate, SourceOut, ArticleOut, ArticleListOut,
    ArticleReviewAction, ManualURLSubmit, PlatformStats
)
from app.schemas.user import UserOut, UserCreate
from app.api.deps import require_admin, require_analyst, require_user
from app.services.collection.rss import is_url_safe, publisher_name_from_url
from app.tasks.collection_tasks import collect_source
from app.tasks.processing_tasks import process_article_task

router = APIRouter(prefix="/admin", tags=["Administration"])
logger = logging.getLogger("egiip.api.admin")


def _article_out(article: Article) -> ArticleOut:
    result = ArticleOut.model_validate(article)
    if article.publisher_name:
        result.source_name = article.publisher_name
    elif publisher_name := publisher_name_from_url(article.url):
        result.source_name = publisher_name
    elif article.source:
        result.source_name = article.source.name
    return result


# ---------- Sources ----------
@router.get("/sources", response_model=List[SourceOut])
def list_sources(
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    return db.query(Source).order_by(Source.name).all()


@router.post("/sources", response_model=SourceOut, status_code=201)
def create_source(
    payload: SourceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    if not is_url_safe(payload.url):
        raise HTTPException(status_code=400, detail="URL failed safety validation")
    source_data = payload.model_dump()
    if payload.source_type == SourceType.MANUAL:
        source_data["status"] = SourceStatus.PAUSED
    source = Source(**source_data)
    db.add(source)
    db.commit()
    db.refresh(source)
    _audit(db, user, "source.create", "source", source.id)
    return source


@router.patch("/sources/{source_id}", response_model=SourceOut)
def update_source(
    source_id: int,
    payload: SourceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(source, k, v)
    db.commit()
    db.refresh(source)
    _audit(db, user, "source.update", "source", source.id)
    return source


@router.post("/sources/{source_id}/collect")
def trigger_collect(
    source_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.status != SourceStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Source is not active")
    if source.source_type != SourceType.RSS:
        raise HTTPException(status_code=409, detail="Only RSS sources can be collected")
    try:
        task = collect_source.delay(source_id)
    except Exception as exc:
        logger.exception("Could not queue collection for source %s", source_id)
        raise HTTPException(
            status_code=503,
            detail="Collection queue is unavailable; check the Celery worker and Redis.",
        ) from exc
    _audit(db, user, "source.collect", "source", source_id)
    return {"status": "queued", "source_id": source_id, "task_id": task.id}


# ---------- Review Queue ----------
@router.get("/review/queue", response_model=ArticleListOut)
def review_queue(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[ArticleStatus] = ArticleStatus.PENDING_REVIEW,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    query = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.status == (status or ArticleStatus.PENDING_REVIEW))
    )
    total = query.count()
    items = (
        query.order_by(desc(Article.relevance_score), desc(Article.discovered_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ArticleListOut(
        items=[_article_out(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if page_size else 1,
    )


@router.get("/review/articles/{article_id}")
def get_review_article(
    article_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    article = (
        db.query(Article)
        .options(joinedload(Article.source))
        .filter(Article.id == article_id)
        .first()
    )
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return {
        "article": _article_out(article),
        "relevance_reasons": article.relevance_reasons,
        "content_excerpt": article.content_excerpt,
        "source": article.source.name if article.source else None,
    }


@router.post("/review/articles/{article_id}")
def review_article(
    article_id: int,
    action: ArticleReviewAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    previous = article.status.value
    if action.decision == VerificationDecision.APPROVED:
        article.status = ArticleStatus.APPROVED
        article.verified_at = datetime.now(timezone.utc)
        article.verified_by_id = user.id
    elif action.decision == VerificationDecision.REJECTED:
        article.status = ArticleStatus.REJECTED
        article.verified_at = datetime.now(timezone.utc)
        article.verified_by_id = user.id
    elif action.decision == VerificationDecision.ARCHIVED:
        article.status = ArticleStatus.ARCHIVED
    elif action.decision == VerificationDecision.DISPUTED:
        article.status = ArticleStatus.UNDER_REVIEW
    else:
        article.status = ArticleStatus.UNDER_REVIEW

    record = VerificationRecord(
        article_id=article.id,
        reviewer_id=user.id,
        decision=action.decision,
        notes=action.notes,
        editorial_notes=action.editorial_notes,
        relevance_confirmed=action.relevance_confirmed,
        previous_status=previous,
        new_status=article.status.value,
    )
    db.add(record)
    db.commit()
    _audit(db, user, "article.review", "article", article.id, {
        "decision": action.decision.value,
        "from": previous,
        "to": article.status.value,
    })
    return {
        "status": "ok",
        "article_id": article.id,
        "new_status": article.status.value,
    }


@router.post("/articles/{article_id}/feature")
def feature_article(
    article_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article or article.status != ArticleStatus.APPROVED:
        raise HTTPException(status_code=404, detail="Published article not found")
    article.is_featured = True
    db.commit()
    _audit(db, user, "article.feature", "article", article.id)
    return {"status": "ok", "article_id": article.id, "is_featured": True}


@router.post("/articles/{article_id}/unpublish")
def unpublish_article(
    article_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    previous = article.status.value
    article.status = ArticleStatus.ARCHIVED
    article.is_featured = False
    db.add(VerificationRecord(
        article_id=article.id,
        reviewer_id=user.id,
        decision=VerificationDecision.ARCHIVED,
        notes="Unpublished by administrator",
        previous_status=previous,
        new_status=article.status.value,
    ))
    db.commit()
    _audit(db, user, "article.unpublish", "article", article.id, {"from": previous, "to": article.status.value})
    return {"status": "ok", "article_id": article.id, "new_status": article.status.value}


@router.get("/agent-activity")
def agent_activity(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    entries = (
        db.query(AuditLog)
        .filter(AuditLog.action.like("agent.%"))
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": entry.id,
            "action": entry.action,
            "article_id": entry.resource_id,
            "details": entry.details,
            "created_at": entry.created_at,
        }
        for entry in entries
    ]


# ---------- Manual URL ----------
@router.post("/submit-url")
def submit_url(
    payload: ManualURLSubmit,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    if not is_url_safe(payload.url):
        raise HTTPException(status_code=400, detail="URL failed safety validation")
    existing = db.query(Article).filter(Article.url == payload.url).first()
    if existing:
        return {"status": "exists", "article_id": existing.id}

    sub = ManualSubmission(
        url=payload.url,
        submitter_id=user.id,
        notes=payload.notes,
        status="pending",
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    # Create a minimal article record and process
    article = Article(
        title=f"Manual submission: {payload.url[:80]}",
        url=payload.url,
        status=ArticleStatus.DISCOVERED,
        description=payload.notes,
    )
    db.add(article)
    db.commit()
    db.refresh(article)
    sub.resulting_article_id = article.id
    sub.status = "processing"
    db.commit()

    process_article_task.delay(article.id)
    return {"status": "queued", "submission_id": sub.id, "article_id": article.id}


# ---------- Users (admin) ----------
@router.get("/users", response_model=List[UserOut])
def list_users(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return db.query(User).order_by(User.email).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email exists")
    u = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
        role=payload.role,
        is_active=True,
        is_verified=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    _audit(db, admin, "user.create", "user", u.id)
    return UserOut.model_validate(u)


# ---------- Collection runs ----------
@router.get("/collection-runs")
def collection_runs(
    limit: int = 50,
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
    return [
        {
            "id": r.id,
            "source_id": r.source_id,
            "source_name": r.source.name if r.source else None,
            "status": r.status.value,
            "articles_new": r.articles_new,
            "articles_discovered": r.articles_discovered,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "error_message": r.error_message,
        }
        for r in runs
    ]


# ---------- Entities ----------
@router.get("/entities")
def list_entities(
    q: Optional[str] = None,
    eswatini_only: bool = False,
    page: int = 1,
    page_size: int = 30,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    query = db.query(Entity)
    if q:
        query = query.filter(Entity.name.ilike(f"%{q}%"))
    if eswatini_only:
        query = query.filter(Entity.is_eswatini_related == True)  # noqa
    total = query.count()
    items = query.order_by(desc(Entity.mention_count)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "id": e.id,
                "name": e.name,
                "type": e.entity_type.value,
                "is_eswatini_related": e.is_eswatini_related,
                "mention_count": e.mention_count,
            }
            for e in items
        ],
        "total": total,
    }


# ---------- Stats ----------
@router.get("/stats", response_model=PlatformStats)
def admin_stats(db: Session = Depends(get_db), user: User = Depends(require_analyst)):
    total = db.query(func.count(Article.id)).scalar() or 0
    approved = db.query(func.count(Article.id)).filter(Article.status == ArticleStatus.APPROVED).scalar() or 0
    auto_published = (
        db.query(func.count(Article.id))
        .filter(Article.auto_published_at.isnot(None), Article.status == ArticleStatus.APPROVED)
        .scalar()
        or 0
    )
    pending = db.query(func.count(Article.id)).filter(Article.status == ArticleStatus.PENDING_REVIEW).scalar() or 0
    sources = db.query(func.count(Source.id)).scalar() or 0
    active = db.query(func.count(Source.id)).filter(Source.status == SourceStatus.ACTIVE).scalar() or 0
    entities = db.query(func.count(Entity.id)).scalar() or 0
    return PlatformStats(
        total_articles=total,
        approved_articles=approved,
        auto_published_articles=auto_published,
        pending_review=pending,
        total_sources=sources,
        active_sources=active,
        total_entities=entities,
    )


def _audit(db, user, action, resource_type=None, resource_id=None, details=None):
    log = AuditLog(
        user_id=user.id if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
    )
    db.add(log)
    db.commit()
