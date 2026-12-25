from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_student_full_state_and_comments_survive_restart(db_path: Path) -> None:
    """Student scenario 1 (AC-07-01, AC-02-01, AC-06-01):
    Full lifecycle (assignee, CLOSED status, 2 ordered comments) persists across restart,
    and GET /issues/{id} does not include nested 'comments'.
    """
    with TestClient(create_app(db_path=db_path)) as client1:
        created = client1.post(
            "/issues",
            json={"title": "Crash on export", "description": "CSV fails", "priority": "high"},
        )
        assert created.status_code == 201
        issue_id = created.json()["id"]

        assert client1.patch(f"/issues/{issue_id}", json={"assignee_id": 1}).status_code == 200
        assert (
            client1.patch(f"/issues/{issue_id}/status", json={"status": "IN_PROGRESS"}).status_code
            == 200
        )
        assert (
            client1.patch(f"/issues/{issue_id}/status", json={"status": "CLOSED"}).status_code
            == 200
        )

        c1 = client1.post(
            f"/issues/{issue_id}/comments",
            json={"author_id": 1, "body": "Fixed delimiter handling"},
        )
        c2 = client1.post(
            f"/issues/{issue_id}/comments",
            json={"author_id": 2, "body": "Verified after closing"},
        )
        assert c1.status_code == 201
        assert c2.status_code == 201

    with TestClient(create_app(db_path=db_path)) as client2:
        issue_resp = client2.get(f"/issues/{issue_id}")
        assert issue_resp.status_code == 200
        issue_data = issue_resp.json()
        assert "comments" not in issue_data
        assert issue_data["status"] == "CLOSED"
        assert issue_data["assignee_id"] == 1
        assert issue_data["priority"] == "high"

        comments_resp = client2.get(f"/issues/{issue_id}/comments")
        assert comments_resp.status_code == 200
        comments = comments_resp.json()
        assert [c["author_id"] for c in comments] == [1, 2]
        assert [c["body"] for c in comments] == [
            "Fixed delimiter handling",
            "Verified after closing",
        ]


def test_student_issue_creation_order_tiebreaker_and_apostrophe_in_title(
    client: TestClient,
) -> None:
    """Student scenario 2 (AC-01-01, AC-02-01, FR-01, FR-07):
    Control title 'Save button' and apostrophe title \"O'Brien\" both return 201,
    round-trip verbatim via GET /issues/{id}, and list deterministically by id ASC.
    """
    r1 = client.post("/issues", json={"title": "Save button"})
    r2 = client.post("/issues", json={"title": "O'Brien"})
    assert r1.status_code == 201
    assert r2.status_code == 201

    id1 = r1.json()["id"]
    id2 = r2.json()["id"]
    assert id2 > id1

    g1 = client.get(f"/issues/{id1}")
    g2 = client.get(f"/issues/{id2}")
    assert g1.status_code == 200 and g1.json()["title"] == "Save button"
    assert g2.status_code == 200 and g2.json()["title"] == "O'Brien"

    listed = client.get("/issues")
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()] == ["Save button", "O'Brien"]
