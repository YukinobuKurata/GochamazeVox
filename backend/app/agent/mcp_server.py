"""Thin stdio MCP server exposing 13 core GochamazeVox operations via local REST API."""
from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

from app.agent.client import GochamazeVoxClient, GochamazeVoxError


def _safe_call(fn: Callable[[], Any]) -> dict[str, Any]:
    try:
        return {"ok": True, "data": fn()}
    except GochamazeVoxError as exc:
        return {"ok": False, "error": exc.to_dict()}


def create_mcp_server(
    *,
    base_url: str | None = None,
    client: GochamazeVoxClient | None = None,
) -> Any:
    """Create and configure a FastMCP server exposing the 13 safe core tools."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "The 'mcp' package is not installed. Run: uv sync --extra mcp"
        ) from exc

    mcp = FastMCP(
        name="gochamazevox",
        instructions=(
            "Local voice synthesis and script production workbench (GochamazeVox). "
            "Always check health() first. Never attempt to edit SQLite DB or WAV files directly. "
            "If the server is not running, instruct the user to run .\\scripts\\start.ps1 -NoBrowser -Background."
        ),
    )

    def _with_client(fn: Callable[[GochamazeVoxClient], Any]) -> dict[str, Any]:
        if client is not None:
            return _safe_call(lambda: fn(client))

        def _run() -> Any:
            with GochamazeVoxClient(base_url=base_url) as c:
                return fn(c)

        return _safe_call(_run)

    @mcp.tool()
    def health() -> dict[str, Any]:
        """Check whether the local GochamazeVox server is running and inspect engine status."""
        return _with_client(lambda c: c.health())

    @mcp.tool()
    def diagnostics(probe_worker: bool = False) -> dict[str, Any]:
        """Get environment diagnostics, known models, and the 45 official Irodori-TTS style emojis."""
        return _with_client(lambda c: c.diagnostics(probe_worker=probe_worker))

    @mcp.tool()
    def list_characters(
        include_archived: bool = False,
        include_system: bool = False,
    ) -> dict[str, Any]:
        """List registered characters (id, slug, name) and their voice presets."""
        return _with_client(
            lambda c: c.list_characters(
                include_archived=include_archived,
                include_system=include_system,
            )
        )

    @mcp.tool()
    def quick_synthesize(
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
    ) -> dict[str, Any]:
        """Synchronously generate a standalone WAV file in user-data/outputs/quick/ and return its file_path."""
        return _with_client(
            lambda c: c.quick_synthesize(
                text=text,
                caption=caption,
                character_slug=character_slug,
                preset_id=preset_id,
                base_model=base_model,
                model_precision=model_precision,
                duration_mode=duration_mode,
                speed=speed,
                target_seconds=target_seconds,
                apply_dictionary=apply_dictionary,
                seed=seed,
            )
        )

    @mcp.tool()
    def list_projects(include_archived: bool = False) -> dict[str, Any]:
        """List GochamazeVox projects."""
        return _with_client(lambda c: c.list_projects(include_archived=include_archived))

    @mcp.tool()
    def create_project(
        name: str,
        project_type: str = "video_script",
        description: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        """Create a new project ('video_script' or 'voice_library')."""
        return _with_client(
            lambda c: c.create_project(
                name=name,
                project_type=project_type,
                description=description,
                notes=notes,
            )
        )

    @mcp.tool()
    def add_dialogues(
        project_id: str,
        items: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Bulk-add dialogue lines to a project. Each item supports text, optional external_id, character_slugs/character_ids, caption, category, notes."""
        return _with_client(lambda c: c.add_dialogues(project_id=project_id, items=items))

    @mcp.tool()
    def generate_and_wait(
        dialogue_character_ids: list[str],
        num_candidates: int = 1,
        order_strategy: str = "optimize_model_lora",
        use_lora: bool | None = None,
        skip_invalid: bool = False,
        timeout_sec: float = 600.0,
        poll_interval_sec: float = 0.5,
    ) -> dict[str, Any]:
        """Validate configs, enqueue synthesis jobs, wait for those specific jobs to finish, and return generated Takes and any failures."""
        return _with_client(
            lambda c: c.generate_and_wait(
                dialogue_character_ids=dialogue_character_ids,
                num_candidates=num_candidates,
                order_strategy=order_strategy,
                use_lora=use_lora,
                skip_invalid=skip_invalid,
                timeout_sec=timeout_sec,
                poll_interval_sec=poll_interval_sec,
            )
        )

    @mcp.tool()
    def list_takes(dialogue_character_id: str) -> dict[str, Any]:
        """List generated Takes (file_path, duration_ms, snapshot, review status) for a dialogue-character assignment."""
        return _with_client(lambda c: c.list_takes(dialogue_character_id=dialogue_character_id))

    @mcp.tool()
    def adopt_take(dialogue_character_id: str, take_id: str) -> dict[str, Any]:
        """Adopt a specific Take as the selected audio for a dialogue-character assignment."""
        return _with_client(
            lambda c: c.adopt_take(
                dialogue_character_id=dialogue_character_id,
                take_id=take_id,
            )
        )

    @mcp.tool()
    def export_audio(
        project_id: str,
        selection_mode: str = "adopted_only",
        character_slugs: list[str] | None = None,
        character_ids: list[str] | None = None,
        categories: list[str] | None = None,
        dialogue_character_ids: list[str] | None = None,
        filename_template: str | None = None,
        output_dir: str | None = None,
        include_json_manifest: bool = True,
        include_csv_manifest: bool = True,
        escape_csv_formulas: bool = False,
    ) -> dict[str, Any]:
        """Batch-export adopted audio files non-destructively along with manifest.json and manifest.csv."""
        return _with_client(
            lambda c: c.export_audio(
                project_id=project_id,
                selection_mode=selection_mode,
                character_ids=character_ids,
                character_slugs=character_slugs,
                categories=categories,
                dialogue_character_ids=dialogue_character_ids,
                filename_template=filename_template,
                output_dir=output_dir,
                include_json_manifest=include_json_manifest,
                include_csv_manifest=include_csv_manifest,
                escape_csv_formulas=escape_csv_formulas,
            )
        )

    @mcp.tool()
    def preview_dictionary(
        text: str,
        project_id: str | None = None,
        character_slug: str | None = None,
        preset_id: str | None = None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        """Preview reading dictionary and inline ruby (|漢字《よみ》) conversion before synthesis."""
        return _with_client(
            lambda c: c.preview_dictionary(
                text=text,
                project_id=project_id,
                character_slug=character_slug,
                preset_id=preset_id,
                enabled=enabled,
            )
        )

    @mcp.tool()
    def add_dictionary_entry(
        surface: str,
        reading: str,
        dictionary_id: str | None = None,
        category: str = "",
        match_type: str = "exact",
        priority: int = 100,
        notes: str = "",
    ) -> dict[str, Any]:
        """Add a surface->reading entry to a dictionary (defaults to the active global dictionary)."""
        return _with_client(
            lambda c: c.add_dictionary_entry(
                surface=surface,
                reading=reading,
                dictionary_id=dictionary_id,
                category=category,
                match_type=match_type,
                priority=priority,
                notes=notes,
            )
        )

    return mcp


def main() -> None:
    try:
        server = create_mcp_server()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
