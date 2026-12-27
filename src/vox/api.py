import csv
import io
import logging
import secrets
from contextlib import asynccontextmanager
from importlib.resources import files

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response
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

    @app.get("/api/schedule.csv", dependencies=[Depends(authenticate)])
    def export_schedule():
        snapshot = db.snapshot()
        people = {person["id"]: person for person in snapshot["customers"]}
        visit_map = {visit["id"]: visit for visit in snapshot["visits"]}
        techs = {tech["id"]: tech for tech in snapshot["technicians"]}
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            ["Service date", "Slot", "Technician", "Visit", "Customer", "Appliance", "Status"]
        )
        for booking in sorted(
            snapshot["schedule"],
            key=lambda row: (row["service_date"], row["slot"], row["technician_id"]),
        ):
            visit = visit_map[booking["visit_id"]]
            values = [
                booking["service_date"],
                booking["slot"],
                techs[booking["technician_id"]]["name"],
                visit["id"],
                people[visit["customer_id"]]["name"],
                visit["appliance"],
                visit["status"],
            ]
            # Spreadsheet applications must treat customer-controlled values as text.
            writer.writerow(
                [
                    "'" + str(value)
                    if str(value).lstrip().startswith(("=", "+", "-", "@"))
                    or str(value).startswith(("\t", "\r", "\n"))
                    else value
                    for value in values
                ]
            )
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="vox-schedule.csv"'},
        )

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
