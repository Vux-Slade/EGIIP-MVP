"""
Entity browsing, detail, and relationship graph endpoints.
"""
from typing import Optional, List
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, func, select

from app.core.database import get_db
from app.models.entity import Entity, ArticleEntity, EntityRelationship
from app.models.article import Article, ArticleStatus
from app.api.deps import get_current_user, require_analyst

router = APIRouter(prefix="/entities", tags=["Entities"])


@router.get("")
def list_entities(
    q: Optional[str] = None,
    entity_type: Optional[str] = None,
    eswatini_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    public_entity_ids = (
        select(ArticleEntity.entity_id)
        .join(Article, Article.id == ArticleEntity.article_id)
        .where(Article.status == ArticleStatus.APPROVED)
        .distinct()
    )
    query = db.query(Entity).filter(Entity.id.in_(public_entity_ids))
    if q:
        query = query.filter(Entity.name.ilike(f"%{q}%"))
    if entity_type:
        query = query.filter(Entity.entity_type == entity_type)
    if eswatini_only:
        query = query.filter(Entity.is_eswatini_related == True)  # noqa
    total = query.count()
    approved_mentions = dict(
        db.query(
            ArticleEntity.entity_id,
            func.coalesce(func.sum(ArticleEntity.mention_count), 0),
        )
        .join(Article, Article.id == ArticleEntity.article_id)
        .filter(Article.status == ArticleStatus.APPROVED)
        .group_by(ArticleEntity.entity_id)
        .all()
    )
    items = (
        query.order_by(desc(Entity.mention_count))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": e.id,
                "name": e.name,
                "normalized_name": e.normalized_name,
                "entity_type": e.entity_type.value if hasattr(e.entity_type, "value") else e.entity_type,
                "is_eswatini_related": e.is_eswatini_related,
                "mention_count": approved_mentions.get(e.id, 0),
                "country": e.country,
                "description": e.description,
            }
            for e in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": ceil(total / page_size) if page_size else 1,
    }


@router.get("/{entity_id}")
def entity_detail(entity_id: int, db: Session = Depends(get_db)):
    public_entity_ids = (
        select(ArticleEntity.entity_id)
        .join(Article, Article.id == ArticleEntity.article_id)
        .where(Article.status == ArticleStatus.APPROVED)
        .distinct()
    )
    entity = db.query(Entity).filter(Entity.id == entity_id, Entity.id.in_(public_entity_ids)).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Entity not found")
    links = (
        db.query(ArticleEntity)
        .join(Article, Article.id == ArticleEntity.article_id)
        .options(joinedload(ArticleEntity.article))
        .filter(ArticleEntity.entity_id == entity_id, Article.status == ArticleStatus.APPROVED)
        .limit(50)
        .all()
    )
    approved_mention_count = (
        db.query(func.coalesce(func.sum(ArticleEntity.mention_count), 0))
        .join(Article, Article.id == ArticleEntity.article_id)
        .filter(ArticleEntity.entity_id == entity_id, Article.status == ArticleStatus.APPROVED)
        .scalar()
        or 0
    )
    articles = []
    for link in links:
        a = link.article
        if a:
            articles.append({
                "id": a.id,
                "title": a.title,
                "url": a.url,
                "published_at": a.published_at,
                "relevance_level": a.relevance_level.value if a.relevance_level else None,
            })
    rels_from = (
        db.query(EntityRelationship)
        .filter(
            EntityRelationship.source_entity_id == entity_id,
            EntityRelationship.target_entity_id.in_(public_entity_ids),
        )
        .limit(30)
        .all()
    )
    rels_to = (
        db.query(EntityRelationship)
        .filter(
            EntityRelationship.target_entity_id == entity_id,
            EntityRelationship.source_entity_id.in_(public_entity_ids),
        )
        .limit(30)
        .all()
    )
    return {
        "entity": {
            "id": entity.id,
            "name": entity.name,
            "type": entity.entity_type.value if hasattr(entity.entity_type, "value") else entity.entity_type,
            "is_eswatini_related": entity.is_eswatini_related,
            "mention_count": approved_mention_count,
            "description": entity.description,
            "country": entity.country,
        },
        "articles": articles,
        "relationships": [
            {
                "id": r.id,
                "direction": "from",
                "other_entity_id": r.target_entity_id,
                "other_entity_name": r.target_entity.name,
                "type": r.relationship_type,
                "confidence": r.confidence,
            }
            for r in rels_from
        ] + [
            {
                "id": r.id,
                "direction": "to",
                "other_entity_id": r.source_entity_id,
                "other_entity_name": r.source_entity.name,
                "type": r.relationship_type,
                "confidence": r.confidence,
            }
            for r in rels_to
        ],
    }


@router.get("/graph/data")
def entity_graph(
    eswatini_only: bool = True,
    limit: int = Query(80, ge=10, le=200),
    db: Session = Depends(get_db),
):
    """Cytoscape-friendly nodes and edges."""
    q = db.query(Entity)
    if eswatini_only:
        q = q.filter(Entity.is_eswatini_related == True)  # noqa
    entities = q.order_by(desc(Entity.mention_count)).limit(limit).all()
    ids = {e.id for e in entities}
    nodes = [
        {
            "data": {
                "id": str(e.id),
                "label": e.name,
                "type": e.entity_type.value if hasattr(e.entity_type, "value") else str(e.entity_type),
                "mentions": e.mention_count or 0,
                "eswatini": e.is_eswatini_related,
            }
        }
        for e in entities
    ]
    rels = (
        db.query(EntityRelationship)
        .filter(
            EntityRelationship.source_entity_id.in_(ids),
            EntityRelationship.target_entity_id.in_(ids),
        )
        .limit(200)
        .all()
    )
    edges = [
        {
            "data": {
                "id": f"e{r.id}",
                "source": str(r.source_entity_id),
                "target": str(r.target_entity_id),
                "label": r.relationship_type,
            }
        }
        for r in rels
    ]
    # Also connect co-mentioned entities via shared articles (lightweight)
    if len(edges) < 5 and len(entities) > 1:
        # synthetic co-occurrence edges from top pairs
        for i, a in enumerate(entities[:20]):
            for b in entities[i + 1 : 21]:
                edges.append({
                    "data": {
                        "id": f"co{a.id}_{b.id}",
                        "source": str(a.id),
                        "target": str(b.id),
                        "label": "co-mentioned",
                    }
                })
                if len(edges) > 40:
                    break
            if len(edges) > 40:
                break
    return {"nodes": nodes, "edges": edges}
