"""Curated AI-generated tests for LR3 (T1): 5 accepted verbatim + 1 strengthened by student.

Raw unmodified AI draft is preserved in reports/lr3/t-ai-draft.txt.
Test #7 from draft was rejected due to overlap with test #2 and tests/test_student_scenarios.py.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_create_issue_preserves_straight_apostrophe_in_title(client: TestClient) -> None:
    """[Origin: AI-modified] FR-01, FR-07, AC-01-01:
    Modified from AI draft to check a separate control title ('Save button') alongside
    the trimmed apostrophe title (\"O'Brien\") and verify status=='OPEN' and UTC created_at.
    """
    control_resp = client.post("/issues", json={"title": "Save button"})
    assert control_resp.status_code == 201
    control_id = control_resp.json()["id"]
    assert client.get(f"/issues/{control_id}").json()["title"] == "Save button"

    expected_title = "O'Brien"
    create_resp = client.post("/issues", json={"title": f"  {expected_title}  "})
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["title"] == expected_title

    issue_id = created["id"]
    get_resp = client.get(f"/issues/{issue_id}")
    assert get_resp.status_code == 200
    fetched = get_resp.json()

    assert fetched["id"] == issue_id
    assert fetched["title"] == expected_title
    assert fetched["description"] == ""
    assert fetched["status"] == "OPEN"
    assert fetched["priority"] == "medium"
    assert fetched["assignee_id"] is None
    assert fetched["created_at"].endswith("Z")


def test_patch_issue_is_atomic_on_unknown_assignee(client: TestClient) -> None:
    """[Origin: AI-accepted] FR-03, FR-05, FR-07, AC-03-02, AC-07-02:
    Mixed PATCH with priority='high' and unknown assignee_id=999 returns 422
    and re-reading GET /issues/{id} confirms priority remains 'medium' and assignee_id remains 1.
    """
    create_resp = client.post(
        "/issues",
        json={
            "title": "Atomicity check issue",
            "description": "Original description",
            "priority": "medium",
            "assignee_id": 1,
        },
    )
    assert create_resp.status_code == 201
    issue_id = create_resp.json()["id"]

    before_resp = client.get(f"/issues/{issue_id}")
    assert before_resp.status_code == 200
    before = before_resp.json()
    assert before["priority"] == "medium"
    assert before["assignee_id"] == 1

    patch_resp = client.patch(
        f"/issues/{issue_id}",
        json={"priority": "high", "assignee_id": 999},
    )
    assert patch_resp.status_code == 422

    after_resp = client.get(f"/issues/{issue_id}")
    assert after_resp.status_code == 200
    after = after_resp.json()

    assert after["priority"] == "medium"
    assert after["assignee_id"] == 1
    assert after["title"] == "Atomicity check issue"
    assert after["description"] == "Original description"
    assert after == before


def test_create_issue_with_explicit_null_assignee(client: TestClient) -> None:
    """[Origin: AI-accepted] FR-01, FR-05, AC-01-01:
    Explicit assignee_id=None on POST /issues creates an unassigned issue.
    """
    create_resp = client.post(
        "/issues",
        json={
            "title": "Unassigned task",
            "description": "Created without assignee",
            "priority": "low",
            "assignee_id": None,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert isinstance(created["id"], int) and created["id"] >= 1
    assert created["assignee_id"] is None

    issue_id = created["id"]
    get_resp = client.get(f"/issues/{issue_id}")
    assert get_resp.status_code == 200
    fetched = get_resp.json()

    assert fetched["id"] == issue_id
    assert fetched["title"] == "Unassigned task"
    assert fetched["description"] == "Created without assignee"
    assert fetched["priority"] == "low"
    assert fetched["assignee_id"] is None


def test_invalid_issue_id_path_returns_422_for_issue_and_comments_endpoints(
    client: TestClient,
) -> None:
    """[Origin: AI-accepted] FR-02, FR-06, AC-02-03:
    Invalid path parameter id (0, -1, 'abc') returns 422 across issue and comment routes.
    """
    create_resp = client.post("/issues", json={"title": "Valid baseline issue"})
    assert create_resp.status_code == 201
    valid_id = create_resp.json()["id"]

    for invalid_id in (0, -1, "abc"):
        assert client.get(f"/issues/{invalid_id}").status_code == 422
        assert (
            client.post(
                f"/issues/{invalid_id}/comments",
                json={"author_id": 1, "body": "Valid comment payload"},
            ).status_code
            == 422
        )
        assert client.get(f"/issues/{invalid_id}/comments").status_code == 422

    valid_issue_resp = client.get(f"/issues/{valid_id}")
    assert valid_issue_resp.status_code == 200
    assert valid_issue_resp.json()["title"] == "Valid baseline issue"
    assert client.get(f"/issues/{valid_id}/comments").json() == []


def test_create_comment_variant_a_validation_order_for_missing_issue(
    client: TestClient,
) -> None:
    """[Origin: AI-accepted] FR-06, AC-06-02:
    Variant A check order on POST /issues/9999/comments:
    author_id=99 -> 404 (step 2 before step 4); author_id=0 -> 422 (step 1).
    """
    missing_issue_resp = client.post(
        "/issues/9999/comments",
        json={"author_id": 99, "body": "Valid schema, unknown user"},
    )
    assert missing_issue_resp.status_code == 404

    invalid_schema_resp = client.post(
        "/issues/9999/comments",
        json={"author_id": 0, "body": "Invalid author_id by schema"},
    )
    assert invalid_schema_resp.status_code == 422

    assert client.get("/issues/9999").status_code == 404
    assert client.get("/issues/9999/comments").status_code == 404


def test_create_comment_min_length_after_strip_and_apostrophe_body(
    client: TestClient,
) -> None:
    """[Origin: AI-accepted] FR-06, AC-06-01, AC-06-02:
    Minimum 1-char trimmed body ('!') and straight apostrophe body (\"O'Brien's fix\")
    are preserved verbatim and ordered by creation.
    """
    issue_resp = client.post("/issues", json={"title": "Comment boundary issue"})
    assert issue_resp.status_code == 201
    issue_id = issue_resp.json()["id"]

    first_resp = client.post(
        f"/issues/{issue_id}/comments",
        json={"author_id": 1, "body": "  !  "},
    )
    assert first_resp.status_code == 201
    first = first_resp.json()
    assert first["body"] == "!"

    second_resp = client.post(
        f"/issues/{issue_id}/comments",
        json={"author_id": 2, "body": "O'Brien's fix"},
    )
    assert second_resp.status_code == 201
    second = second_resp.json()
    assert second["body"] == "O'Brien's fix"

    get_comments_resp = client.get(f"/issues/{issue_id}/comments")
    assert get_comments_resp.status_code == 200
    comments = get_comments_resp.json()

    assert len(comments) == 2
    assert comments[0]["id"] == first["id"] and comments[0]["body"] == "!"
    assert comments[1]["id"] == second["id"] and comments[1]["body"] == "O'Brien's fix"
    assert comments[0]["id"] < comments[1]["id"]
