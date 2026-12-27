"""Capture real PostgreSQL/MongoDB evidence after running mock demo conversations."""

import json
from datetime import UTC, datetime
from pathlib import Path

from pymongo import MongoClient
from sqlalchemy import inspect, text

from vox.config import Settings
from vox.storage import Database


def main():
    settings = Settings()
    db = Database(settings.database_url)
    if db.engine.dialect.name != "postgresql" or not settings.mongo_url:
        raise SystemExit(
            "Configure PostgreSQL DATABASE_URL and MONGO_URL before capturing evidence."
        )
    query = Path("docs/queries.sql").read_text(encoding="utf-8").split(";")[0]
    try:
        with db.engine.connect() as conn:
            rows = [dict(row) for row in conn.execute(text(query)).mappings()]
            postgres_version = conn.execute(text("SELECT version()")).scalar_one()
        inspector = inspect(db.engine)
        schema = {
            table: {
                "columns": [
                    {"name": c["name"], "type": str(c["type"]), "nullable": c["nullable"]}
                    for c in inspector.get_columns(table)
                ],
                "unique_constraints": inspector.get_unique_constraints(table),
            }
            for table in inspector.get_table_names()
        }
        with MongoClient(settings.mongo_url, serverSelectionTimeoutMS=3000) as mongo:
            handoffs = list(mongo.vox.audit.find({"human_handoff": True}))
            sample = mongo.vox.audit.find_one(
                {"human_handoff": True, "transcript": {"$exists": True}}
            )
            mongo_version = mongo.server_info()["version"]
        if not rows or sample is None:
            raise SystemExit("Run a mock human-handoff conversation and deliver its audit first.")
        report = {
            "captured_at": datetime.now(UTC).isoformat(),
            "data": "Mock customers only; captured from running database services.",
            "postgres_version": postgres_version,
            "mongo_version": mongo_version,
            "mongo_deployment": "Atlas"
            if settings.mongo_url.startswith("mongodb+srv://")
            else "local",
            "schema": schema,
            "schedule_query": query,
            "schedule_results": rows,
            "mongo_query": {"human_handoff": True},
            "mongo_results": handoffs,
            "saved_document": sample,
        }
        target = Path("docs/evidence/live-databases.json")
        target.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8"
        )
        print(f"Saved {len(rows)} schedule rows and {len(handoffs)} MongoDB handoffs to {target}")
    finally:
        db.engine.dispose()


if __name__ == "__main__":
    main()
