import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

# Set required env vars before importing the app module
os.environ["MONGO_URL"] = "mongodb://localhost:27017"
os.environ["IAM_API_HOST"] = "http://localhost:8080"
os.environ["IAM_SUBPATH"] = "/iam"
os.environ["MULTIAGENT_URL"] = "http://localhost:8001"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Patch MongoClient at import time so module-level connection is mocked
_mock_mongo = MagicMock()
with patch("pymongo.MongoClient", return_value=_mock_mongo):
    import main as api_main  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

app = api_main.app
verify_token = api_main.verify_token

# Disable JWT auth for all tests
app.dependency_overrides[verify_token] = lambda: None

http_client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_mongo_mocks():
    """Reset MongoDB mock call history between tests."""
    _mock_mongo.reset_mock()
    yield


# --- Validation tests ---

def test_post_empty_prompt_returns_400():
    """POST /v1/multiagent with empty prompt returns 400."""
    resp = http_client.post("/v1/multiagent", json={"prompt": ""})
    assert resp.status_code == 400


def test_post_whitespace_prompt_returns_400():
    """POST /v1/multiagent with whitespace-only prompt returns 400."""
    resp = http_client.post("/v1/multiagent", json={"prompt": "   "})
    assert resp.status_code == 400


def test_post_oversized_prompt_returns_400():
    """POST /v1/multiagent with prompt >2000 chars returns 400."""
    resp = http_client.post("/v1/multiagent", json={"prompt": "x" * 2001})
    assert resp.status_code == 400


# --- Auth test ---

def test_post_no_token_returns_403():
    """POST /v1/multiagent without Authorization header returns 403 (missing credentials)."""
    app.dependency_overrides.pop(verify_token, None)
    try:
        resp = http_client.post("/v1/multiagent", json={"prompt": "test"})
        assert resp.status_code == 403
    finally:
        app.dependency_overrides[verify_token] = lambda: None


# --- Happy-path tests ---

def test_post_valid_prompt_returns_201():
    """POST /v1/multiagent with valid prompt returns 201 with id and status."""
    with patch.object(api_main, "_dispatch_run", new_callable=AsyncMock):
        resp = http_client.post(
            "/v1/multiagent", json={"prompt": "research something"})
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["status"] == "pending"


def test_get_unknown_id_returns_404():
    """GET /v1/multiagent/{id} for unknown id returns 404."""
    api_main.db["multiagent"].find_one.return_value = None
    resp = http_client.get("/v1/multiagent/nonexistent-id")
    assert resp.status_code == 404


def test_get_known_id_returns_200_with_all_fields():
    """GET /v1/multiagent/{id} for known id returns 200 with full document."""
    doc = {
        "id": "abc123",
        "prompt": "test",
        "status": "done",
        "result": "output",
        "created_at": "2026-05-19T00:00:00+00:00",
        "updated_at": "2026-05-19T00:00:01+00:00",
    }
    api_main.db["multiagent"].find_one.return_value = doc
    resp = http_client.get("/v1/multiagent/abc123")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == "abc123"
    assert data["status"] == "done"
    assert data["result"] == "output"
