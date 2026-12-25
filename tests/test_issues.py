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


def test_patch_issue_partial_update_and_missing_404(client: TestClient) -> None:
    """T07 / AC-03-01 / AC-03-03: partial PATCH updates only provided fields; missing is 404."""
    created = client.post(
        "/issues",
        json={
            "title": "Old title",
            "description": "Details",
            "priority": "medium",
            "assignee_id": 1,
        },
    ).json()
    issue_id = created["id"]

    prio_resp = client.patch(f"/issues/{issue_id}", json={"priority": "high"})
    assert prio_resp.status_code == 200
    prio_data = prio_resp.json()
    assert prio_data["priority"] == "high"
    assert prio_data["title"] == "Old title"
    assert prio_data["description"] == "Details"
    assert prio_data["assignee_id"] == 1
    assert prio_data["status"] == "OPEN"
    assert prio_data["created_at"] == created["created_at"]

    title_resp = client.patch(f"/issues/{issue_id}", json={"title": "  New title  "})
    assert title_resp.status_code == 200
    assert title_resp.json()["title"] == "New title"
    assert title_resp.json()["priority"] == "high"

    spaces_resp = client.patch(
        f"/issues/{issue_id}",
        json={"description": "  keep spaces  "},
    )
    assert spaces_resp.status_code == 200
    assert spaces_resp.json()["description"] == "  keep spaces  "

    clear_desc_resp = client.patch(f"/issues/{issue_id}", json={"description": ""})
    assert clear_desc_resp.status_code == 200
    assert clear_desc_resp.json()["description"] == ""

    in_progress = client.patch(
        f"/issues/{issue_id}/status",
        json={"status": "IN_PROGRESS"},
    )
    assert in_progress.status_code == 200
    edit_in_progress = client.patch(
        f"/issues/{issue_id}",
        json={"priority": "low", "description": "d" * 2000},
    )
    assert edit_in_progress.status_code == 200
    assert edit_in_progress.json()["priority"] == "low"
    assert len(edit_in_progress.json()["description"]) == 2000

    missing = client.patch("/issues/9999", json={"title": "Missing issue"})
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Issue not found"}

    bad_id = client.patch("/issues/0", json={"title": "Invalid path id"})
    assert bad_id.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"description": None},
        {"priority": None},
        {"title": "  ab  "},
        {"title": "   "},
        {"title": "a" * 121},
        {"title": 123},
        {"description": "d" * 2001},
        {"description": 123},
        {"priority": "HIGH"},
        {"priority": "low", "title": "ab"},
        {"priority": "low", "description": None},
        {"priority": "low", "status": "CLOSED"},
        {"priority": "low", "assignee_id": 99},
        {"id": 10},
        {"created_at": "2026-12-25T00:00:00Z"},
        {"unknown": "field"},
    ],
)
def test_patch_issue_validation_errors_are_atomic(
    client: TestClient, payload: dict[str, object]
) -> None:
    """T07 / T14 / AC-03-02: invalid, empty {}, extra, status-in-PATCH, or mixed PATCH returns 422 atomically."""
    created = client.post(
        "/issues",
        json={
            "title": "Original title",
            "description": "Original description",
            "priority": "medium",
            "assignee_id": 1,
        },
    ).json()
    issue_id = created["id"]

    resp = client.patch(f"/issues/{issue_id}", json=payload)
    assert resp.status_code == 422
    assert client.get(f"/issues/{issue_id}").json() == created


def test_patch_issue_assign_and_unassign_user(client: TestClient) -> None:
    """T08 / AC-05-01: PATCH assigns user 1/2 and unassigns with null without touching other fields."""
    created = client.post(
        "/issues",
        json={"title": "Assignable issue", "description": "Keep me", "priority": "high"},
    ).json()
    issue_id = created["id"]
    assert created["assignee_id"] is None

    assign_2 = client.patch(f"/issues/{issue_id}", json={"assignee_id": 2})
    assert assign_2.status_code == 200
    assert assign_2.json()["assignee_id"] == 2
    assert assign_2.json()["title"] == "Assignable issue"
    assert assign_2.json()["description"] == "Keep me"
    assert assign_2.json()["priority"] == "high"

    unassign = client.patch(f"/issues/{issue_id}", json={"assignee_id": None})
    assert unassign.status_code == 200
    assert unassign.json()["assignee_id"] is None
    assert unassign.json()["title"] == "Assignable issue"
    assert unassign.json()["description"] == "Keep me"
    assert unassign.json()["priority"] == "high"


@pytest.mark.parametrize("bad_assignee", [0, -1, "1", True, False, 3, 99])
def test_patch_issue_rejects_invalid_or_unknown_assignee(
    client: TestClient, bad_assignee: object
) -> None:
    """T08 / AC-05-02: bad type/range or unknown positive assignee_id rejected with 422."""
    created = client.post(
        "/issues",
        json={"title": "Keep assignee", "assignee_id": 1},
    ).json()
    issue_id = created["id"]

    resp = client.patch(f"/issues/{issue_id}", json={"assignee_id": bad_assignee})
    assert resp.status_code == 422
    assert client.get(f"/issues/{issue_id}").json() == created


def test_patch_issue_assignee_check_order_on_missing_issue(client: TestClient) -> None:
    """T08 / AC-05-02: schema failure (step 1) gives 422, unknown user on missing issue (step 2) gives 404."""
    assert client.patch("/issues/9999", json={"assignee_id": 0}).status_code == 422
    assert client.patch("/issues/9999", json={"assignee_id": 3}).status_code == 404


@pytest.mark.parametrize(
    ("start_status", "target_status", "expected_code"),
    [
        ("OPEN", "OPEN", 200),
        ("OPEN", "IN_PROGRESS", 200),
        ("OPEN", "CLOSED", 200),
        ("IN_PROGRESS", "OPEN", 409),
        ("IN_PROGRESS", "IN_PROGRESS", 200),
        ("IN_PROGRESS", "CLOSED", 200),
        ("CLOSED", "OPEN", 409),
        ("CLOSED", "IN_PROGRESS", 409),
        ("CLOSED", "CLOSED", 200),
    ],
)
def test_status_transition_matrix_3x3(
    client: TestClient,
    start_status: str,
    target_status: str,
    expected_code: int,
) -> None:
    """T09 / T10 / AC-04-01 / AC-04-02: full 3x3 matrix incl. idempotent diagonals (200) and CLOSED->OPEN (409)."""
    issue = client.post("/issues", json={"title": "Lifecycle issue"}).json()
    issue_id = issue["id"]

    if start_status != "OPEN":
        setup_resp = client.patch(
            f"/issues/{issue_id}/status",
            json={"status": start_status},
        )
        assert setup_resp.status_code == 200
        before = setup_resp.json()
    else:
        before = issue

    resp = client.patch(f"/issues/{issue_id}/status", json={"status": target_status})
    assert resp.status_code == expected_code

    after = client.get(f"/issues/{issue_id}").json()
    if expected_code == 200:
        assert resp.json()["status"] == target_status
        assert after["status"] == target_status
        if start_status == target_status:
            assert after == before
    else:
        assert "detail" in resp.json()
        assert after == before


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "closed"},
        {"status": "REOPENED"},
        {"status": None},
        {},
        {"status": "CLOSED", "priority": "high"},
    ],
)
def test_status_update_invalid_payload_and_missing_issue(
    client: TestClient, payload: dict[str, object]
) -> None:
    """T09 / AC-04-03: invalid status/extra fields return 422; valid status on missing issue returns 404."""
    issue = client.post("/issues", json={"title": "Status validation"}).json()
    issue_id = issue["id"]

    resp = client.patch(f"/issues/{issue_id}/status", json=payload)
    assert resp.status_code == 422
    assert client.get(f"/issues/{issue_id}").json() == issue

    missing = client.patch("/issues/9999/status", json={"status": "CLOSED"})
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Issue not found"}

    assert client.patch("/issues/9999/status", json={"status": "closed"}).status_code == 422
    assert client.patch("/issues/0/status", json={"status": "CLOSED"}).status_code == 422


def test_closed_issue_edit_restrictions_and_check_order(client: TestClient) -> None:
    """T07 / T08 / AC-03-03 / AC-05-02: CLOSED issue returns 409 for valid PATCH and 422 for schema errors."""
    issue = client.post(
        "/issues",
        json={
            "title": "Closed issue",
            "description": "Frozen",
            "priority": "medium",
            "assignee_id": 1,
        },
    ).json()
    issue_id = issue["id"]
    closed = client.patch(f"/issues/{issue_id}/status", json={"status": "CLOSED"})
    assert closed.status_code == 200
    snapshot = closed.json()

    for valid_schema_payload in [
        {"title": "Updated title"},
        {"description": "Updated description"},
        {"priority": "high"},
        {"assignee_id": 2},
        {"assignee_id": None},
        {"assignee_id": 3},
    ]:
        resp = client.patch(f"/issues/{issue_id}", json=valid_schema_payload)
        assert resp.status_code == 409
        assert resp.json() == {"detail": "Closed issue cannot be edited"}
        assert client.get(f"/issues/{issue_id}").json() == snapshot

    for invalid_schema_payload in [
        {},
        {"title": "ab"},
        {"description": None},
        {"assignee_id": 0},
        {"status": "OPEN"},
    ]:
        resp = client.patch(f"/issues/{issue_id}", json=invalid_schema_payload)
        assert resp.status_code == 422
        assert client.get(f"/issues/{issue_id}").json() == snapshot


def test_rejected_requests_preserve_data_integrity(client: TestClient) -> None:
    """T14 / AC-07-02: series of 422/409/404 requests leaves issue, list, and comments intact."""
    created = client.post(
        "/issues",
        json={
            "title": "Integrity target",
            "description": "Stable description",
            "priority": "medium",
            "assignee_id": 1,
        },
    ).json()
    issue_id = created["id"]
    assert (
        client.patch(f"/issues/{issue_id}/status", json={"status": "IN_PROGRESS"}).status_code
        == 200
    )
    assert (
        client.post(
            f"/issues/{issue_id}/comments",
            json={"author_id": 1, "body": "Initial note"},
        ).status_code
        == 201
    )

    issue_before = client.get(f"/issues/{issue_id}").json()
    list_before = client.get("/issues").json()
    comments_before = client.get(f"/issues/{issue_id}/comments").json()

    assert (
        client.patch(f"/issues/{issue_id}", json={"priority": "high", "title": "ab"}).status_code
        == 422
    )
    assert (
        client.patch(
            f"/issues/{issue_id}",
            json={"priority": "high", "assignee_id": 99},
        ).status_code
        == 422
    )
    assert (
        client.patch(f"/issues/{issue_id}/status", json={"status": "OPEN"}).status_code == 409
    )
    assert client.patch("/issues/9999", json={"priority": "low"}).status_code == 404
    assert client.patch("/issues/9999/status", json={"status": "CLOSED"}).status_code == 404

    assert client.get(f"/issues/{issue_id}").json() == issue_before
    assert client.get("/issues").json() == list_before
    assert client.get(f"/issues/{issue_id}/comments").json() == comments_before


def test_list_issues_status_and_priority_filters_and_intersection(
    client: TestClient,
) -> None:
    """T04 / T05 / T06 / AC-02-02: single status, single priority, combined AND, and empty []."""
    i1 = client.post("/issues", json={"title": "Open high 1", "priority": "high"}).json()
    i2 = client.post("/issues", json={"title": "Open low", "priority": "low"}).json()
    i3 = client.post("/issues", json={"title": "In progress high", "priority": "high"}).json()
    i4 = client.post("/issues", json={"title": "Closed medium", "priority": "medium"}).json()
    i5 = client.post("/issues", json={"title": "Open high 2", "priority": "high"}).json()

    assert (
        client.patch(f"/issues/{i3['id']}/status", json={"status": "IN_PROGRESS"}).status_code
        == 200
    )
    assert (
        client.patch(f"/issues/{i4['id']}/status", json={"status": "CLOSED"}).status_code == 200
    )

    # T04: status filter alone & zero matches
    open_resp = client.get("/issues", params={"status": "OPEN"})
    assert open_resp.status_code == 200
    assert [i["id"] for i in open_resp.json()] == [i1["id"], i2["id"], i5["id"]]

    closed_resp = client.get("/issues", params={"status": "CLOSED"})
    assert closed_resp.status_code == 200
    assert [i["id"] for i in closed_resp.json()] == [i4["id"]]

    no_match = client.get("/issues", params={"status": "CLOSED", "priority": "high"})
    assert no_match.status_code == 200
    assert no_match.json() == []

    # T05: priority filter alone
    high_resp = client.get("/issues", params={"priority": "high"})
    assert high_resp.status_code == 200
    assert [i["id"] for i in high_resp.json()] == [i1["id"], i3["id"], i5["id"]]

    # T06: combined AND filter returns strictly the intersection in creation order
    combined = client.get("/issues", params={"status": "OPEN", "priority": "high"})
    assert combined.status_code == 200
    assert [i["id"] for i in combined.json()] == [i1["id"], i5["id"]]


@pytest.mark.parametrize(
    "query_string",
    [
        "status=open",
        "status=UNKNOWN",
        "status=",
        "priority=HIGH",
        "priority=urgent",
        "priority=",
        "status=OPEN&priority=urgent",
        "status=bad&priority=high",
    ],
)
def test_list_issues_rejects_invalid_filter_values(
    client: TestClient, query_string: str
) -> None:
    """T05 / AC-02-03: unknown, wrong-case, or empty query filters return 422."""
    resp = client.get(f"/issues?{query_string}")
    assert resp.status_code == 422
