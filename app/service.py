from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.database import (
    fetch_comments_for_issue,
    fetch_issue_by_id,
    fetch_issues,
    insert_comment,
    insert_issue,
    user_exists,
)
from app.schemas import CommentCreate, CommentOut, IssueCreate, IssueOut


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


def list_issues(db_path: Path | str) -> list[IssueOut]:
    rows = fetch_issues(db_path)
    return [IssueOut(**row) for row in rows]


def get_issue(db_path: Path | str, issue_id: int) -> IssueOut:
    row = fetch_issue_by_id(db_path, issue_id)
    if row is None:
        raise IssueNotFoundError("Issue not found")
    return IssueOut(**row)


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
