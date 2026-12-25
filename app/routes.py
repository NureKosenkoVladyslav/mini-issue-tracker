from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from app.database import fetch_users
from app.schemas import HealthOut, UserOut


def build_router(db_path: Path) -> APIRouter:
    router = APIRouter()

    @router.get("/health", response_model=HealthOut)
    def health() -> HealthOut:
        return HealthOut(status="ok")

    @router.get("/users", response_model=list[UserOut])
    def list_users() -> list[UserOut]:
        return [UserOut(**u) for u in fetch_users(db_path)]

    return router
