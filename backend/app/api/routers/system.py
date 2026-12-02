"""System, settings, file browsing, native dialogs, and media serving routes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import (
    AUDIO_EXTS,
    BACKEND_DIR,
    IMAGE_EXTS,
    MODEL_EXTS,
    authorize_picked_parents,
    call_open_native_picker,
    call_reveal_in_explorer,
    call_schedule_server_restart,
    studio_ctx,
    write_bytes_atomic,
)
from app.api.schemas import (
    BrowseFilesRequest,
    NativePickRequest,
    OpenFolderRequest,
    OpenJsonDialogRequest,
    SaveJsonDialogRequest,
    SettingsImportRequest,
)
from app.core.config import (
    APP_DISPLAY_NAME,
    APP_VERSION,
    FILENAME_PLACEHOLDERS,
    IRODORI_STYLE_EMOJIS,
    KNOWN_MODEL_PRESETS,
)
from app.core.i18n import bi
from app.core.security import (
    collect_allowed_roots,
    is_path_within_roots,
    sanitize_filename_segment,
)
from app.engines.local_worker import LocalIrodoriWorkerAdapter
from app.services.audio_service import check_ffmpeg

router = APIRouter()


@router.get("/system/health")
def health(request: Request) -> dict[str, Any]:
    st = studio_ctx(request)
    return {
        "status": "ok",
        "app_name": APP_DISPLAY_NAME,
        "version": APP_VERSION,
        "engine": st.engine.status(),
    }


@router.get("/system/diagnostics")
def diagnostics(request: Request, probe_worker: bool = Query(default=False)) -> dict[str, Any]:
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    worker_probe = None
    worker_probe_error = None
    if probe_worker and isinstance(st.engine, LocalIrodoriWorkerAdapter):
        try:
            worker_probe = st.engine.probe()
        except Exception as exc:
            worker_probe_error = str(exc)

    return {
        "app_name": APP_DISPLAY_NAME,
        "version": APP_VERSION,
        "user_data_dir": str(st.paths.user_data_dir),
        "db_path": str(st.paths.db_path),
        "previews_dir": str(st.paths.previews_dir),
        "quick_dir": str(st.paths.quick_dir),
        "ffmpeg": check_ffmpeg(),
        "engine_status": st.engine.status(),
        "engine_capabilities": st.engine.capabilities().__dict__,
        "worker_probe": worker_probe,
        "worker_probe_error": worker_probe_error,
        "known_models": KNOWN_MODEL_PRESETS,
        "style_emojis": IRODORI_STYLE_EMOJIS,
        "filename_placeholders": FILENAME_PLACEHOLDERS,
        "paths_check": {
            "irodori_tts_dir": {
                "path": settings.get("irodori_tts_dir", ""),
                "exists": bool(settings.get("irodori_tts_dir"))
                and Path(settings["irodori_tts_dir"]).is_dir(),
            },
            "irodori_python_path": {
                "path": settings.get("irodori_python_path", ""),
                "exists": bool(settings.get("irodori_python_path"))
                and Path(settings["irodori_python_path"]).is_file(),
            },
            "speaker_inversion_dir": {
                "path": settings.get("speaker_inversion_dir", ""),
                "exists": bool(settings.get("speaker_inversion_dir"))
                and Path(settings["speaker_inversion_dir"]).is_dir(),
            },
            "lora_dir": {
                "path": settings.get("lora_dir", ""),
                "exists": bool(settings.get("lora_dir")) and Path(settings["lora_dir"]).is_dir(),
            },
        },
        "local_defaults_available": st.paths.local_defaults_path.is_file(),
    }


@router.get("/system/settings")
def get_settings(request: Request) -> dict[str, Any]:
    return studio_ctx(request).repo.get_app_settings()


@router.put("/system/settings")
def update_settings(request: Request, patch: dict[str, Any]) -> dict[str, Any]:
    st = studio_ctx(request)
    updated = st.repo.update_app_settings(patch)
    if isinstance(st.engine, LocalIrodoriWorkerAdapter):
        st.engine.configure(
            irodori_python_path=updated.get("irodori_python_path", ""),
            irodori_tts_dir=updated.get("irodori_tts_dir", ""),
        )
    return updated


@router.get("/system/settings/export")
def export_settings(request: Request) -> dict[str, Any]:
    return studio_ctx(request).repo.export_app_settings()


@router.post("/system/settings/import")
def import_settings(request: Request, body: SettingsImportRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        res = st.repo.import_app_settings(
            body.payload,
            include_naming=body.include_naming,
            include_engine=body.include_engine,
            include_paths=body.include_paths,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = res["settings"]
    if body.include_paths and isinstance(st.engine, LocalIrodoriWorkerAdapter):
        st.engine.configure(
            irodori_python_path=updated.get("irodori_python_path", ""),
            irodori_tts_dir=updated.get("irodori_tts_dir", ""),
        )
    return res


@router.post("/system/unload-model")
def unload_model(request: Request) -> dict[str, Any]:
    return studio_ctx(request).engine.unload_model()


@router.post("/system/restart")
def restart_server(request: Request) -> dict[str, Any]:
    st = studio_ctx(request)
    port = request.url.port or 8765
    pid_file = st.paths.user_data_dir / "config" / "studio_server.pid"

    def _cleanup_before_exit() -> None:
        try:
            st.queue.stop()
        except Exception:
            pass
        try:
            st.engine.shutdown()
        except Exception:
            pass

    return call_schedule_server_restart(
        port=port,
        backend_dir=BACKEND_DIR,
        pid_file=pid_file,
        on_before_exit=_cleanup_before_exit,
    )


@router.post("/system/bootstrap-local-defaults")
def bootstrap_local_defaults(request: Request) -> dict[str, Any]:
    return studio_ctx(request).repo.bootstrap_local_characters()


@router.post("/system/browse-files")
def browse_files(request: Request, body: BrowseFilesRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    allowed_roots = collect_allowed_roots(st.paths.user_data_dir, settings)

    if not body.directory:
        return {
            "directory": None,
            "allowed_roots": [str(r) for r in allowed_roots],
            "entries": [
                {"name": r.name or str(r), "path": str(r), "is_dir": True, "is_lora_dir": False}
                for r in allowed_roots
            ],
        }

    target = Path(body.directory).expanduser().resolve()
    if not is_path_within_roots(target, allowed_roots):
        raise HTTPException(
            status_code=403,
            detail=bi(
                "許可されたディレクトリ外のパスは閲覧できません。設定画面で素材ディレクトリを登録してください。",
                "Cannot browse paths outside allowed directories. Register your asset folder in Settings.",
            ),
        )
    if not target.is_dir():
        raise HTTPException(
            status_code=404,
            detail=bi("指定されたディレクトリが存在しません。", "Specified directory does not exist."),
        )

    entries: list[dict[str, Any]] = []
    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if child.name.startswith("."):
            continue
        is_dir = child.is_dir()
        is_lora = is_dir and (child / "adapter_config.json").is_file()
        if not is_dir:
            ext = child.suffix.lower()
            if body.kind == "audio" and ext not in AUDIO_EXTS:
                continue
            if body.kind == "image" and ext not in IMAGE_EXTS:
                continue
            if body.kind == "speaker_inversion" and not child.name.lower().endswith(".speaker.safetensors"):
                continue
            if body.kind == "model" and ext not in MODEL_EXTS:
                continue
            if body.kind == "lora":
                continue
        entries.append(
            {
                "name": child.name,
                "path": str(child),
                "is_dir": is_dir,
                "is_lora_dir": is_lora,
                "size": 0 if is_dir else child.stat().st_size,
            }
        )
    parent = target.parent if is_path_within_roots(target.parent, allowed_roots) else None
    return {
        "directory": str(target),
        "parent": str(parent) if parent else None,
        "allowed_roots": [str(r) for r in allowed_roots],
        "entries": entries,
    }


@router.post("/system/native-pick")
def native_pick(request: Request, body: NativePickRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    initial_dir = body.initial_dir
    if not initial_dir:
        if body.kind == "speaker_inversion" and settings.get("speaker_inversion_dir"):
            initial_dir = str(settings["speaker_inversion_dir"])
        elif body.kind == "lora" and settings.get("lora_dir"):
            initial_dir = str(settings["lora_dir"])
        elif body.kind in {"audio", "audio_multi"} and settings.get("reference_audio_dirs"):
            initial_dir = str(settings["reference_audio_dirs"][0])
        elif body.kind == "image" and settings.get("character_image_dirs"):
            initial_dir = str(settings["character_image_dirs"][0])
        elif body.kind == "open_zip":
            initial_dir = str(st.paths.backups_dir)
    try:
        result = call_open_native_picker(
            kind=body.kind,
            title=body.title,
            initial_dir=initial_dir,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Automatically authorize picked parent directories so immediate audio/image preview works
    authorize_picked_parents(st, list(result.get("paths") or []))
    return result


@router.post("/system/save-json-dialog")
def save_json_dialog(request: Request, body: SaveJsonDialogRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    default_dir = (st.paths.exports_dir / body.category).resolve()
    default_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename_segment(body.suggested_filename, fallback="export.json", max_length=160)
    if not safe_name.lower().endswith(".json"):
        safe_name = f"{safe_name}.json"
    try:
        res = call_open_native_picker(
            kind="save_json",
            title=body.title or bi("JSON ファイルを保存", "Save JSON File"),
            initial_dir=str(default_dir),
            initial_file=safe_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    picked_paths: list[str] = list(res.get("paths") or [])
    if res.get("cancelled") or not picked_paths:
        return {"cancelled": True, "saved_path": None}
    dest = Path(picked_paths[0]).expanduser().resolve()
    write_bytes_atomic(dest, json.dumps(body.payload, ensure_ascii=False, indent=2).encode("utf-8"))
    st.recent_export_paths.add(dest)
    return {"cancelled": False, "saved_path": str(dest)}


@router.post("/system/open-json-dialog")
def open_json_dialog(request: Request, body: OpenJsonDialogRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    default_dir = (st.paths.exports_dir / body.category).resolve()
    default_dir.mkdir(parents=True, exist_ok=True)
    try:
        res = call_open_native_picker(
            kind="open_json",
            title=body.title or bi("JSON ファイルを選択", "Select JSON File"),
            initial_dir=str(default_dir),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    picked_paths: list[str] = list(res.get("paths") or [])
    if res.get("cancelled") or not picked_paths:
        return {"cancelled": True, "path": None, "filename": None, "payload": None}
    src = Path(picked_paths[0]).expanduser().resolve()
    if not src.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("選択されたファイルが見つかりません。", "Selected file not found."),
        )
    try:
        parsed = json.loads(src.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=bi(
                f"JSON の読み込みに失敗しました: {exc}",
                f"Failed to read JSON file: {exc}",
            ),
        ) from exc
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=400,
            detail=bi(
                "JSON のルートはオブジェクトである必要があります。",
                "JSON root must be an object.",
            ),
        )
    return {"cancelled": False, "path": str(src), "filename": src.name, "payload": parsed}


@router.post("/system/open-folder")
def open_folder(request: Request, body: OpenFolderRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    allowed_roots = collect_allowed_roots(st.paths.user_data_dir, settings)
    target = Path(body.file_path).expanduser().resolve()
    is_recent_export = any(
        target == p or target == p.parent for p in st.recent_export_paths
    )
    if not is_recent_export and not is_path_within_roots(target, allowed_roots):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないパスです。", "Path is not within allowed directories."),
        )
    if target.exists():
        call_reveal_in_explorer(target)
        return {"opened": str(target), "fallback_to_parent": False}
    parent = target.parent
    parent_recent = any(parent == p.parent for p in st.recent_export_paths)
    if parent.is_dir() and (parent_recent or is_path_within_roots(parent, allowed_roots)):
        call_reveal_in_explorer(parent)
        return {
            "opened": str(parent),
            "fallback_to_parent": True,
            "missing_file": str(target),
        }
    raise HTTPException(
        status_code=404,
        detail=bi("ファイルまたはフォルダが存在しません。", "File or folder does not exist."),
    )


@router.get("/files/media")
def serve_media(request: Request, path: str = Query(...)):
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    allowed_roots = collect_allowed_roots(st.paths.user_data_dir, settings)
    target = Path(path).expanduser().resolve()
    if not is_path_within_roots(target, allowed_roots):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないファイルパスです。", "File path is not allowed."),
        )
    if not target.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("ファイルが見つかりません。", "File not found."),
        )
    ext = target.suffix.lower()
    if ext not in AUDIO_EXTS and ext not in IMAGE_EXTS:
        raise HTTPException(
            status_code=403,
            detail=bi(
                "音声・画像ファイルのみ配信可能です。",
                "Only audio and image files can be served.",
            ),
        )
    return FileResponse(str(target))
