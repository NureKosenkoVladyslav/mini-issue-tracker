from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import get_connection


def test_add_and_list_comments_order_and_trim(client: TestClient) -> None:
    """T11 / AC-06-01: valid comments return 201, trim body, and list in creation order."""
    issue_id = client.post("/issues", json={"title": "Issue with comments"}).json()["id"]

    assert client.get(f"/issues/{issue_id}/comments").json() == []

    c1 = client.post(
        f"/issues/{issue_id}/comments",
        json={"author_id": 1, "body": "  First note  "},
    )
    assert c1.status_code == 201
    c1_data = c1.json()
    assert c1_data["issue_id"] == issue_id
    assert c1_data["author_id"] == 1
    assert c1_data["body"] == "First note"
    assert c1_data["created_at"].endswith("Z")

    c2 = client.post(
        f"/issues/{issue_id}/comments",
        json={"author_id": 2, "body": "x" * 1000},
    )
    assert c2.status_code == 201

    listed = client.get(f"/issues/{issue_id}/comments")
    assert listed.status_code == 200
    items = listed.json()
    assert [c["id"] for c in items] == [c1_data["id"], c2.json()["id"]]


@pytest.mark.parametrize(
    "payload",
    [
        {"author_id": 1, "body": ""},
        {"author_id": 1, "body": "   \n\t  "},
        {"author_id": 1, "body": "a" * 1001},
        {"author_id": 1, "body": "  " + "a" * 1000 + "  "},
        {"author_id": 99, "body": "Unknown author"},
        {"author_id": 0, "body": "Zero author"},
        {"author_id": True, "body": "Bool author"},
        {"author_id": "1", "body": "String author"},
        {"author_id": 1, "body": "Extra field", "issue_id": 1},
    ],
)
def test_comment_validation_errors(
    client: TestClient, payload: dict[str, object]
) -> None:
    """T11 / AC-06-02: invalid comment body, unknown author, or extra field rejected with 422."""
    issue_id = client.post("/issues", json={"title": "Issue for invalid comments"}).json()["id"]
    resp = client.post(f"/issues/{issue_id}/comments", json=payload)
    assert resp.status_code == 422
    assert client.get(f"/issues/{issue_id}/comments").json() == []


def test_comment_missing_issue_404_and_closed_issue_allowed(
    client: TestClient, db_path: Path
) -> None:
    """T12 / AC-06-01 / AC-06-02: missing issue gives 404; CLOSED issue accepts comments."""
    post_missing = client.post(
        "/issues/9999/comments",
        json={"author_id": 1, "body": "Ghost issue"},
    )
    assert post_missing.status_code == 404

    get_missing = client.get("/issues/9999/comments")
    assert get_missing.status_code == 404

    issue_id = client.post("/issues", json={"title": "Closed issue for comment"}).json()["id"]
    with get_connection(db_path) as conn:
        conn.execute("UPDATE issues SET status = ? WHERE id = ?;", ("CLOSED", issue_id))
        conn.commit()

    resp = client.post(
        f"/issues/{issue_id}/comments",
        json={"author_id": 2, "body": "Follow-up after close"},
    )
    assert resp.status_code == 201
    assert resp.json()["body"] == "Follow-up after close"
    assert len(client.get(f"/issues/{issue_id}/comments").json()) == 1
