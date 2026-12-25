from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

IssueStatus = Literal["OPEN", "IN_PROGRESS", "CLOSED"]
Priority = Literal["low", "medium", "high"]


class HealthOut(BaseModel):
    status: str


class UserOut(BaseModel):
    id: int
    name: str


class IssueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: StrictStr
    description: StrictStr = ""
    priority: Priority = "medium"
    assignee_id: StrictInt | None = Field(default=None, ge=1)

    @field_validator("title")
    @classmethod
    def validate_and_trim_title(cls, value: str) -> str:
        trimmed = value.strip()
        if not (3 <= len(trimmed) <= 120):
            raise ValueError("title must be between 3 and 120 characters after trimming")
        return trimmed

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if len(value) > 2000:
            raise ValueError("description must be at most 2000 characters")
        return value


class IssueOut(BaseModel):
    id: int
    title: str
    description: str
    status: IssueStatus
    priority: Priority
    assignee_id: int | None
    created_at: str


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author_id: StrictInt = Field(..., ge=1)
    body: StrictStr

    @field_validator("body")
    @classmethod
    def validate_and_trim_body(cls, value: str) -> str:
        if len(value) > 1000:
            raise ValueError("comment body must be at most 1000 characters")
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("comment body must not be empty")
        return trimmed


class CommentOut(BaseModel):
    id: int
    issue_id: int
    author_id: int
    body: str
    created_at: str
