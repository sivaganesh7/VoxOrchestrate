"""Real-database checks; CI provides isolated disposable services."""

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from pymongo import MongoClient

from vox.extraction import make_extractor
from vox.models import CallRequest
from vox.service import VisitService
from vox.storage import Database, metadata


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Requires disposable PostgreSQL")
def test_postgres_concurrency_and_mongo_outbox():
    db = Database(os.environ["TEST_POSTGRES_URL"])
    # Only the explicit TEST_POSTGRES_URL is used; never a developer's DATABASE_URL.
    metadata.drop_all(db.engine)
    db.initialize()
    db.seed()
    workers = [
        VisitService(Database(os.environ["TEST_POSTGRES_URL"]), make_extractor()) for _ in range(4)
    ]
    request = CallRequest(visit_id="V001", event_id="postgres-parallel", key="2")
    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            outcomes = list(executor.map(lambda s: s.process(request), workers))
        assert all(o == outcomes[0] for o in outcomes)
        assert len(db.snapshot()["call_responses"]) == 1
        mongo_url = os.environ["TEST_MONGO_URL"]
        assert db.flush_audit(mongo_url) == 2
        assert db.flush_audit(mongo_url) == 0
        with MongoClient(mongo_url) as client:
            assert (
                client.vox.audit.find_one({"_id": "postgres-parallel"})["decision"]["status"]
                == "cancelled"
            )
        assert db.snapshot()["audit_pending"] == 0
    finally:
        for worker in workers:
            worker.database.engine.dispose()
        db.engine.dispose()
