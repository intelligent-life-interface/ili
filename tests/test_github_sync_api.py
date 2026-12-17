"""Tests for POST /api/projects/github/sync.

Mocks github_project_sync.sync_github_projects (jobs/ module, no real git needed
here — that's covered by tests/test_github_project_sync.py) and checks the wiring:
query params are passed through, the result lands unchanged in the response, and
a sync error surfaces as HTTP 500 instead of being swallowed.
"""
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

# Same path that app/api/github_import.py mounts at request time
_JOBS_DIR = Path(__file__).resolve().parents[1] / "jobs"
if str(_JOBS_DIR) not in sys.path:
    sys.path.insert(0, str(_JOBS_DIR))


def test_github_sync_endpoint_returns_sync_result():
    fake_result = {
        "synced": [{"full_name": "octocat/demo", "status": "pulled", "board_id": "demo"}],
        "errors": [],
        "skipped": [],
    }

    with patch("github_project_sync.sync_github_projects", return_value=fake_result) as mock_sync:
        response = client.post("/api/projects/github/sync")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["synced"] == fake_result["synced"]
    mock_sync.assert_called_once_with(board_id=None, dry_run=False)


def test_github_sync_endpoint_passes_board_id_and_dry_run():
    fake_result = {"synced": [], "errors": [], "skipped": []}

    with patch("github_project_sync.sync_github_projects", return_value=fake_result) as mock_sync:
        response = client.post("/api/projects/github/sync?board_id=demo&dry_run=true")

    assert response.status_code == 200
    mock_sync.assert_called_once_with(board_id="demo", dry_run=True)


def test_github_sync_endpoint_sync_exception_becomes_500():
    # raise_server_exceptions=False so the FastAPI exception handler runs instead
    # of the TestClient just re-raising the exception.
    no_raise_client = TestClient(app, raise_server_exceptions=False)
    with patch("github_project_sync.sync_github_projects", side_effect=RuntimeError("boom")):
        response = no_raise_client.post("/api/projects/github/sync")

    assert response.status_code == 500
    # The dashboard's global exception handler normalizes HTTPException to
    # {"error": ...} instead of FastAPI's default {"detail": ...}.
    assert "boom" in response.json()["error"]
