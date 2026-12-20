"""Preview and export adopted takes for the work screen and MCP."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import wave
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import AppPaths
from app.core.errors import AppError
from app.core.security import MAX_NAME_LENGTH, MAX_PATH_LENGTH, is_safe_name, is_within, safe_join
from app.db.database import Database, dumps_json, loads_json, new_id
from app.domain.audio_io import (
    DEFAULT_MP3_BITRATE_KBPS,
    AudioCodecError,
    audio_ext,
    decode_to_wav,
    encode_wav_to_mp3,
    ensure_ffmpeg,
    estimate_mp3_bytes,
)
from app.domain.filenames import NameContext, fit_to_folder, sanitize, with_suffix
from app.domain.pcm import PcmFormat, WavInfo, common_format, write_combined_wav
from app.domain.subtitles import caption_text, render_srt, round_half_up, timeline
from app.services import outputs, repo
from app.services.line_service import LineService
from app.services.review import Review
from app.services.settings_service import SettingsService

_MANIFEST_FIELDS = (
    "line_id", "order", "speaker_id", "speaker", "text", "file", "duration_sec",
    "combined_start_sec", "combined_end_sec", "srt_file", "take_no", "rating",
)


class ExportPreferences(BaseModel):
    folder: str = ""
    audio_format: Literal["wav", "mp3"] = "wav"
    combined_srt: bool = True
    combined_wav: bool = True
    gap_sec: float = Field(default=0.5, ge=0, allow_inf_nan=False)
    speaker_names: bool = False
    per_line_srt: bool = False


class AudioExportRequest(ExportPreferences):
    model_config = ConfigDict(extra="forbid")
    include_verification: bool = False
    scope: Literal["all", "selected"] = "all"
    line_ids: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class AudioFile:
    take_id: str
    path: Path
    info: WavInfo
    name_context: NameContext
    stale: bool


@dataclass
class ExportLine:
    id: str
    values: dict[str, Any]
    passthrough: dict[str, Any]
    subtitle: str
    audio: AudioFile | None


@dataclass
class ExportPlan:
    folder: Path
    project_name: str
    template: str
    prefs: ExportPreferences
    lines: list[ExportLine]
    format: PcmFormat | None
    spans: list[tuple[int, int]]
    combined_wav: str
    combined_srt: str
    mp3_bitrate_kbps: int = DEFAULT_MP3_BITRATE_KBPS
    ffmpeg_path: str = ""


def _checked_path(parent: Path, name: str) -> Path:
    try:
        return safe_join(parent, name)
    except ValueError as exc:
        raise AppError("export_path_invalid", params={"path": str(parent / name)}) from exc


def _destination(paths: AppPaths, chosen: str) -> Path:
    path = Path(chosen) if chosen else paths.exports_dir
    if not path.is_absolute() or ".." in path.parts:
        raise AppError("export_path_invalid", params={"path": str(path)})
    if any(not is_safe_name(part) for part in path.parts[1:]):
        raise AppError("export_path_invalid", params={"path": str(path)})
    resolved = path.resolve()
    default = paths.exports_dir.resolve()
    if (paths.exports_dir.is_symlink() or paths.exports_dir.is_junction() or not is_within(default, paths.data_dir)
            or (is_within(resolved, paths.data_dir) and not is_within(resolved, default))
            or not resolved.is_dir()):
        raise AppError("export_path_invalid", params={"path": str(path)})
    return resolved


def _dated_folder(parent: Path, name: str, stamp: str, *, create: bool) -> Path:
    stem = sanitize(name)
    if not is_safe_name(stem[:MAX_NAME_LENGTH].rstrip(". ")):
        stem = f"_{stem}"
    index = 1
    while True:
        marker = "" if index == 1 else f"_{index}"
        length = MAX_NAME_LENGTH - len(marker) - len(stamp)
        path = _checked_path(parent, f"{stem[:length]}{marker}{stamp}")
        if create:
            try:
                path.mkdir()
                return path
            except FileExistsError:
                pass
        elif not path.exists() and not path.is_symlink():
            return path
        index += 1


def _audio_name(
    folder: Path, template: str, context: NameContext, used: set[str], *, ext: str = ".wav",
) -> str:
    # Reserve space for a collision suffix and the matching .srt name.
    number = 1
    while True:
        suffix_length = 0 if number == 1 else len(f"_{number}")
        base = fit_to_folder(template, context, len(str(folder)), MAX_PATH_LENGTH - suffix_length, ext=ext)
        name = base if number == 1 else with_suffix(base, number)
        _checked_path(folder, name)
        key = name.casefold()
        if key not in used:
            used.add(key)
            return name
        number += 1


class AudioExportService:
    def __init__(self, db: Database, paths: AppPaths, settings: SettingsService, lines: LineService) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings
        self.lines = lines

    def _read_lines(
        self, project_id: str, request: AudioExportRequest, *, ffmpeg_path: str = "",
    ) -> tuple[str, ExportPreferences, list[ExportLine]]:
        stale = {line["id"]: line["adopted_take_id"] for line in self.lines.list(project_id)["lines"] if line["stale"]}
        with self.db.readonly() as conn:
            conn.execute("BEGIN")
            project = conn.execute(
                "SELECT * FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,),
            ).fetchone()
            if project is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            pref_overrides = request.model_dump(include=set(ExportPreferences.model_fields), exclude_unset=True)
            stored = loads_json(project["export_prefs_json"], {})
            prefs = ExportPreferences.model_validate({**stored, **pref_overrides})
            rows = conn.execute(
                "SELECT l.*, t.id AS take_id, t.take_no, t.file_rel_path, t.conditions_json, t.rating, "
                "t.created_at AS take_created_at, c.id AS speaker_id, c.slug AS speaker_slug "
                "FROM lines l LEFT JOIN takes t ON t.id = l.adopted_take_id AND t.line_id = l.id "
                "AND t.file_deleted_at IS NULL "
                "LEFT JOIN characters c ON c.id = (SELECT id FROM characters "
                "WHERE TRIM(display_name) = TRIM(l.speaker) AND deleted_at IS NULL ORDER BY rowid LIMIT 1) "
                "WHERE l.project_id = ? AND l.deleted_at IS NULL ORDER BY l.order_value, l.created_at, l.rowid",
                (project_id,),
            ).fetchall()

        selected = set(request.line_ids)
        if request.scope == "selected":
            if not selected or len(selected) != len(request.line_ids) or not selected <= {row["id"] for row in rows}:
                raise AppError("validation_error", status=422)
        elif selected:
            raise AppError("validation_error", status=422)
        lines = []
        for position, row in enumerate(rows, 1):
            if not row["generate"] or (request.scope == "selected" and row["id"] not in selected):
                continue
            line = dict(row)
            audio = self._audio_file(
                project["project_code"], project["name"], position, line, stale, ffmpeg_path=ffmpeg_path,
            )
            values = {
                "line_id": line["source_id_text"], "order": position, "speaker_id": line["speaker_slug"] or "",
                "speaker": line["speaker"], "text": line["text"], "file": "", "duration_sec": "",
                "combined_start_sec": "", "combined_end_sec": "", "srt_file": "",
                "take_no": line["take_no"] if audio else "", "rating": line["rating"] if audio else None,
            }
            columns = dict(loads_json(line["passthrough_json"], []))
            subtitle = caption_text(line["text"], line["speaker"] if prefs.speaker_names else "")
            lines.append(ExportLine(line["id"], values, columns, subtitle, audio))
        return project["name"], prefs, lines

    def _audio_file(
        self,
        project_code: str,
        project_name: str,
        position: int,
        line: dict[str, Any],
        stale: dict[str, str],
        *,
        ffmpeg_path: str = "",
    ) -> AudioFile | None:
        take_id = line["take_id"]
        if not take_id:
            return None
        relative = Path(line["file_rel_path"])
        path = self.paths.data_dir / relative
        suffix = path.suffix.lower()
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not is_within(path, self.paths.projects_dir)
            or suffix not in (".wav", ".mp3")
        ):
            raise AppError("export_take_unavailable", params={"line": line["source_id_text"]})
        try:
            info = WavInfo.read(path) if suffix == ".wav" else WavInfo.read(path, ffmpeg_path=ffmpeg_path)
        except AudioCodecError as exc:
            if exc.code == "ffmpeg_not_found":
                raise AppError("ffmpeg_not_found", status=409) from exc
            raise AppError("export_take_unavailable", params={"line": line["source_id_text"]}) from exc
        except (OSError, EOFError, wave.Error) as exc:
            raise AppError("export_take_unavailable", params={"line": line["source_id_text"]}) from exc

        conditions = loads_json(line["conditions_json"], {})
        voice = conditions.get("voice") or {}
        fields = {item.get("field") for item in conditions.get("files") or []}
        context = NameContext(
            created=datetime.fromisoformat(line["take_created_at"]).astimezone(),
            project_code=project_code, project_name=project_name,
            order_position=position, line_id=line["source_id_text"],
            character=line["speaker_slug"] or line["speaker"], take_no=line["take_no"],
            scene_id=repo.passthrough_value(line, "シーン", "scene", "scene_id"),
            cut_id=repo.passthrough_value(line, "カット", "cut", "cut_id"),
            used_speaker_inversion=bool(voice.get("speaker_inversion_sha256") or "ref_embed" in fields),
            used_lora=bool(voice.get("lora_sha256") or "lora_adapter" in fields),
            text=line["text"],
        )
        return AudioFile(take_id, path, info, context, stale.get(line["id"]) == take_id)

    def _plan(
        self,
        folder: Path,
        project_name: str,
        prefs: ExportPreferences,
        lines: list[ExportLine],
        stamp: str,
        *,
        settings: dict[str, Any] | None = None,
    ) -> ExportPlan:
        app_settings = settings if settings is not None else self.settings.get_all()
        template = app_settings["export_filename_template"] or app_settings["take_filename_template"]
        ffmpeg_path = str(app_settings.get("ffmpeg_path", ""))
        bitrate = int(app_settings.get("take_mp3_bitrate_kbps", DEFAULT_MP3_BITRATE_KBPS))
        ext = audio_ext(prefs.audio_format)
        has_audio = any(line.audio for line in lines)
        if has_audio and prefs.audio_format == "mp3":
            try:
                ensure_ffmpeg(ffmpeg_path)
            except AudioCodecError as exc:
                raise AppError("ffmpeg_not_found", status=409) from exc
        combined_wav = f"combined{stamp}{ext}" if prefs.combined_wav and has_audio else ""
        combined_srt = f"combined{stamp}.srt" if prefs.combined_srt and has_audio else ""
        used = {name.casefold() for name in (combined_wav, combined_srt) if name}
        for line in lines:
            if line.audio:
                context = line.audio.name_context
                effective = template if template.startswith("{order}") else "{order}_" + template
                name = _audio_name(folder, effective, context, used, ext=ext)
                line.values["file"] = name
                line.values["duration_sec"] = line.audio.info.frames / line.audio.info.format.rate
                if prefs.per_line_srt and line.subtitle:
                    line.values["srt_file"] = Path(name).with_suffix(".srt").name
        audio_lines = [line for line in lines if line.audio is not None]
        fmt = None
        spans: list[tuple[int, int]] = []
        if combined_wav or combined_srt:
            infos = [line.audio.info for line in audio_lines if line.audio is not None]
            fmt = common_format(infos)
            gap_frames = round_half_up(Fraction(str(prefs.gap_sec)) * fmt.rate)
            spans = timeline((info.frames_at(fmt.rate) for info in infos), gap_frames)
            if combined_wav and spans[-1][1] * fmt.frame_bytes > 0xFFFFFFFF - 36:
                raise AppError("export_wav_too_large")
            for line, (start, end) in zip(audio_lines, spans, strict=True):
                line.values.update(combined_start_sec=start / fmt.rate, combined_end_sec=end / fmt.rate)
        for name in filter(None, ("manifest.json", "manifest.csv", combined_wav, combined_srt)):
            _checked_path(folder, name)
        return ExportPlan(
            folder, project_name, template, prefs, lines, fmt, spans, combined_wav, combined_srt,
            mp3_bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path,
        )

    def preview(self, project_id: str, request: AudioExportRequest) -> dict[str, Any]:
        app_settings = self.settings.get_all()
        ffmpeg_path = str(app_settings.get("ffmpeg_path", ""))
        bitrate = int(app_settings.get("take_mp3_bitrate_kbps", DEFAULT_MP3_BITRATE_KBPS))
        name, prefs, lines = self._read_lines(project_id, request, ffmpeg_path=ffmpeg_path)
        stamp = datetime.now().strftime("_%Y%m%d_%H%M%S")
        folder = _dated_folder(_destination(self.paths, prefs.folder), name, stamp, create=False)
        plan = self._plan(folder, name, prefs, lines, stamp, settings=app_settings)
        files = [line for line in plan.lines if line.audio]
        target_ext = audio_ext(prefs.audio_format)
        size = 0
        try:
            for line in files:
                audio = line.audio
                if audio is None:
                    continue
                if audio.path.suffix.lower() == target_ext:
                    size += audio.path.stat().st_size
                elif prefs.audio_format == "mp3":
                    size += estimate_mp3_bytes(audio.info.frames / audio.info.format.rate, bitrate)
                else:
                    size += audio.info.frames * audio.info.format.frame_bytes + 44
        except OSError as exc:
            raise AppError("export_io_error", params={"path": str(folder)}) from exc
        if plan.combined_wav and plan.format:
            if prefs.audio_format == "mp3":
                size += estimate_mp3_bytes(plan.spans[-1][1] / plan.format.rate, bitrate)
            else:
                size += plan.spans[-1][1] * plan.format.frame_bytes + 44
        return {
            "folder": str(folder), "preferences": prefs.model_dump(), "audio_count": len(files),
            "unadopted_count": len(lines) - len(files),
            "stale_count": sum(bool(line.audio and line.audio.stale) for line in files),
            "examples": [line.values["file"] for line in files[:3]], "estimated_bytes": size,
        }

    def export(self, project_id: str, request: AudioExportRequest, *, review: Review | None = None) -> dict[str, Any]:
        app_settings = self.settings.get_all()
        ffmpeg_path = str(app_settings.get("ffmpeg_path", ""))
        name, prefs, lines = self._read_lines(project_id, request, ffmpeg_path=ffmpeg_path)
        if not any(line.audio for line in lines):
            raise AppError("export_no_audio")
        parent = _destination(self.paths, prefs.folder)
        if review is not None:
            if parent != self.paths.exports_dir or prefs.folder:
                raise AppError("export_path_invalid", status=409)
            # Verify the very snapshot that will be written, before creating any files.
            chosen = [{"line_id": line.id, "take_id": line.audio.take_id,
                       "id": line.values["line_id"], "take": line.values["take_no"]}
                      for line in lines if line.audio]
            diff: dict[str, Any] = {
                "project_id": project_id, "project": name, "parent": str(parent),
                "scope": request.scope,
                "audio_count": len(chosen), "adopted": chosen, "preferences": prefs.model_dump(),
                "stale_count": sum(bool(line.audio and line.audio.stale) for line in lines),
            }
            if request.scope == "selected":
                diff["requested_count"] = len(request.line_ids)
                diff["skipped_count"] = len(request.line_ids) - len(chosen)
            preview = review.preview(
                diff,
                [request.scope, sorted(request.line_ids),
                 [[line.id, line.values, line.subtitle, line.passthrough] for line in lines]],
            )
            if preview:
                return preview
        stamp = datetime.now().strftime("_%Y%m%d_%H%M%S")
        export_id = new_id()
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO activity(project_id,origin,action,target_id,result) "
                         "VALUES(?,gv_origin(),'export',?,'started')", (project_id, export_id))
        folder = None
        try:
            folder = _dated_folder(parent, name, stamp, create=True)
            plan = self._plan(folder, name, prefs, lines, stamp, settings=app_settings)
            created_at = datetime.now(UTC).isoformat(timespec="microseconds")
            items: list[dict] | None = [] if request.include_verification else None
            files = _write_files(plan, created_at, items)
            verification = {}
            if items is not None:
                with (folder / "manifest.json").open("rb") as manifest:
                    verification = {"verification": {
                        "project_id": project_id, "items": items, "speaker_names": prefs.speaker_names,
                        "per_line_srt": prefs.per_line_srt, "combined_srt": prefs.combined_srt,
                        "combined_wav": prefs.combined_wav, "manifest_sha256": hashlib.file_digest(manifest, "sha256").hexdigest(),
                    }}
            self._record(project_id, plan, created_at, export_id, save_preferences=review is None)
        except BaseException as exc:
            # This directory was exclusively created for this attempt.
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            with self.db.transaction() as conn:
                conn.execute("UPDATE activity SET result='failed', details=? WHERE target_id=?",
                             (dumps_json({"error": getattr(exc, "code", "export_io_error")}), export_id))
            if isinstance(exc, AudioCodecError):
                if exc.code == "ffmpeg_not_found":
                    raise AppError("ffmpeg_not_found", status=409) from exc
                raise AppError(exc.code, status=500) from exc
            if isinstance(exc, (OSError, EOFError, wave.Error)):
                raise AppError("export_io_error", params={"path": str(folder or parent)}) from exc
            raise
        outputs.remember(folder)
        return {
            "id": export_id, "folder": str(folder), "audio_count": sum(line.audio is not None for line in lines),
            "files": files, **verification,
        }

    def _record(self, project_id: str, plan: ExportPlan, created_at: str, export_id: str,
                *, save_preferences: bool) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE activity SET result='done',details=? WHERE target_id=?",
                         (dumps_json({"count": sum(line.audio is not None for line in plan.lines)}), export_id))
            if not conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL",
                                (project_id,)).fetchone():
                raise AppError("not_found", status=404, params={"what": "project"})
            # The production client's WAV-only override applies to this export only.
            if save_preferences:
                conn.execute("UPDATE projects SET export_prefs_json = ? WHERE id = ?",
                             (dumps_json(plan.prefs.model_dump()), project_id))
            conn.execute(
                "INSERT INTO exports (id, project_id, kind, folder, filename_template, created_at) "
                "VALUES (?, ?, 'audio', ?, ?, ?)",
                (export_id, project_id, str(plan.folder), plan.template, created_at),
            )
            conn.executemany(
                "INSERT INTO export_items (export_id, line_id, take_id, file_path) VALUES (?, ?, ?, ?)",
                ((export_id, line.id, line.audio.take_id, str(plan.folder / line.values["file"]))
                 for line in plan.lines if line.audio),
            )


def _write_files(plan: ExportPlan, created_at: str, items: list[dict] | None = None) -> list[str]:
    files: list[str] = []

    def output(name: str) -> Path:
        files.append(name)
        return _checked_path(plan.folder, name)

    def write_srt(name: str, cues: list[tuple[int, int, str]], rate: int) -> None:
        with output(name).open("xb") as target:
            target.write(render_srt(cues, rate))

    target_ext = audio_ext(plan.prefs.audio_format)
    audio_lines: list[tuple[Path, WavInfo, str]] = []
    for line in plan.lines:
        if line.audio is None:
            continue
        audio = line.audio
        path = output(line.values["file"])
        if audio.path.suffix.lower() == target_ext:
            with audio.path.open("rb") as source, path.open("xb") as target:
                if items is None:
                    shutil.copyfileobj(source, target)
                else:
                    digest = hashlib.sha256()
                    while chunk := source.read(1024 * 1024):
                        digest.update(chunk)
                        target.write(chunk)
                    items.append({"line_id": line.id, "source_id": line.values["line_id"], "take_id": audio.take_id,
                                  "take_no": line.values["take_no"], "file": path.name, "sha256": digest.hexdigest()})
        else:
            if plan.prefs.audio_format == "mp3":
                encode_wav_to_mp3(
                    audio.path, path, bitrate_kbps=plan.mp3_bitrate_kbps, ffmpeg_path=plan.ffmpeg_path,
                )
            else:
                decode_to_wav(audio.path, path, ffmpeg_path=plan.ffmpeg_path)
            if items is not None:
                with path.open("rb") as written:
                    sha256 = hashlib.file_digest(written, "sha256").hexdigest()
                items.append({"line_id": line.id, "source_id": line.values["line_id"], "take_id": audio.take_id,
                              "take_no": line.values["take_no"], "file": path.name, "sha256": sha256})
        combine_source = path if path.suffix.lower() == ".wav" else audio.path
        audio_lines.append((combine_source, audio.info, line.subtitle))
        if line.values["srt_file"]:
            write_srt(line.values["srt_file"], [(0, audio.info.frames, line.subtitle)], audio.info.format.rate)
    if plan.combined_wav and plan.format:
        combined_target = output(plan.combined_wav)
        sources = [(p, info) for p, info, _ in audio_lines]
        if plan.prefs.audio_format == "mp3":
            with TemporaryDirectory(prefix="gv-combined-") as temp_dir:
                temp_combined_wav = Path(temp_dir) / "combined.wav"
                write_combined_wav(
                    temp_combined_wav, sources, plan.format, plan.spans, ffmpeg_path=plan.ffmpeg_path,
                )
                encode_wav_to_mp3(
                    temp_combined_wav,
                    combined_target,
                    bitrate_kbps=plan.mp3_bitrate_kbps,
                    ffmpeg_path=plan.ffmpeg_path,
                )
        else:
            write_combined_wav(
                combined_target, sources, plan.format, plan.spans, ffmpeg_path=plan.ffmpeg_path,
            )
    if plan.combined_srt and plan.format:
        cues = [(start, end, text) for (start, end), (_, _, text) in zip(plan.spans, audio_lines, strict=True)]
        write_srt(plan.combined_srt, cues, plan.format.rate)

    manifest = {
        "format": 1, "project": plan.project_name, "created_at": created_at,
        "audio_format": plan.prefs.audio_format, "gap_sec": plan.prefs.gap_sec,
        "combined_wav": plan.combined_wav or None, "combined_srt": plan.combined_srt or None,
        "lines": [{**{k: (None if v == "" else v) for k, v in line.values.items()}, "passthrough": line.passthrough}
                  for line in plan.lines],
    }
    with output("manifest.json").open("x", encoding="utf-8", newline="\n") as target:
        json.dump(manifest, target, ensure_ascii=False, indent=2)
        target.write("\n")
    columns = list(dict.fromkeys(key for line in plan.lines for key in line.passthrough))
    with output("manifest.csv").open("x", encoding="utf-8-sig", newline="") as target:
        writer = csv.writer(target)
        writer.writerow([*_MANIFEST_FIELDS, *columns])
        for line in plan.lines:
            writer.writerow([*(line.values[key] for key in _MANIFEST_FIELDS), *(line.passthrough.get(key) for key in columns)])
    return files
