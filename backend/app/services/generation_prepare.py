"""Resolve the voice, fingerprint and stable seed shared by local and batch tasks."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.errors import AppError
from app.domain.fingerprint import combine, fingerprint_parts
from app.domain.seeds import job_base_seed
from app.domain.task import build_task
from app.domain.voice import VoicePlan, resolve_voice, sampling_fields
from app.services import generation_preview, repo
from app.services.line_service import model_fingerprint
from app.services.trial_service import TrialContext


@dataclass(frozen=True)
class Prepared[Context: (repo.LineContext, TrialContext)]:
    ctx: Context
    plan: VoicePlan
    fields: dict[str, Any]
    parts: dict[str, str]
    fingerprint: str
    base_seed: int

    def task(
        self, job: dict[str, Any], data_dir: Path, model_kind: str, *, first_index: int,
        count: int, out_names: list[str] | None = None,
    ) -> dict[str, Any]:
        ctx = self.ctx
        if isinstance(ctx, TrialContext):
            line_id, project_id = job["id"], ctx.request.get("project_id") or ""
        else:
            line_id, project_id = ctx.line["id"], ctx.project["id"]
        task = build_task(
            line_id=line_id, project_id=project_id, fields=self.fields, plan=self.plan, data_dir=data_dir,
            fingerprint=self.fingerprint, fingerprint_parts=self.parts, model_kind=model_kind,
            base_seed=self.base_seed, first_index=first_index, count=count, out_names=out_names, job_id=job["id"],
        )
        if isinstance(ctx, TrialContext):
            task["trial"] = {"job_id": job["id"], "kind": job["kind"]}
        return task


def prepare[Context: (repo.LineContext, TrialContext)](
    ctx: Context, settings: dict[str, Any], options: dict[str, Any], fixed_seed: int | None,
) -> Prepared[Context]:
    line = ctx.line
    plan = resolve_voice(
        repo.line_input(line), ctx.character, model_kind=settings["model_kind"],
        use_lora=isinstance(ctx, TrialContext) or not options.get("no_lora"),
    )
    if plan.error:
        raise AppError(plan.error, params=plan.error_params)
    text = ctx.spoken.text
    if not text:
        raise AppError("empty_text")
    parts = fingerprint_parts(text, plan, model=model_fingerprint(settings), source_text=ctx.spoken.source)
    if isinstance(ctx, repo.LineContext) and options.get("conditions_digest") and (
        not generation_preview.assets_available(plan)
        or options["conditions_digest"] != generation_preview.condition_digest(parts, line, fixed_seed, settings, options)
    ):
        raise AppError("preview_changed")

    base = options.get("resolved_base_seed")
    if base is None:
        trial = isinstance(ctx, TrialContext)
        seed = ctx.request.get("seed") if trial else line["seed"]
        base = job_base_seed(
            explicit=None if trial else options.get("base_seed"),
            line_seed=seed if seed is not None else fixed_seed,
            first_generation=trial or not ctx.has_takes,
        )
    return Prepared(ctx, plan, sampling_fields(plan, text), parts, combine(parts), base)
