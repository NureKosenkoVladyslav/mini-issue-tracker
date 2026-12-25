from __future__ import annotations

from copy import deepcopy

from app.filters import matches_priority, matches_status

SAMPLE_ISSUE = {
    "id": 1,
    "title": "Sample issue",
    "description": "",
    "status": "OPEN",
    "priority": "high",
    "assignee_id": None,
    "created_at": "2026-12-25T10:00:00Z",
}


def test_matches_status_none_returns_true() -> None:
    assert matches_status(SAMPLE_ISSUE, None) is True


def test_matches_status_exact_match_returns_true() -> None:
    assert matches_status(SAMPLE_ISSUE, "OPEN") is True


def test_matches_status_different_value_returns_false() -> None:
    assert matches_status(SAMPLE_ISSUE, "CLOSED") is False


def test_matches_status_case_sensitive() -> None:
    assert matches_status(SAMPLE_ISSUE, "open") is False


def test_matches_status_does_not_mutate_issue() -> None:
    issue_copy = deepcopy(SAMPLE_ISSUE)
    matches_status(issue_copy, "OPEN")
    assert issue_copy == SAMPLE_ISSUE


def test_matches_priority_none_returns_true() -> None:
    assert matches_priority(SAMPLE_ISSUE, None) is True


def test_matches_priority_exact_match_returns_true() -> None:
    assert matches_priority(SAMPLE_ISSUE, "high") is True


def test_matches_priority_different_value_returns_false() -> None:
    assert matches_priority(SAMPLE_ISSUE, "low") is False


def test_matches_priority_case_sensitive() -> None:
    assert matches_priority(SAMPLE_ISSUE, "HIGH") is False


def test_matches_priority_does_not_mutate_issue() -> None:
    issue_copy = deepcopy(SAMPLE_ISSUE)
    matches_priority(issue_copy, "high")
    assert issue_copy == SAMPLE_ISSUE
