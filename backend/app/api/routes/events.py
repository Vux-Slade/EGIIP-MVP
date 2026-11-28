"""
Events and related article endpoints.
"""
from typing import Optional
from math import ceil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc

from app.core.database import get_db
from app.models.verification import Event, EventArticle
from app.models.article import Article
from app.api.deps import require_analyst, require_admin
from app.models.user import User
from pydantic import BaseModel, Field

router = APIRouter(prefix="/events", tags=["Events"])


class EventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    event_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    location: Optional[str] = None
    is_eswatini_related: bool = True


@router.get("")
def list_events(
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Event)
    if q:
        query = query.filter(Event.title.ilike(f"%{q}%"))
    total = query.count()
    items = query.order_by(desc(Event.start_date).nullslast(), desc(Event.created_at)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "id": e.id,
                "title": e.title,
                "description": e.description,
                "event_type": e.event_type,
                "start_date": e.start_date,
                "end_date": e.end_date,
                "location": e.location,
                "is_eswatini_related": e.is_eswatini_related,
            }
            for e in items
        ],
        "total": total,
        "page": page,
        "pages": ceil(total / page_size) if page_size else 1,
    }


@router.get("/{event_id}")
def get_event(event_id: int, db: Session = Depends(get_db)):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    links = (
        db.query(EventArticle)
        .options(joinedload(EventArticle.article))
        .filter(EventArticle.event_id == event_id)
        .all()
    )
    return {
        "event": {
            "id": event.id,
            "title": event.title,
            "description": event.description,
            "event_type": event.event_type,
            "start_date": event.start_date,
            "end_date": event.end_date,
            "location": event.location,
        },
        "articles": [
            {
                "id": l.article.id,
                "title": l.article.title,
                "status": l.article.status.value if l.article.status else None,
            }
            for l in links if l.article
        ],
    }


@router.post("", status_code=201)
def create_event(
    payload: EventCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst),
):
    event = Event(**payload.model_dump())
    db.add(event)
    db.commit()
    db.refresh(event)
    return {"id": event.id, "title": event.title}
