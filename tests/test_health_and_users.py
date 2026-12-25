from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.database import init_db


def test_health_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_list_users_ordered_by_id(client: TestClient) -> None:
    resp = client.get("/users")
    assert resp.status_code == 200
    assert resp.json() == [
        {"id": 1, "name": "Agent A"},
        {"id": 2, "name": "Agent B"},
    ]


def test_init_db_is_idempotent(db_path: Path, client: TestClient) -> None:
    init_db(db_path)
    init_db(db_path)
    resp = client.get("/users")
    assert resp.status_code == 200
    assert len(resp.json()) == 2
