"""Thin HTTP client over GochamazeVox local REST API (/api/v1/*) for CLI and MCP."""
from __future__ import annotations

import os
import time
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8765"
START_SERVER_HINT = (
    "Start the local GochamazeVox server first with: "
    r".\scripts\start.ps1 -NoBrowser -Background"
)
TERMINAL_JOB_STATUSES = frozenset({"completed", "failed", "cancelled", "interrupted"})


class GochamazeVoxError(RuntimeError):
    """Structured error raised by the agent client."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "AGENT_ERROR",
        status_code: int | None = None,
        hint: str | None = None,
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.hint = hint
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
        }
        if self.status_code is not None:
            payload["status_code"] = self.status_code
        if self.hint:
            payload["hint"] = self.hint
        if self.details is not None:
            payload["details"] = self.details
        return payload


class ServerNotRunningError(GochamazeVoxError):
    """Raised when the local GochamazeVox server is unreachable."""

    def __init__(self, base_url: str, *, detail: str | None = None) -> None:
        msg = f"Cannot connect to GochamazeVox server at {base_url}."
        if detail:
            msg = f"{msg} ({detail})"
        super().__init__(
            msg,
            code="SERVER_NOT_RUNNING",
            hint=START_SERVER_HINT,
        )


class AgentApiError(GochamazeVoxError):
    """Raised when the REST API returns a 4xx/5xx error or validation fails."""


class AgentTimeoutError(GochamazeVoxError):
    """Raised when an API call or job wait times out."""

    def __init__(self, message: str, *, details: Any | None = None) -> None:
        super().__init__(message, code="TIMEOUT", details=details)


def _normalize_base_url(base_url: str | None) -> str:
    raw = (base_url or os.environ.get("GOCHAMAZEVOX_BASE_URL") or DEFAULT_BASE_URL).strip()
    return raw.rstrip("/")


class GochamazeVoxClient:
    """Synchronous thin wrapper over GochamazeVox local REST API (/api/v1/*)."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = _normalize_base_url(base_url)
        self.timeout = float(timeout)
        self._owns_client = client is None
        if client is not None:
            self._client = client
        else:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=transport,
            )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> GochamazeVoxClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | list[tuple[str, Any]] | None = None,
        json_body: Any | None = None,
        timeout: float | None = None,
    ) -> Any:
        api_path = path if path.startswith("/api/v1/") else f"/api/v1{path}"
        req_timeout = self.timeout if timeout is None else float(timeout)
        try:
            resp = self._client.request(
                method,
                api_path,
                params=params,
                json=json_body,
                timeout=req_timeout,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ServerNotRunningError(self.base_url, detail=str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise AgentTimeoutError(
                f"Request timed out ({method} {api_path}, timeout={req_timeout}s)."
            ) from exc
        except httpx.HTTPError as exc:
            raise GochamazeVoxError(
                f"HTTP client error ({method} {api_path}): {exc}",
                code="HTTP_ERROR",
            ) from exc

        if resp.status_code >= 400:
            detail: Any = resp.text
            try:
                body = resp.json()
                if isinstance(body, dict) and "detail" in body:
                    detail = body["detail"]
                else:
                    detail = body
            except Exception:
                pass
            raise AgentApiError(
                f"API request failed ({resp.status_code} {method} {api_path}): {detail}",
                code=f"HTTP_{resp.status_code}",
                status_code=resp.status_code,
                details=detail,
            )

        if not resp.content:
            return None
        return resp.json()

    # ------------------------------------------------------------------
    # Resolution helpers
    # ------------------------------------------------------------------
    def _resolve_character(
        self,
        *,
        character_slug: str | None = None,
        character_id: str | None = None,
        include_system: bool = True,
    ) -> dict[str, Any]:
        chars = self.list_characters(include_archived=False, include_system=include_system)
        if character_id:
            for c in chars:
                if c.get("id") == character_id:
                    return c
            raise AgentApiError(
                f"Character ID not found: {character_id}",
                code="CHARACTER_NOT_FOUND",
            )
        if character_slug:
            target = character_slug.strip()
            for c in chars:
                if c.get("slug") == target:
                    return c
            available = [c.get("slug") for c in chars if c.get("slug")]
            raise AgentApiError(
                f"Character slug not found: {target}",
                code="CHARACTER_NOT_FOUND",
                details={"available_slugs": available},
            )
        raise AgentApiError(
            "Either character_slug or character_id must be specified.",
            code="INVALID_ARGUMENT",
        )

    def _resolve_default_preset_id(self, character_slug: str) -> str:
        char = self._resolve_character(character_slug=character_slug, include_system=False)
        presets = char.get("presets") or []
        if not presets:
            raise AgentApiError(
                f"Character '{character_slug}' has no presets.",
                code="PRESET_NOT_FOUND",
            )
        for p in presets:
            if p.get("is_default"):
                return str(p["id"])
        return str(presets[0]["id"])

    def _resolve_character_ids(
        self,
        *,
        character_ids: list[str] | None = None,
        character_slugs: list[str] | None = None,
    ) -> list[str]:
        resolved: list[str] = list(character_ids or [])
        if character_slugs:
            chars = self.list_characters(include_archived=False, include_system=True)
            slug_map = {str(c["slug"]): str(c["id"]) for c in chars if c.get("slug")}
            missing = [s for s in character_slugs if s not in slug_map]
            if missing:
                raise AgentApiError(
                    f"Unknown character slug(s): {', '.join(missing)}",
                    code="CHARACTER_NOT_FOUND",
                    details={"missing_slugs": missing, "available_slugs": sorted(slug_map.keys())},
                )
            for s in character_slugs:
                cid = slug_map[s]
                if cid not in resolved:
                    resolved.append(cid)
        return resolved

    # ------------------------------------------------------------------
    # Core 13 agent operations
    # ------------------------------------------------------------------
    def health(self) -> dict[str, Any]:
        """1. Check local server health, app version, and TTS engine status."""
        return self._request("GET", "/system/health")

    def diagnostics(self, *, probe_worker: bool = False) -> dict[str, Any]:
        """2. Fetch environment diagnostics, known models, and official style emojis."""
        params = {"probe_worker": "true"} if probe_worker else None
        return self._request("GET", "/system/diagnostics", params=params)

    def list_characters(
        self,
        *,
        include_archived: bool = False,
        include_system: bool = False,
    ) -> list[dict[str, Any]]:
        """3. List registered characters with their presets."""
        params = {
            "include_archived": str(include_archived).lower(),
            "include_system": str(include_system).lower(),
        }
        return self._request("GET", "/characters", params=params)

    def quick_synthesize(
        self,
        *,
        text: str,
        caption: str | None = None,
        character_slug: str | None = None,
        preset_id: str | None = None,
        base_model: str | None = None,
        model_precision: str | None = None,
        duration_mode: str | None = None,
        speed: float = 1.0,
        target_seconds: float | None = None,
        apply_dictionary: bool = True,
        seed: int | None = None,
        timeout: float = 600.0,
    ) -> dict[str, Any]:
        """4. Synchronously synthesize a standalone WAV file into user-data/outputs/quick/."""
        resolved_preset_id = preset_id
        if not resolved_preset_id and character_slug:
            resolved_preset_id = self._resolve_default_preset_id(character_slug)

        payload: dict[str, Any] = {
            "text": text,
            "speed": speed,
            "apply_dictionary": apply_dictionary,
        }
        if caption is not None:
            payload["caption"] = caption
        if resolved_preset_id is not None:
            payload["preset_id"] = resolved_preset_id
        if base_model is not None:
            payload["base_model"] = base_model
        if model_precision is not None:
            payload["model_precision"] = model_precision
        if duration_mode is not None:
            payload["duration_mode"] = duration_mode
        if target_seconds is not None:
            payload["target_seconds"] = target_seconds
        if seed is not None:
            payload["seed"] = seed

        return self._request("POST", "/quick/synthesize", json_body=payload, timeout=timeout)

    def list_projects(self, *, include_archived: bool = False) -> list[dict[str, Any]]:
        """5. List projects."""
        params = {"include_archived": str(include_archived).lower()}
        return self._request("GET", "/projects", params=params)

    def create_project(
        self,
        *,
        name: str,
        project_type: str = "video_script",
        description: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        """6. Create a new project."""
        payload = {
            "name": name,
            "project_type": project_type,
            "description": description,
            "notes": notes,
        }
        return self._request("POST", "/projects", json_body=payload)

    def add_dialogues(
        self,
        *,
        project_id: str,
        items: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """7. Bulk-add dialogue lines to a project (supports character_slugs or character_ids)."""
        if not items:
            raise AgentApiError("items must not be empty.", code="INVALID_ARGUMENT")

        # Preload characters only when slugs are used
        needs_slugs = any(
            item.get("character_slugs") or item.get("character_slug") for item in items
        )
        slug_map: dict[str, str] = {}
        if needs_slugs:
            chars = self.list_characters(include_archived=False, include_system=True)
            slug_map = {str(c["slug"]): str(c["id"]) for c in chars if c.get("slug")}

        prepared_items: list[dict[str, Any]] = []
        for raw in items:
            item = dict(raw)
            slugs: list[str] = []
            if "character_slug" in item:
                single = item.pop("character_slug")
                if single:
                    slugs.append(str(single))
            if "character_slugs" in item:
                multi = item.pop("character_slugs")
                if multi:
                    slugs.extend(str(s) for s in multi)

            char_ids = list(item.get("character_ids") or [])
            if slugs:
                missing = [s for s in slugs if s not in slug_map]
                if missing:
                    raise AgentApiError(
                        f"Unknown character slug(s): {', '.join(missing)}",
                        code="CHARACTER_NOT_FOUND",
                        details={
                            "missing_slugs": missing,
                            "available_slugs": sorted(slug_map.keys()),
                        },
                    )
                for s in slugs:
                    cid = slug_map[s]
                    if cid not in char_ids:
                        char_ids.append(cid)

            item["character_ids"] = char_ids
            if not char_ids and "assign_unassigned_if_empty" not in item:
                item["assign_unassigned_if_empty"] = True

            # Friendly alias: caption -> initial_caption
            if "caption" in item and "initial_caption" not in item:
                item["initial_caption"] = item.pop("caption")
            if "speed" in item and "initial_speed" not in item:
                item["initial_speed"] = item.pop("speed")

            prepared_items.append(item)

        res = self._request(
            "POST",
            f"/projects/{project_id}/dialogues/bulk",
            json_body={"items": prepared_items},
        )
        created = list(res.get("created") or [])
        dc_ids: list[str] = []
        for dlg in created:
            for assignment in dlg.get("assignments") or []:
                if assignment.get("id"):
                    dc_ids.append(str(assignment["id"]))
        return {
            "count": int(res.get("count", len(created))),
            "created": created,
            "dialogue_character_ids": dc_ids,
        }

    def generate_and_wait(
        self,
        *,
        dialogue_character_ids: list[str],
        num_candidates: int = 1,
        order_strategy: str = "optimize_model_lora",
        use_lora: bool | None = None,
        skip_invalid: bool = False,
        timeout_sec: float = 600.0,
        poll_interval_sec: float = 0.5,
    ) -> dict[str, Any]:
        """8. Validate, enqueue synthesis jobs, wait for those specific jobs, and return Takes."""
        if not dialogue_character_ids:
            raise AgentApiError(
                "dialogue_character_ids must not be empty.",
                code="INVALID_ARGUMENT",
            )

        validate_payload: dict[str, Any] = {
            "dialogue_character_ids": dialogue_character_ids,
            "num_candidates": num_candidates,
            "order_strategy": order_strategy,
            "skip_invalid": skip_invalid,
        }
        if use_lora is not None:
            validate_payload["use_lora"] = use_lora

        validation = self._request("POST", "/jobs/validate", json_body=validate_payload)
        if validation.get("invalid_count", 0) > 0 and not skip_invalid:
            raise AgentApiError(
                f"Pre-generation validation failed for {validation['invalid_count']} target(s).",
                code="VALIDATION_FAILED",
                details=validation,
            )

        enqueued_res = self._request("POST", "/jobs/enqueue", json_body=validate_payload)
        enqueued_jobs = list(enqueued_res.get("enqueued") or [])
        job_ids = [str(j["id"]) for j in enqueued_jobs if j.get("id")]
        tracked_dc_ids = [
            str(j["dialogue_character_id"])
            for j in enqueued_jobs
            if j.get("dialogue_character_id")
        ]

        final_jobs: list[dict[str, Any]] = []
        if job_ids:
            deadline = time.monotonic() + float(timeout_sec)
            while True:
                listed = self._request(
                    "GET",
                    "/jobs",
                    params={"job_ids": ",".join(job_ids), "limit": max(100, len(job_ids))},
                )
                current_jobs = list(listed.get("jobs") or [])
                by_id = {str(j["id"]): j for j in current_jobs}
                ordered_jobs = [by_id[jid] for jid in job_ids if jid in by_id]
                if len(ordered_jobs) == len(job_ids) and all(
                    str(j.get("status")) in TERMINAL_JOB_STATUSES for j in ordered_jobs
                ):
                    final_jobs = ordered_jobs
                    break
                if time.monotonic() >= deadline:
                    raise AgentTimeoutError(
                        f"Timed out waiting for {len(job_ids)} generation job(s) after {timeout_sec}s.",
                        details={"job_ids": job_ids, "jobs": ordered_jobs},
                    )
                time.sleep(max(0.05, float(poll_interval_sec)))

        failed_jobs = [j for j in final_jobs if j.get("status") != "completed"]
        takes_by_dc: dict[str, list[dict[str, Any]]] = {}
        seen_dc: set[str] = set()
        for dc_id in tracked_dc_ids:
            if dc_id in seen_dc:
                continue
            seen_dc.add(dc_id)
            takes_by_dc[dc_id] = self.list_takes(dialogue_character_id=dc_id)

        return {
            "batch_id": enqueued_res.get("batch_id"),
            "order_strategy": enqueued_res.get("order_strategy", order_strategy),
            "job_ids": job_ids,
            "completed_count": sum(1 for j in final_jobs if j.get("status") == "completed"),
            "failed_count": len(failed_jobs),
            "jobs": final_jobs,
            "failed_jobs": failed_jobs,
            "skipped": enqueued_res.get("skipped") or [],
            "takes_by_dialogue_character": takes_by_dc,
        }

    def list_takes(self, *, dialogue_character_id: str) -> list[dict[str, Any]]:
        """9. List generated Takes for a dialogue-character assignment."""
        return self._request("GET", f"/dialogue-characters/{dialogue_character_id}/takes")

    def adopt_take(self, *, dialogue_character_id: str, take_id: str) -> dict[str, Any]:
        """10. Adopt a specific Take for a dialogue-character assignment."""
        return self._request("POST", f"/dialogue-characters/{dialogue_character_id}/adopt/{take_id}")

    def export_audio(
        self,
        *,
        project_id: str,
        selection_mode: str = "adopted_only",
        character_ids: list[str] | None = None,
        character_slugs: list[str] | None = None,
        categories: list[str] | None = None,
        dialogue_character_ids: list[str] | None = None,
        filename_template: str | None = None,
        output_dir: str | None = None,
        include_json_manifest: bool = True,
        include_csv_manifest: bool = True,
        escape_csv_formulas: bool = False,
    ) -> dict[str, Any]:
        """11. Batch-export adopted audio files with CSV/JSON manifests."""
        resolved_char_ids = self._resolve_character_ids(
            character_ids=character_ids,
            character_slugs=character_slugs,
        )
        payload: dict[str, Any] = {
            "selection_mode": selection_mode,
            "include_json_manifest": include_json_manifest,
            "include_csv_manifest": include_csv_manifest,
            "escape_csv_formulas": escape_csv_formulas,
        }
        if resolved_char_ids:
            payload["character_ids"] = resolved_char_ids
        if categories:
            payload["categories"] = categories
        if dialogue_character_ids:
            payload["dialogue_character_ids"] = dialogue_character_ids
        if filename_template is not None:
            payload["filename_template"] = filename_template
        if output_dir is not None:
            payload["output_dir"] = output_dir

        return self._request("POST", f"/projects/{project_id}/export-audio", json_body=payload)

    def preview_dictionary(
        self,
        *,
        text: str,
        project_id: str | None = None,
        character_slug: str | None = None,
        preset_id: str | None = None,
        dictionary_ids: list[str] | None = None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        """12. Preview dictionary + inline ruby text resolution."""
        resolved_preset_id = preset_id
        if not resolved_preset_id and character_slug:
            resolved_preset_id = self._resolve_default_preset_id(character_slug)

        payload: dict[str, Any] = {
            "text": text,
            "enabled": enabled,
        }
        if project_id is not None:
            payload["project_id"] = project_id
        if resolved_preset_id is not None:
            payload["preset_id"] = resolved_preset_id
        if dictionary_ids is not None:
            payload["dictionary_ids"] = dictionary_ids

        return self._request("POST", "/dictionaries/preview", json_body=payload)

    def add_dictionary_entry(
        self,
        *,
        surface: str,
        reading: str,
        dictionary_id: str | None = None,
        category: str = "",
        match_type: str = "exact",
        priority: int = 100,
        notes: str = "",
    ) -> dict[str, Any]:
        """13. Add a reading entry to a dictionary (defaults to the active global dictionary)."""
        target_dict_id = dictionary_id
        target_dict_name: str | None = None
        if not target_dict_id:
            dicts = self._request("GET", "/dictionaries")
            globals_enabled = [
                d for d in dicts if d.get("scope") == "global" and d.get("enabled", True)
            ]
            if not globals_enabled:
                globals_enabled = [d for d in dicts if d.get("scope") == "global"]
            if not globals_enabled:
                raise AgentApiError(
                    "No global dictionary found. Please specify dictionary_id explicitly.",
                    code="DICTIONARY_NOT_FOUND",
                    details={"available_dictionaries": [{"id": d.get("id"), "name": d.get("name"), "scope": d.get("scope")} for d in dicts]},
                )
            target_dict_id = str(globals_enabled[0]["id"])
            target_dict_name = str(globals_enabled[0].get("name") or "")

        payload = {
            "surface": surface,
            "reading": reading,
            "category": category,
            "match_type": match_type,
            "priority": priority,
            "enabled": True,
            "notes": notes,
        }
        res = self._request(
            "POST",
            f"/dictionaries/{target_dict_id}/entries",
            json_body=payload,
        )
        if target_dict_name is not None and isinstance(res, dict):
            res.setdefault("dictionary_name", target_dict_name)
        return res
