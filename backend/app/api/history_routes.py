"""Apply a project history entry from the work screen."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.services.history_service import Change, HistoryService

router = APIRouter(prefix="/api/v1")


class ApplyHistory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: list[Change] = Field(min_length=1, max_length=5000)


@router.post("/projects/{project_id}/history/apply")
def apply_history(project_id: str, body: ApplyHistory, c: Annotated[Container, Depends(get_container)]) -> dict[str, bool]:
    HistoryService(c.lines).apply(project_id, body.changes)
    return {"ok": True}
