from fastapi.testclient import TestClient

from vox.api import create_app
from vox.config import Settings


def test_api_auth_validation_and_dashboard(db):
    app = create_app(Settings(api_token="test-token", extractor_mode="demo", mongo_url=""), db)
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/api/snapshot").status_code == 401
        assert client.get("/api/schedule.csv").status_code == 401
        client.headers["Authorization"] = "Bearer test-token"
        assert len(client.get("/api/snapshot").json()["visits"]) == 14
        assert client.post("/api/calls", json={"visit_id": "bad"}).status_code == 422
        payload = {"visit_id": "V001", "event_id": "api-test-001", "key": "7"}
        assert client.post("/api/calls", json=payload).json()["status"] == "invalid_key"
        assert client.post("/api/calls", json={**payload, "key": "1"}).status_code == 409
        assert (
            client.post(
                "/api/calls", json={**payload, "event_id": "missing-001", "visit_id": "V999"}
            ).status_code
            == 404
        )
        assert client.post("/api/audit/retry").status_code == 409


def test_activity_keeps_transcript_review_and_export_in_sync(db):
    import csv
    import io

    from sqlalchemy import update

    from vox.storage import customers

    app = create_app(Settings(api_token="", extractor_mode="demo", mongo_url=""), db)
    with TestClient(app) as client:
        response = client.post(
            "/api/calls",
            json={
                "visit_id": "V001",
                "event_id": "activity-urgent",
                "key": "1",
                "text": "Burning smell from the appliance",
            },
        )
        assert response.json()["status"] == "human_review"
        assert (
            client.post(
                "/api/reviews/V001", json={"action": "keep_pending", "note": "     "}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/reviews/V001",
                json={"action": "keep_pending", "note": "  Escalated to safety team  "},
            ).status_code
            == 200
        )
        snapshot = client.get("/api/snapshot").json()
        assert len(snapshot["activity"]) == 2
        assert snapshot["activity"][0]["document"]["note"] == "Escalated to safety team"
        transcript = snapshot["activity"][1]["document"]["transcript"]
        assert transcript[1]["text"] == "Burning smell from the appliance"
        assert all(not entry["delivered"] for entry in snapshot["activity"])
        with db.transaction() as conn:
            conn.execute(update(customers).where(customers.c.id == "C001").values(name="=1+1"))
        exported = client.get("/api/schedule.csv")
        assert exported.status_code == 200
        rows = list(csv.DictReader(io.StringIO(exported.text)))
        assert len(rows) == 10
        assert next(row for row in rows if row["Visit"] == "V001")["Customer"] == "'=1+1"
        assert next(row for row in rows if row["Visit"] == "V001")["Status"] == "human_review"
        assert (
            client.post(
                "/api/reviews/V001",
                json={"action": "cancel", "note": "Customer requested cancellation"},
            ).status_code
            == 200
        )
        rows = list(csv.DictReader(io.StringIO(client.get("/api/schedule.csv").text)))
        assert "V001" not in {row["Visit"] for row in rows}
        assert "V011" in {row["Visit"] for row in rows}
