from __future__ import annotations

from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str


class UserOut(BaseModel):
    id: int
    name: str
