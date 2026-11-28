"""
EGIIP FastAPI application entrypoint.
"""
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from app.core.config import settings
from app.core.database import engine, Base
from app.api.routes import auth, articles, admin, entities, events, meta

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("egiip")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Eswatini Global Information Intelligence Platform – MVP",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled request error on %s", request.url.path, exc_info=exc)
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )
    return HTMLResponse("<h1>Internal server error</h1>", status_code=500)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS + ["*"] if settings.DEBUG else settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(auth.router, prefix="/api/v1")
app.include_router(articles.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(entities.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")
app.include_router(meta.router, prefix="/api/v1")

# Frontend paths
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR)) if TEMPLATES_DIR.exists() else None


@app.on_event("startup")
def on_startup():
    logger.info("EGIIP starting up – creating tables if needed")
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables ready")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


# ---------- Frontend pages ----------
def _page(name: str):
    path = TEMPLATES_DIR / name
    if path.exists():
        return FileResponse(
            path,
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
    return HTMLResponse(f"<h1>Template {name} not found</h1>", status_code=404)


@app.get("/")
def index():
    return _page("public/index.html")


@app.get("/search")
def search_page():
    return _page("public/search.html")


@app.get("/article/{article_id}")
def article_page(article_id: int):
    return _page("public/article.html")


@app.get("/categories")
def categories_page():
    return _page("public/categories.html")


@app.get("/entities")
def entities_page():
    return _page("public/entities.html")


@app.get("/entities/{entity_id}")
def entity_detail_page(entity_id: int):
    return _page("public/entities.html")


@app.get("/about")
def about_page():
    return _page("public/about.html")


@app.get("/login")
def login_page():
    return _page("auth/login.html")


@app.get("/admin")
@app.get("/admin/")
def admin_dashboard():
    return _page("admin/dashboard.html")


@app.get("/admin/review")
def admin_review():
    return _page("admin/review.html")


@app.get("/admin/sources")
def admin_sources():
    return _page("admin/sources.html")


@app.get("/admin/articles")
def admin_articles():
    return _page("admin/articles.html")


@app.get("/admin/users")
def admin_users():
    return _page("admin/users.html")


@app.get("/admin/entities")
def admin_entities():
    return _page("admin/entities.html")


@app.get("/admin/events")
def admin_events():
    return _page("admin/events.html")


@app.get("/admin/audit")
def admin_audit():
    return _page("admin/audit.html")


@app.get("/admin/collection")
def admin_collection():
    return _page("admin/collection.html")


@app.get("/graph")
def entity_graph_page():
    return _page("public/graph.html")
