from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi import Path as FastAPIPath

from app.database import fetch_users
from app.schemas import (
    CommentCreate,
    CommentOut,
    HealthOut,
    IssueCreate,
    IssueOut,
    IssuePatch,
    IssueStatus,
    IssueStatusUpdate,
    Priority,
    UserOut,
)
from app.service import (
    ConflictError,
    IssueNotFoundError,
    ValidationBusinessError,
    add_comment,
    create_issue,
    get_issue,
    list_comments,
    list_issues,
    patch_issue,
    update_issue_status,
)
from app.triage import TriageConfig, TriageResponse, triage_issue


def build_router(db_path: Path, triage_config: TriageConfig | None = None) -> APIRouter:
    router = APIRouter()
    resolved_triage = triage_config if triage_config is not None else TriageConfig()

    @router.get("/health", response_model=HealthOut)
    def health() -> HealthOut:
        return HealthOut(status="ok")

    @router.get("/users", response_model=list[UserOut])
    def list_users_endpoint() -> list[UserOut]:
        return [UserOut(**u) for u in fetch_users(db_path)]

    @router.post("/issues", response_model=IssueOut, status_code=status.HTTP_201_CREATED)
    def create_issue_endpoint(payload: IssueCreate) -> IssueOut:
        try:
            return create_issue(db_path, payload)
        except ValidationBusinessError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.get("/issues", response_model=list[IssueOut])
    def list_issues_endpoint(
        issue_status: IssueStatus | None = Query(default=None, alias="status"),
        priority: Priority | None = Query(default=None),
    ) -> list[IssueOut]:
        return list_issues(
            db_path,
            status_filter=issue_status,
            priority_filter=priority,
        )

    @router.get("/issues/{id}", response_model=IssueOut)
    def get_issue_endpoint(
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> IssueOut:
        try:
            return get_issue(db_path, issue_id)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    @router.patch("/issues/{id}", response_model=IssueOut)
    def patch_issue_endpoint(
        payload: IssuePatch,
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> IssueOut:
        try:
            return patch_issue(db_path, issue_id, payload)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc
        except ValidationBusinessError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.patch("/issues/{id}/status", response_model=IssueOut)
    def update_issue_status_endpoint(
        payload: IssueStatusUpdate,
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> IssueOut:
        try:
            return update_issue_status(db_path, issue_id, payload)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @router.post(
        "/issues/{id}/comments",
        response_model=CommentOut,
        status_code=status.HTTP_201_CREATED,
    )
    def add_comment_endpoint(
        payload: CommentCreate,
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> CommentOut:
        try:
            return add_comment(db_path, issue_id, payload)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ValidationBusinessError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.get("/issues/{id}/comments", response_model=list[CommentOut])
    def list_comments_endpoint(
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> list[CommentOut]:
        try:
            return list_comments(db_path, issue_id)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    @router.post("/issues/{id}/triage", response_model=TriageResponse)
    def triage_issue_endpoint(
        issue_id: int = FastAPIPath(..., alias="id", ge=1),
    ) -> TriageResponse:
        try:
            return triage_issue(db_path, issue_id, resolved_triage)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    return router
