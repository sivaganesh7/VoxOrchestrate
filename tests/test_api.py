from fastapi.testclient import TestClient

from vox.api import create_app
from vox.config import Settings


def test_api_auth_validation_and_dashboard(db):
    app = create_app(Settings(api_token="test-token", extractor_mode="demo", mongo_url=""), db)
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/api/snapshot").status_code == 401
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
