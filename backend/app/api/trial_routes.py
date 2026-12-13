"""Trial voices and dictionary try-reads (stage 5a K-1). The screens join in stage 5b."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.api import work_routes
from app.api.deps import Container, get_container
from app.domain.audio_io import audio_media_type
from app.services.trial_service import TrialRequest, TrialService

router = APIRouter(prefix="/api/v1")
App = Annotated[Container, Depends(get_container)]


def _service(c: Container) -> TrialService:
    return TrialService(c.db, c.paths, c.generation)


@router.post("/trials")
def create_trial(body: TrialRequest, c: App) -> dict[str, Any]:
    return _service(c).create(body)


@router.get("/trials")
def list_trials(
    c: App, kind: Literal["trial", "try_read"] | None = None, character_id: str | None = None,
    dictionary_id: str | None = None, limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> dict[str, Any]:
    service = _service(c)
    return {
        "trials": service.list(kind=kind, character_id=character_id, dictionary_id=dictionary_id, limit=limit),
        "jobs": service.jobs(),
    }


@router.get("/trials/{trial_id}/audio")
def trial_audio(trial_id: str, c: App) -> FileResponse:
    path = _service(c).audio_path(trial_id)
    return FileResponse(path, media_type=audio_media_type(path))


@router.delete("/trials/{trial_id}")
def delete_trial(trial_id: str, c: App) -> dict[str, Any]:
    _service(c).delete(trial_id)
    return {"id": trial_id}


@router.delete("/trials")
def delete_trials(
    c: App, kind: Literal["trial", "try_read"] | None = None, character_id: str | None = None,
    dictionary_id: str | None = None,
) -> dict[str, Any]:
    return {"deleted": _service(c).delete_all(kind=kind, character_id=character_id, dictionary_id=dictionary_id)}


@router.delete("/trials/jobs/{job_id}")
def dismiss_trial_job(job_id: str, c: App) -> dict[str, Any]:
    _service(c).dismiss_job(job_id)
    return {"job_id": job_id}


@router.post("/trials/open-folder")
def open_trials_folder(c: App) -> dict[str, Any]:
    folder = c.paths.trials_dir
    folder.mkdir(parents=True, exist_ok=True)
    work_routes._open_folder_in_explorer(folder)  # noqa: SLF001 - the shared helper (tests replace it)
    return {"path": str(folder)}
