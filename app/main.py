from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.database import DEFAULT_DB_PATH, init_db
from app.routes import build_router
from app.triage import TriageConfig, build_triage_config_from_env


def create_app(
    db_path: Path | str | None = None,
    triage_config: TriageConfig | None = None,
) -> FastAPI:
    resolved_db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    resolved_triage = (
        triage_config if triage_config is not None else build_triage_config_from_env()
    )
    if db_path is not None:
        init_db(resolved_db_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        init_db(resolved_db_path)
        yield

    application = FastAPI(
        title="Mini Issue Tracker",
        version="0.4.0",
        lifespan=lifespan,
    )
    application.include_router(build_router(resolved_db_path, triage_config=resolved_triage))
    return application


app = create_app()
