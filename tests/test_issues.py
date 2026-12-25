from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def test_create_issue_defaults_and_title_trim(client: TestClient) -> None:
    """T01 / AC-01-01: minimal payload creates OPEN medium issue with empty description."""
    resp = client.post("/issues", json={"title": "  Login button broken  "})
    assert resp.status_code == 201
    data = resp.json()
    assert isinstance(data["id"], int) and data["id"] >= 1
    assert data["title"] == "Login button broken"
    assert data["description"] == ""
    assert data["status"] == "OPEN"
    assert data["priority"] == "medium"
    assert data["assignee_id"] is None
    assert data["created_at"].endswith("Z")


@pytest.mark.parametrize(
    ("raw_title", "expected_status"),
    [
        ("  ab  ", 422),
        ("   ", 422),
        ("abc", 201),
        ("  abc  ", 201),
        ("a" * 120, 201),
        ("  " + "a" * 120 + "  ", 201),
        ("a" * 121, 422),
    ],
)
def test_create_issue_title_boundaries(
    client: TestClient, raw_title: str, expected_status: int
) -> None:
    """T02 / AC-01-02 / AC-01-03: trimmed title length boundaries 2/3/120/121."""
    resp = client.post("/issues", json={"title": raw_title})
    assert resp.status_code == expected_status
    if expected_status == 201:
        assert resp.json()["title"] == raw_title.strip()


def test_create_issue_description_and_optional_assignee_boundaries(
    client: TestClient,
) -> None:
    """AC-01-02: description 2000 chars and valid assignee_id=1 accepted; 2001 rejected."""
    ok_resp = client.post(
        "/issues",
        json={
            "title": "Boundary description",
            "description": "d" * 2000,
            "priority": "high",
            "assignee_id": 1,
        },
    )
    assert ok_resp.status_code == 201
    assert len(ok_resp.json()["description"]) == 2000
    assert ok_resp.json()["priority"] == "high"
    assert ok_resp.json()["assignee_id"] == 1

    too_long = client.post(
        "/issues",
        json={"title": "Too long description", "description": "d" * 2001},
    )
    assert too_long.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "Valid", "description": None},
        {"title": "Valid", "priority": "HIGH"},
        {"title": "Valid", "priority": None},
        {"title": "Valid", "status": "OPEN"},
        {"title": "Valid", "id": 10},
        {"title": "Valid", "created_at": "2026-12-25T00:00:00Z"},
        {"title": "Valid", "unknown": "field"},
        {"title": "Valid", "assignee_id": 99},
        {"title": "Valid", "assignee_id": 0},
        {"title": "Valid", "assignee_id": True},
        {"title": "Valid", "assignee_id": "1"},
    ],
)
def test_create_issue_rejects_invalid_fields_and_extras(
    client: TestClient, payload: dict[str, object]
) -> None:
    """AC-01-03 / AC-05-02: invalid fields, extras, or unknown assignee rejected without insert."""
    resp = client.post("/issues", json=payload)
    assert resp.status_code == 422
    assert client.get("/issues").json() == []


def test_list_and_get_issue_order_and_404(client: TestClient) -> None:
    """T03 / AC-02-01 / AC-02-03: list preserves creation order, detail matches, missing is 404."""
    first = client.post("/issues", json={"title": "First issue", "priority": "low"}).json()
    second = client.post(
        "/issues",
        json={"title": "Second issue", "description": "  keep spaces  ", "priority": "high"},
    ).json()

    list_resp = client.get("/issues")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert [i["id"] for i in items] == [first["id"], second["id"]]
    assert items[1]["description"] == "  keep spaces  "

    detail_resp = client.get(f"/issues/{second['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json() == second

    missing_resp = client.get("/issues/9999")
    assert missing_resp.status_code == 404


def test_sqlite_persistence_across_restart(db_path: Path) -> None:
    """T13 / AC-07-01: recreating app on the same SQLite DB retains created issues."""
    with TestClient(create_app(db_path=db_path)) as client1:
        created = client1.post(
            "/issues",
            json={"title": "Persist across restart", "priority": "high", "assignee_id": 2},
        )
        assert created.status_code == 201
        issue_id = created.json()["id"]

    with TestClient(create_app(db_path=db_path)) as client2:
        fetched = client2.get(f"/issues/{issue_id}")
        assert fetched.status_code == 200
        assert fetched.json()["title"] == "Persist across restart"
        assert fetched.json()["assignee_id"] == 2
