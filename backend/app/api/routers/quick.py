"""Quick (preset-free) synthesis, history, and promotion routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from app.api.deps import studio_ctx
from app.api.schemas import (
    QuickPromoteProjectRequest,
    QuickPromoteReferenceRequest,
    QuickSynthesizeRequest,
)
from app.services.quick_service import (
    promote_quick_to_project,
    promote_quick_to_reference,
    synthesize_quick,
)

router = APIRouter()


@router.post("/quick/synthesize", status_code=201)
def quick_synthesize_route(request: Request, body: QuickSynthesizeRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return synthesize_quick(
            repo=st.repo,
            queue=st.queue,
            paths=st.paths,
            text=body.text,
            caption=body.caption,
            preset_id=body.preset_id,
            base_model=body.base_model,
            model_precision=body.model_precision,
            duration_mode=body.duration_mode,
            speed=body.speed,
            target_seconds=body.target_seconds,
            apply_dictionary=body.apply_dictionary,
            seed=body.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/quick/history")
def list_quick_history_route(
    request: Request, limit: int = Query(default=30, ge=1, le=200)
) -> dict[str, Any]:
    st = studio_ctx(request)
    return {
        "quick_dir": str(st.paths.quick_dir),
        "items": st.repo.list_quick_generations(limit=limit),
    }


@router.post("/quick/{quick_id}/promote-to-project", status_code=201)
def promote_quick_to_project_route(
    request: Request, quick_id: str, body: QuickPromoteProjectRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return promote_quick_to_project(
            repo=st.repo,
            paths=st.paths,
            quick_id=quick_id,
            project_id=body.project_id,
            character_id=body.character_id,
            category=body.category,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quick/{quick_id}/promote-to-reference", status_code=201)
def promote_quick_to_reference_route(
    request: Request, quick_id: str, body: QuickPromoteReferenceRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return promote_quick_to_reference(
            repo=st.repo,
            paths=st.paths,
            quick_id=quick_id,
            character_id=body.character_id,
            apply_to_preset_id=body.apply_to_preset_id,
            new_character_slug=body.new_character_slug,
            new_character_name=body.new_character_name,
            notes=body.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
