from __future__ import annotations

from typing import Any


def matches_status(issue: dict[str, Any], value: str | None) -> bool:
    """Return True if issue matches status filter.

    Rules:
    - value is None -> do not filter (return True);
    - any other value -> exact equality with issue["status"];
    - pure function: do not mutate issue and do not access the database.
    """
    raise NotImplementedError("To be implemented in LR2 Step 4.2 experiment")


def matches_priority(issue: dict[str, Any], value: str | None) -> bool:
    """Return True if issue matches priority filter.

    Rules:
    - value is None -> do not filter (return True);
    - any other value -> exact equality with issue["priority"];
    - pure function: do not mutate issue and do not access the database.
    """
    raise NotImplementedError("To be implemented in LR2 Step 4.2 experiment")
