from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Path as FastAPIPath, status

from app.database import fetch_users
from app.schemas import HealthOut, IssueCreate, IssueOut, UserOut
from app.service import (
    IssueNotFoundError,
    ValidationBusinessError,
    create_issue,
    get_issue,
    list_issues,
)


def build_router(db_path: Path) -> APIRouter:
    router = APIRouter()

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
    def list_issues_endpoint() -> list[IssueOut]:
        return list_issues(db_path)

    @router.get("/issues/{issue_id}", response_model=IssueOut)
    def get_issue_endpoint(
        issue_id: int = FastAPIPath(..., ge=1),
    ) -> IssueOut:
        try:
            return get_issue(db_path, issue_id)
        except IssueNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    return router
