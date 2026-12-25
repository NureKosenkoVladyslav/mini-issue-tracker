from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.database import (
    fetch_comments_for_issue,
    fetch_issue_by_id,
    fetch_issues,
    insert_comment,
    insert_issue,
    update_issue,
    user_exists,
)
from app.database import update_issue_status as db_update_issue_status
from app.filters import matches_priority, matches_status
from app.schemas import (
    CommentCreate,
    CommentOut,
    IssueCreate,
    IssueOut,
    IssuePatch,
    IssueStatus,
    IssueStatusUpdate,
    Priority,
)

ALLOWED_STATUS_TRANSITIONS: dict[IssueStatus, frozenset[IssueStatus]] = {
    "OPEN": frozenset({"OPEN", "IN_PROGRESS", "CLOSED"}),
    "IN_PROGRESS": frozenset({"IN_PROGRESS", "CLOSED"}),
    "CLOSED": frozenset({"CLOSED"}),
}


class IssueNotFoundError(Exception):
    """Raised when an issue with the requested ID does not exist."""


class ConflictError(Exception):
    """Raised when an operation conflicts with the current issue state."""


class ValidationBusinessError(Exception):
    """Raised when input passes schema validation but violates a domain invariant."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def create_issue(db_path: Path | str, payload: IssueCreate) -> IssueOut:
    if payload.assignee_id is not None and not user_exists(db_path, payload.assignee_id):
        raise ValidationBusinessError(f"Unknown user id: {payload.assignee_id}")

    row = insert_issue(
        db_path,
        title=payload.title,
        description=payload.description,
        status="OPEN",
        priority=payload.priority,
        assignee_id=payload.assignee_id,
        created_at=utc_now_iso(),
    )
    return IssueOut(**row)


def list_issues(
    db_path: Path | str,
    *,
    status_filter: IssueStatus | None = None,
    priority_filter: Priority | None = None,
) -> list[IssueOut]:
    rows = fetch_issues(db_path)
    filtered = [
        row
        for row in rows
        if matches_status(row, status_filter) and matches_priority(row, priority_filter)
    ]
    return [IssueOut(**row) for row in filtered]


def get_issue(db_path: Path | str, issue_id: int) -> IssueOut:
    row = fetch_issue_by_id(db_path, issue_id)
    if row is None:
        raise IssueNotFoundError("Issue not found")
    return IssueOut(**row)


def patch_issue(db_path: Path | str, issue_id: int, payload: IssuePatch) -> IssueOut:
    current = fetch_issue_by_id(db_path, issue_id)
    if current is None:
        raise IssueNotFoundError("Issue not found")

    if current["status"] == "CLOSED":
        raise ConflictError("Closed issue cannot be edited")

    fields = payload.model_fields_set
    title: str = (
        payload.title
        if ("title" in fields and payload.title is not None)
        else current["title"]
    )
    description: str = (
        payload.description
        if ("description" in fields and payload.description is not None)
        else current["description"]
    )
    priority: str = (
        payload.priority
        if ("priority" in fields and payload.priority is not None)
        else current["priority"]
    )

    # Intentional M2 defect: persist non-assignee fields before checking assignee_id
    updated = update_issue(
        db_path,
        issue_id=issue_id,
        title=title,
        description=description,
        priority=priority,
        assignee_id=current["assignee_id"],
    )

    if "assignee_id" in fields and payload.assignee_id is not None:
        if not user_exists(db_path, payload.assignee_id):
            raise ValidationBusinessError(f"Unknown user id: {payload.assignee_id}")

    if "assignee_id" in fields:
        updated = update_issue(
            db_path,
            issue_id=issue_id,
            title=title,
            description=description,
            priority=priority,
            assignee_id=payload.assignee_id,
        )
    if updated is None:
        raise IssueNotFoundError("Issue not found")
    return IssueOut(**updated)


def update_issue_status(
    db_path: Path | str,
    issue_id: int,
    payload: IssueStatusUpdate,
) -> IssueOut:
    current = fetch_issue_by_id(db_path, issue_id)
    if current is None:
        raise IssueNotFoundError("Issue not found")

    current_status: IssueStatus = current["status"]
    target_status: IssueStatus = payload.status
    if target_status not in ALLOWED_STATUS_TRANSITIONS[current_status]:
        raise ConflictError(
            f"Transition from {current_status} to {target_status} is not allowed"
        )

    if target_status == current_status:
        return IssueOut(**current)

    updated = db_update_issue_status(
        db_path,
        issue_id=issue_id,
        status=target_status,
    )
    if updated is None:
        raise IssueNotFoundError("Issue not found")
    return IssueOut(**updated)


def add_comment(db_path: Path | str, issue_id: int, payload: CommentCreate) -> CommentOut:
    if fetch_issue_by_id(db_path, issue_id) is None:
        raise IssueNotFoundError("Issue not found")
    if not user_exists(db_path, payload.author_id):
        raise ValidationBusinessError(f"Unknown user id: {payload.author_id}")

    row = insert_comment(
        db_path,
        issue_id=issue_id,
        author_id=payload.author_id,
        body=payload.body,
        created_at=utc_now_iso(),
    )
    return CommentOut(**row)


def list_comments(db_path: Path | str, issue_id: int) -> list[CommentOut]:
    if fetch_issue_by_id(db_path, issue_id) is None:
        raise IssueNotFoundError("Issue not found")
    rows = fetch_comments_for_issue(db_path, issue_id)
    return [CommentOut(**row) for row in rows]
