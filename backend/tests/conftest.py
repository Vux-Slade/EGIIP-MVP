"""
Pytest fixtures: in-memory SQLite DB and FastAPI TestClient.
"""
import os
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

# Force test env before app imports
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-32b"
os.environ["ENVIRONMENT"] = "test"
os.environ["DEBUG"] = "false"

from app.core.database import Base, get_db
from app.core.security import get_password_hash
from app.models.user import User, UserRole
from app.models.article import Article, ArticleStatus, RelevanceLevel
from app.models.source import Source, SourceType, SourceStatus
from app.main import app


@pytest.fixture(scope="function")
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite: enable FK
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def db(db_engine):
    Session = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_engine, db):
    Session = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)

    def override_get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def admin_user(db):
    user = User(
        email="admin@example.com",
        full_name="Test Admin",
        hashed_password=get_password_hash("TestAdmin123!"),
        role=UserRole.ADMINISTRATOR,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def analyst_user(db):
    user = User(
        email="analyst@example.com",
        full_name="Test Analyst",
        hashed_password=get_password_hash("TestAnalyst123!"),
        role=UserRole.ANALYST,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def auth_headers(client, admin_user):
    r = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@example.com", "password": "TestAdmin123!"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_approved_article(db):
    src = Source(
        name="Test Source",
        url="https://example.com/test-feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=True,
    )
    db.add(src)
    db.flush()
    art = Article(
        source_id=src.id,
        title="Eswatini sample approved article for tests",
        url="https://example.com/sample-approved-article",
        description="Test description about Mbabane",
        summary="Summary of Eswatini related content.",
        status=ArticleStatus.APPROVED,
        relevance_score=0.8,
        relevance_level=RelevanceLevel.DIRECT,
        is_sample=True,
        categories=["Politics and Governance"],
        keywords=["eswatini", "mbabane"],
    )
    db.add(art)
    db.commit()
    db.refresh(art)
    return art


@pytest.fixture
def sample_pending_article(db):
    art = Article(
        title="Pending Eswatini review item",
        url="https://example.com/pending-article",
        description="Needs human review",
        summary="Pending summary",
        status=ArticleStatus.PENDING_REVIEW,
        relevance_score=0.6,
        relevance_level=RelevanceLevel.INDIRECT,
        is_sample=True,
    )
    db.add(art)
    db.commit()
    db.refresh(art)
    return art
