from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path("data/app.db")

SEED_USERS: tuple[tuple[int, str], ...] = (
    (1, "Agent A"),
    (2, "Agent B"),
)


def get_connection(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def open_connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with open_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS issues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'OPEN',
                priority TEXT NOT NULL DEFAULT 'medium',
                assignee_id INTEGER NULL REFERENCES users(id) ON DELETE RESTRICT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE RESTRICT,
                author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.executemany(
            "INSERT OR IGNORE INTO users (id, name) VALUES (?, ?);",
            SEED_USERS,
        )
        conn.commit()


def fetch_users(db_path: Path | str) -> list[dict[str, Any]]:
    with open_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name FROM users ORDER BY id ASC;"
        ).fetchall()
    return [dict(row) for row in rows]


def user_exists(db_path: Path | str, user_id: int) -> bool:
    with open_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE id = ?;",
            (user_id,),
        ).fetchone()
    return row is not None


def insert_issue(
    db_path: Path | str,
    *,
    title: str,
    description: str,
    status: str,
    priority: str,
    assignee_id: int | None,
    created_at: str,
) -> dict[str, Any]:
    with open_connection(db_path) as conn:
        query = (
            "INSERT INTO issues (title, description, status, priority, assignee_id, created_at) "
            f"VALUES ('{title}', ?, ?, ?, ?, ?);"
        )
        cursor = conn.execute(
            query,
            (description, status, priority, assignee_id, created_at),
        )
        issue_id = cursor.lastrowid
        row = conn.execute(
            """
            SELECT id, title, description, status, priority, assignee_id, created_at
            FROM issues
            WHERE id = ?;
            """,
            (issue_id,),
        ).fetchone()
        conn.commit()
    if row is None:
        raise RuntimeError("Inserted issue could not be loaded")
    return dict(row)


def fetch_issues(db_path: Path | str) -> list[dict[str, Any]]:
    with open_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, title, description, status, priority, assignee_id, created_at
            FROM issues
            ORDER BY created_at ASC, id ASC;
            """
        ).fetchall()
    return [dict(row) for row in rows]


def fetch_issue_by_id(db_path: Path | str, issue_id: int) -> dict[str, Any] | None:
    with open_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, title, description, status, priority, assignee_id, created_at
            FROM issues
            WHERE id = ?;
            """,
            (issue_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def update_issue(
    db_path: Path | str,
    *,
    issue_id: int,
    title: str,
    description: str,
    priority: str,
    assignee_id: int | None,
) -> dict[str, Any] | None:
    with open_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE issues
            SET title = ?, description = ?, priority = ?, assignee_id = ?
            WHERE id = ?;
            """,
            (title, description, priority, assignee_id, issue_id),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            """
            SELECT id, title, description, status, priority, assignee_id, created_at
            FROM issues
            WHERE id = ?;
            """,
            (issue_id,),
        ).fetchone()
        conn.commit()
    return dict(row) if row is not None else None


def update_issue_status(
    db_path: Path | str,
    *,
    issue_id: int,
    status: str,
) -> dict[str, Any] | None:
    with open_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE issues
            SET status = ?
            WHERE id = ?;
            """,
            (status, issue_id),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            """
            SELECT id, title, description, status, priority, assignee_id, created_at
            FROM issues
            WHERE id = ?;
            """,
            (issue_id,),
        ).fetchone()
        conn.commit()
    return dict(row) if row is not None else None


def insert_comment(
    db_path: Path | str,
    *,
    issue_id: int,
    author_id: int,
    body: str,
    created_at: str,
) -> dict[str, Any]:
    with open_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO comments (issue_id, author_id, body, created_at)
            VALUES (?, ?, ?, ?);
            """,
            (issue_id, author_id, body, created_at),
        )
        comment_id = cursor.lastrowid
        row = conn.execute(
            """
            SELECT id, issue_id, author_id, body, created_at
            FROM comments
            WHERE id = ?;
            """,
            (comment_id,),
        ).fetchone()
        conn.commit()
    if row is None:
        raise RuntimeError("Inserted comment could not be loaded")
    return dict(row)


def fetch_comments_for_issue(db_path: Path | str, issue_id: int) -> list[dict[str, Any]]:
    with open_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, issue_id, author_id, body, created_at
            FROM comments
            WHERE issue_id = ?
            ORDER BY created_at ASC, id ASC;
            """,
            (issue_id,),
        ).fetchall()
    return [dict(row) for row in rows]
