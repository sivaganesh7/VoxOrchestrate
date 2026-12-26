import logging
import secrets
from contextlib import asynccontextmanager
from importlib.resources import files

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from vox.config import Settings
from vox.extraction import make_extractor
from vox.models import CallRequest, ReviewRequest
from vox.service import ConflictError, VisitService
from vox.storage import Database

logger = logging.getLogger("vox")


def create_app(settings: Settings | None = None, database: Database | None = None):
    settings = settings or Settings()
    db = database or Database(settings.database_url)
    service = VisitService(db, make_extractor(settings.extractor_mode, settings.openai_model))

    @asynccontextmanager
    async def lifespan(app):
        db.initialize()
        db.seed()
        yield
        if database is None:
            db.engine.dispose()

    app = FastAPI(title="VoxOrchestrate", version="0.1.0", lifespan=lifespan)
    app.state.database = db

    def authenticate(authorization: str | None = Header(default=None)):
        if settings.api_token and not secrets.compare_digest(
            authorization or "", f"Bearer {settings.api_token}"
        ):
            raise HTTPException(401, "A valid API bearer token is required.")

    def flush():
        try:
            db.flush_audit(settings.mongo_url)
        except Exception:
            logger.warning("MongoDB audit delivery deferred; SQL outbox retained", exc_info=True)

    @app.get("/health")
    def health():
        try:
            with db.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as error:
            raise HTTPException(503, "Relational database unavailable") from error
        return {
            "status": "ok",
            "extractor": settings.extractor_mode,
            "database": db.engine.dialect.name,
            "mongo_configured": bool(settings.mongo_url),
        }

    @app.get("/api/snapshot", dependencies=[Depends(authenticate)])
    def snapshot():
        return db.snapshot()

    @app.post("/api/calls", dependencies=[Depends(authenticate)])
    def call(request: CallRequest):
        try:
            result = service.process(request)
        except KeyError as error:
            raise HTTPException(404, "Visit not found") from error
        except ConflictError as error:
            raise HTTPException(409, str(error)) from error
        flush()
        return result

    @app.post("/api/reviews/{visit_id}", dependencies=[Depends(authenticate)])
    def review(visit_id: str, request: ReviewRequest):
        try:
            result = service.review(visit_id, request.action, request.note)
        except KeyError as error:
            raise HTTPException(404, "Visit not found") from error
        except ConflictError as error:
            raise HTTPException(409, str(error)) from error
        flush()
        return result

    @app.post("/api/audit/retry", dependencies=[Depends(authenticate)])
    def retry_audit():
        if not settings.mongo_url:
            raise HTTPException(409, "MongoDB is not configured in local demo mode.")
        try:
            return {"delivered": db.flush_audit(settings.mongo_url)}
        except Exception as error:
            raise HTTPException(503, "Audit store unavailable; retry later.") from error

    static = str(files("vox").joinpath("static"))
    app.mount("/static", StaticFiles(directory=static), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(f"{static}/index.html")

    return app


app = create_app()
