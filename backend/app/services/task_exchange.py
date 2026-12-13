"""Export generation tasks as a package, and import the takes made from it elsewhere (D-44).

A package is a ZIP: ``task-package.json`` (the tasks, without paths of this PC), the input files
named by SHA-256 under ``files/``, and the worker with ``run_tasks.py`` under ``worker/``. It can
be run on Google Colab by hand or by an AI agent, or on another PC. The results come back as a
folder (or ZIP) with ``results.json`` and the WAV files; importing checks every take against the
recorded task (task ID, index, seed, SHA-256, WAV header) before it becomes a take of the line.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import struct
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.core.config import APP_NAME, APP_VERSION, AppPaths, repo_root
from app.core.errors import AppError
from app.core.security import is_safe_name, is_within, safe_join
from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.domain.audio_io import AudioCodecError, audio_ext, encode_wav_to_mp3
from app.domain.fingerprint import combine, fingerprint_parts
from app.domain.seeds import job_base_seed
from app.domain.task import (
    EXCHANGE_VERSION,
    PACKAGE_SCHEMA,
    RESULTS_SCHEMA,
    TaskError,
    build_task,
    public_task,
    take_seed,
    validate_task,
)
from app.domain.voice import resolve_voice, sampling_fields
from app.engine.engine import VERIFIED_V5_COMMIT
from app.services import repo
from app.services.character_assets import LORA_FILES
from app.services.events import EventBus
from app.services.line_service import model_fingerprint
from app.services.settings_service import SettingsService
from app.services.take_files import insert_take, take_file_names, takes_dir
from app.services.trial_service import (
    record_trials,
    trial_context,
    trial_file_names,
)

log = logging.getLogger(__name__)

MAX_TAKES_PER_LINE = 200
MAX_ZIP_MEMBERS = 20_000
MAX_ZIP_BYTES = 8 * 1024**3
WORKER_FILES = ("backend/worker/itts_v5_worker.py", "backend/worker/run_tasks.py")
README = """GochamazeVox task package / 生成の仕事のパッケージ

This ZIP holds generation tasks exported from GochamazeVox. Run them with the
Irodori-TTS v5 environment (main {commit}) and import the results into the app.
このZIPは、GochamazeVoxから書き出した生成の仕事です。Irodori-TTS v5 の環境
（main {commit}）で動かし、結果をこのアプリに取り込みます。

  python worker/run_tasks.py --package . --out results --repo <Irodori-TTS folder> --checkpoint <model.safetensors>

Model kind / モデルの種類: {model_kind}
Then import the "results" folder in the app (or with POST /api/v1/generation/tasks/import).
できた "results" フォルダを、このアプリで取り込みます。
"""


def wav_info(path: Path) -> tuple[int, float]:
    """(sample rate, seconds) of a PCM or float WAV file. Raises ValueError for anything else."""
    with path.open("rb") as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise ValueError("not a WAV file")
        rate = block = None
        while True:
            chunk = f.read(8)
            if len(chunk) < 8:
                raise ValueError("no data chunk")
            cid, size = chunk[:4], struct.unpack("<I", chunk[4:])[0]
            if cid == b"fmt ":
                fmt = f.read(size)
                tag, channels, rate, _, block = struct.unpack("<HHIIH", fmt[:14])
                if tag not in (1, 3, 0xFFFE) or channels < 1 or not rate or not block:
                    raise ValueError("unsupported WAV format")
                if size % 2:
                    f.read(1)
            elif cid == b"data":
                if rate is None or block is None:
                    raise ValueError("data before fmt")
                return int(rate), size / block / rate
            else:
                f.seek(size + (size % 2), 1)


def attach_archive_files(task: dict[str, Any], data_dir: Path, files: dict[str, Path]) -> str | None:
    """Give each input file of ``task`` its place in a package (``files/<SHA-256>.<ext>``; a LoRA folder
    goes in as ``files/lora-<SHA-256>/``).
    Adds to ``files`` (archive path -> file on this PC). Returns a problem code or None."""
    for entry in task["files"]:
        path = (data_dir / entry["rel_path"]).resolve() if entry.get("rel_path") else None
        if entry["field"] == "lora_adapter" and path is not None and is_within(path, data_dir) and path.is_dir():
            # A LoRA adapter is a folder of a few files: it travels as files/lora-<SHA-256>/<name>, and the
            # worker (run_tasks.py, also on Colab) is given that folder, exactly as on this PC.
            names = sorted(LORA_FILES)
            if not all((path / name).is_file() for name in names):
                return "input_file_missing"
            entry["sha256"] = _sha256(path / "adapter_model.safetensors")
            entry["archive_path"] = f"files/lora-{entry['sha256']}"
            for name in names:
                files[f"{entry['archive_path']}/{name}"] = path / name
            continue
        if path is None or not is_within(path, data_dir) or not path.is_file():
            return "input_file_missing"
        # Name the file by its real content (the recorded hash is what the fingerprint uses).
        entry["sha256"] = _sha256(path)
        entry["archive_path"] = f"files/{entry['sha256']}{path.suffix.lower()}"
        files[entry["archive_path"]] = path
    return None


def new_package(tasks: list[dict[str, Any]], model_kind: str) -> dict[str, Any]:
    return {
        "schema": PACKAGE_SCHEMA, "version": EXCHANGE_VERSION, "package_id": "p" + new_id().replace("-", "")[:20],
        "created_at": utc_now_iso(), "app": {"name": APP_NAME, "version": APP_VERSION},
        "irodori_commit": VERIFIED_V5_COMMIT, "model_kind": model_kind, "tasks": [public_task(t) for t in tasks],
    }


def write_package(target: Path, package: dict[str, Any], files: dict[str, Path]) -> None:
    part = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("task-package.json", json.dumps(package, ensure_ascii=False, indent=1))
            zf.writestr("README.txt", README.format(commit=VERIFIED_V5_COMMIT[:7], model_kind=package["model_kind"]))
            for rel in WORKER_FILES:
                zf.write(repo_root() / rel, "worker/" + Path(rel).name)
            for archive_path, source in sorted(files.items()):
                zf.write(source, archive_path, compress_type=zipfile.ZIP_STORED)
        part.replace(target)
    except PermissionError as exc:
        raise AppError("file_locked", status=409, params={"path": str(target)}) from exc
    finally:
        part.unlink(missing_ok=True)


def check_take(task: dict[str, Any], take: Any, folder: Path) -> tuple[str | None, int, float]:
    """Check one result take against its task: index, seed, file name, SHA-256, WAV header.
    Returns (problem code or None, sample rate, seconds)."""
    index = take.get("index") if isinstance(take, dict) else None
    name = str(take.get("file", "")) if isinstance(take, dict) else ""
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < task["count"]:
        return "bad_index", 0, 0.0
    if take.get("seed") != take_seed(task, index):
        return "seed_mismatch", 0, 0.0
    if not is_safe_name(name) or not name.lower().endswith(".wav") or not (folder / name).is_file():
        return "file_missing", 0, 0.0
    if _sha256(folder / name) != str(take.get("sha256", "")).lower():
        return "sha256_mismatch", 0, 0.0
    try:
        rate, seconds = wav_info(folder / name)
    except (OSError, ValueError, struct.error):
        return "bad_wav", 0, 0.0
    return None, rate, seconds


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _audio_conditions(settings: dict[str, Any]) -> dict[str, Any]:
    fmt = settings.get("take_audio_format", "wav")
    out: dict[str, Any] = {"audio_format": fmt}
    if fmt == "mp3":
        out["mp3_bitrate_kbps"] = int(settings.get("take_mp3_bitrate_kbps", 192))
    return out


class TaskExchange:
    def __init__(self, db: Database, paths: AppPaths, settings: SettingsService, bus: EventBus) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings
        self.bus = bus

    @property
    def exchange_dir(self) -> Path:
        return self.paths.data_dir / "exchange"

    # ---------------------------------------------------------------------------- export
    def export(
        self, project_id: str, line_ids: list[str], count: int, *, base_seed: int | None = None,
        respect_generate_flag: bool = True,
    ) -> dict[str, Any]:
        if count < 1 or count > MAX_TAKES_PER_LINE:
            raise AppError("validation_error", status=422, params={"fields": ["count"]})
        settings = self.settings.get_all()
        model = model_fingerprint(settings)
        with self.db.readonly() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone()
            if project is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            marks = ",".join("?" * len(line_ids)) or "''"
            rows = conn.execute(
                f"SELECT id, generate FROM lines WHERE project_id = ? AND deleted_at IS NULL AND id IN ({marks}) "
                "ORDER BY order_value, created_at, rowid", (project_id, *line_ids),
            ).fetchall()
            missing = sorted(set(line_ids) - {r["id"] for r in rows})
            if missing:
                raise AppError("not_found", status=404, params={"what": "line", "ids": missing})
            contexts = []
            for row in rows:
                if respect_generate_flag and not row["generate"]:
                    contexts.append((row["id"], None, None, "generate_off"))
                    continue
                ctx = repo.line_context(conn, row["id"], self.paths.data_dir)
                fixed = repo.character_fixed_seed(conn, ctx.line["speaker"]) if ctx else None
                contexts.append((row["id"], ctx, fixed, None))

        tasks: list[dict[str, Any]] = []
        files: dict[str, Path] = {}
        skipped: list[dict[str, Any]] = []
        for line_id, ctx, fixed, reason in contexts:
            if reason:
                skipped.append({"line_id": line_id, "reason": reason})
                continue
            line = ctx.line
            plan = resolve_voice(repo.line_input(line), ctx.character, model_kind=settings["model_kind"])
            if plan.error:
                skipped.append({"line_id": line_id, "reason": plan.error, "params": plan.error_params})
                continue
            text = ctx.spoken.text
            if not text:
                skipped.append({"line_id": line_id, "reason": "empty_text"})
                continue
            parts = fingerprint_parts(text, plan, model=model, source_text=ctx.spoken.source)
            line_seed = line["seed"] if line["seed"] is not None else fixed
            base = job_base_seed(explicit=base_seed, line_seed=line_seed, first_generation=not ctx.has_takes)
            task = build_task(
                line_id=line_id, project_id=project_id, fields=sampling_fields(plan, text), plan=plan,
                data_dir=self.paths.data_dir, fingerprint=combine(parts), fingerprint_parts=parts,
                model_kind=settings["model_kind"], base_seed=base, first_index=0, count=count,
            )
            problem = attach_archive_files(task, self.paths.data_dir, files)
            if problem:
                skipped.append({"line_id": line_id, "reason": problem})
                continue
            tasks.append(task)
        if not tasks:
            raise AppError("nothing_to_export", status=409, params={"skipped": skipped})

        package = new_package(tasks, settings["model_kind"])
        package_id, now = package["package_id"], package["created_at"]
        self.exchange_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%y%m%d-%H%M%S")
        target = self.exchange_dir / f"{stamp}_{project['project_code']}_tasks.zip"
        n = 2
        while target.exists():
            target = self.exchange_dir / f"{stamp}_{project['project_code']}_tasks-{n}.zip"
            n += 1
        write_package(target, package, files)
        with self.db.transaction() as conn:
            for task in tasks:
                conn.execute(
                    "INSERT INTO external_tasks (id, package_id, project_id, line_id, task_json, fingerprint, take_count, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (task["task_id"], package_id, project_id, task["line_id"], dumps_json(task), task["fingerprint"], task["count"], now),
                )
        log.info("Exported %d generation tasks (%s)", len(tasks), target.name)
        return {
            "package_id": package_id, "package_path": str(target), "tasks": len(tasks),
            "takes": sum(t["count"] for t in tasks), "skipped": skipped,
        }

    # ---------------------------------------------------------------------------- import
    def import_results(self, source: str) -> dict[str, Any]:
        src = Path(source.strip().strip('"'))
        if not src.is_absolute() or not src.exists():
            raise AppError("not_found", status=404, params={"what": "results"})
        extracted: Path | None = None
        try:
            if src.is_file():
                if src.suffix.lower() != ".zip":
                    raise AppError("unsupported_results", status=422)
                extracted = self.paths.cache_dir / f"import-{new_id()}"
                self._extract(src, extracted)
                folder = extracted
            else:
                folder = src
            results_file = self._find_results(folder)
            return self._import_folder(results_file.parent, results_file)
        finally:
            if extracted is not None:
                shutil.rmtree(extracted, ignore_errors=True)

    def _extract(self, zip_path: Path, dest: Path) -> None:
        dest.mkdir(parents=True)
        with zipfile.ZipFile(zip_path) as zf:
            members = [m for m in zf.infolist() if not m.is_dir()]
            if len(members) > MAX_ZIP_MEMBERS or sum(m.file_size for m in members) > MAX_ZIP_BYTES:
                raise AppError("results_too_large", status=422)
            for member in members:
                name = member.filename.replace("\\", "/")
                if name.startswith("/") or ":" in name.split("/")[0]:
                    raise AppError("unsafe_archive", status=422, params={"name": member.filename})
                if not name.lower().endswith((".json", ".wav")):
                    continue
                try:
                    target = safe_join(dest, *name.split("/"))  # Zip Slip, reserved names
                except ValueError:
                    raise AppError("unsafe_archive", status=422, params={"name": member.filename}) from None
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as fin, target.open("wb") as fout:
                    shutil.copyfileobj(fin, fout)

    @staticmethod
    def _find_results(folder: Path) -> Path:
        direct = folder / "results.json"
        if direct.is_file():
            return direct
        nested = [p / "results.json" for p in folder.iterdir() if p.is_dir() and (p / "results.json").is_file()]
        if len(nested) == 1:
            return nested[0]
        raise AppError("results_not_found", status=422)

    def _import_folder(self, folder: Path, results_file: Path) -> dict[str, Any]:
        try:
            results = json.loads(results_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise AppError("results_unreadable", status=422) from None
        if not isinstance(results, dict) or results.get("schema") != RESULTS_SCHEMA or results.get("version") != EXCHANGE_VERSION:
            raise AppError("unsupported_results", status=422)
        runtime = results.get("runtime") if isinstance(results.get("runtime"), dict) else {}
        location = "colab" if runtime.get("location") == "colab" else "external"
        gpu_name = str(runtime.get("gpu_name"))[:100] if runtime.get("gpu_name") else None
        versions = runtime.get("versions") if isinstance(runtime.get("versions"), dict) else {}
        settings = self.settings.get_all()
        report: dict[str, Any] = {"imported": 0, "duplicates": 0, "errors": [], "failed_tasks": [],
                                  "changed_line_ids": [], "deleted_line_ids": []}
        entries = results.get("results") if isinstance(results.get("results"), list) else []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            task_id = str(entry.get("task_id", ""))
            with self.db.readonly() as conn:
                row = conn.execute("SELECT * FROM external_tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None or row["package_id"] != results.get("package_id"):
                report["errors"].append({"task_id": task_id, "code": "unknown_task"})
                continue
            task = validate_task(loads_json(row["task_json"], {}), strict=False)
            if entry.get("error"):
                report["failed_tasks"].append({"task_id": task_id, "error": entry["error"]})
            self._import_task(folder, task, entry, location, gpu_name, versions, results["package_id"], settings, report)
        return report

    def _import_task(
        self, folder: Path, task: dict[str, Any], entry: dict[str, Any], location: str, gpu_name: str | None,
        versions: dict[str, Any], package_id: str, settings: dict[str, Any], report: dict[str, Any],
    ) -> None:
        with self.db.readonly() as conn:
            ctx = repo.line_context(conn, task["line_id"], self.paths.data_dir)
            done = {r[0] for r in conn.execute(
                "SELECT candidate_index FROM takes WHERE task_id = ?", (task["task_id"],))}
        if ctx is None or ctx.line["deleted_at"]:
            report["deleted_line_ids"].append(task["line_id"])
            return
        accepted: list[tuple[dict[str, Any], Path, int, float]] = []
        for take in entry.get("takes") or []:
            index = take.get("index") if isinstance(take, dict) else None
            if isinstance(index, int) and task["first_index"] + index in done:
                report["duplicates"] += 1
                continue
            code, rate, seconds = check_take(task, take, folder)
            if code:
                report["errors"].append({"task_id": task["task_id"], "index": index, "code": code})
                continue
            accepted.append((take, folder / take["file"], rate, seconds))
            done.add(task["first_index"] + index)
        if not accepted:
            return
        self.register(
            task, accepted, location=location, gpu_name=gpu_name, versions=versions,
            messages=entry.get("messages") or [], imported={"package_id": package_id}, settings=settings,
        )
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE external_tasks SET imported_count = imported_count + ?, last_imported_at = ? WHERE id = ?",
                (len(accepted), utc_now_iso(), task["task_id"]),
            )
        report["imported"] += len(accepted)
        if self._current_fingerprint(task["line_id"], settings) != task["fingerprint"]:
            report["changed_line_ids"].append(task["line_id"])

    def register(
        self, task: dict[str, Any], accepted: list[tuple[dict[str, Any], Path, int, float]], *, location: str,
        gpu_name: str | None, versions: dict[str, Any], messages: list[Any], settings: dict[str, Any],
        job_id: str | None = None, imported: dict[str, Any] | None = None,
    ) -> list[str]:
        """Copy checked takes (``check_take``) into the line's take folder and record them.
        For a queued generation's result, accept it and advance its progress in the same transaction.
        Returns the new take IDs (trial IDs for a trial task)."""
        if task.get("trial"):
            return self._register_trial(
                task, accepted, location=location, gpu_name=gpu_name, versions=versions, settings=settings,
            )
        with self.db.readonly() as conn:
            ctx = repo.line_context(conn, task["line_id"], self.paths.data_dir)
        if ctx is None or ctx.line["deleted_at"]:
            raise AppError("not_found", status=404, params={"what": "line"})
        has = {f["field"] for f in task["files"]}
        name_plan = SimpleNamespace(
            character_slug=(task.get("voice") or {}).get("character"),
            si_path=True if "ref_embed" in has else None, lora_path=True if "lora_adapter" in has else None,
        )
        dest = takes_dir(self.paths, ctx.project)
        now = utc_now_iso()
        fmt = settings.get("take_audio_format", "wav")
        bitrate = int(settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_path = settings.get("ffmpeg_path", "")
        copied: list[Path] = []
        ids: list[str] = []
        try:
            with self.db.transaction() as conn:
                if job_id is not None and not repo.generation_job_running(conn, job_id):
                    return []
                names = take_file_names(self.db, self.paths, ctx, name_plan, settings, dest, len(accepted))
                for (_, src, _, _), (_, name) in zip(accepted, names, strict=True):
                    target = dest / name
                    if target.exists():
                        raise AppError("take_file_exists", status=409)
                    if fmt == "mp3":
                        encode_wav_to_mp3(src, target, bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path)
                    else:
                        shutil.copy2(src, target)
                    copied.append(target)
                for (take, _, rate, seconds), (take_no, _name), target in zip(accepted, names, copied, strict=True):
                    conditions = {
                        "model": {"kind": task["model_kind"]},
                        "irodori_commit": versions.get("irodori_commit"),
                        "request": dict(task["request"]),
                        "files": [{k: f[k] for k in ("field", "sha256", "name")} for f in task["files"]],
                        "voice": task.get("voice") or {},
                        "head_trim_sec": take.get("head_trim_sec"),
                        "messages": [str(m) for m in messages][:20],
                        "location": location, "gpu": gpu_name, "versions": versions,
                        **_audio_conditions(settings),
                        "line_detail": {
                            "reading": ctx.line["reading"], "style_caption": ctx.line["style_caption"],
                            "ref_set_name": ctx.line["ref_set_name"], "voice_caption": ctx.line["voice_caption"],
                            "speed": ctx.line["speed"], "seed": ctx.line["seed"],
                            "cfg_override": loads_json(ctx.line["cfg_override_json"], {}),
                        },
                    }
                    if imported is not None:
                        conditions["imported"] = {**imported, "file": take["file"], "at": now}
                    take_id = insert_take(
                        conn, line_id=task["line_id"], take_no=take_no,
                        file_rel_path=target.resolve().relative_to(self.paths.data_dir.resolve()).as_posix(),
                        duration_sec=round(seconds, 3), sample_rate=rate, seed=take["seed"], base_seed=task["base_seed"],
                        candidate_index=task["first_index"] + take["index"], fingerprint=task["fingerprint"],
                        fingerprint_parts=task["fingerprint_parts"], conditions=conditions, job_id=job_id, created_at=now,
                        location=location, gpu_name=gpu_name, task_id=task["task_id"],
                    )
                    ids.append(take_id)
                    self.bus.publish({"type": "take", "line_id": task["line_id"], "take_id": take_id, "take_no": take_no})
                if job_id is not None:
                    conn.execute("UPDATE generation_jobs SET done_count = done_count + ? WHERE id = ?", (len(ids), job_id))
        except AudioCodecError as exc:
            for path in copied:
                path.unlink(missing_ok=True)
            raise AppError(exc.code, status=409) from exc
        except Exception:
            for path in copied:  # files this call copied and did not record
                path.unlink(missing_ok=True)
            raise
        return ids

    def _current_fingerprint(self, line_id: str, settings: dict[str, Any]) -> str | None:
        with self.db.readonly() as conn:
            ctx = repo.line_context(conn, line_id, self.paths.data_dir)
        if ctx is None:
            return None
        plan = resolve_voice(repo.line_input(ctx.line), ctx.character, model_kind=settings["model_kind"])
        return combine(fingerprint_parts(ctx.spoken.text, plan, model=model_fingerprint(settings), source_text=ctx.spoken.source))


    def _register_trial(
        self, task: dict[str, Any], accepted: list[tuple[dict[str, Any], Path, int, float]], *, location: str,
        gpu_name: str | None, versions: dict[str, Any], settings: dict[str, Any] | None = None,
    ) -> list[str]:
        """A trial voice made by a batch runner (Colab): copy into data/trials and record (stage 5a K-1)."""
        job_id = task["trial"]["job_id"]
        effective_settings = self.settings.get_all() if settings is None else settings
        fmt = effective_settings.get("take_audio_format", "wav")
        bitrate = int(effective_settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_path = effective_settings.get("ffmpeg_path", "")
        ext = audio_ext(fmt)
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise AppError("not_found", status=404, params={"what": "trial"})
            ctx = trial_context(conn, dict(row), self.paths.data_dir)
        conditions = {
            "model": {"kind": task["model_kind"]}, "request": dict(task["request"]), "voice": task.get("voice") or {},
            "location": location, "gpu": gpu_name, "versions": versions,
            "dictionary_entries": sorted(ctx.spoken.applied), "source_text": ctx.spoken.source,
            **_audio_conditions(effective_settings),
        }
        self.paths.trials_dir.mkdir(parents=True, exist_ok=True)
        copied: list[Path] = []
        try:
            with self.db.transaction() as conn:
                if not repo.generation_job_running(conn, job_id):
                    return []
                for take, src, _, _ in accepted:
                    name = trial_file_names(
                        job_id, task["first_index"] + int(take["index"]), 1, self.paths.trials_dir, ext=ext,
                    )[0]
                    target = self.paths.trials_dir / name
                    if fmt == "mp3":
                        encode_wav_to_mp3(src, target, bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path)
                    else:
                        shutil.copy2(src, target)
                    copied.append(target)
                files = [(target, int(take["seed"]), float(seconds), int(rate))
                         for (take, _, rate, seconds), target in zip(accepted, copied, strict=True)]
                ids = record_trials(conn, self.paths, ctx, files, conditions)
                conn.execute("UPDATE generation_jobs SET done_count = done_count + ? WHERE id = ?", (len(ids), job_id))
                return ids
        except AudioCodecError as exc:
            for path in copied:
                path.unlink(missing_ok=True)
            raise AppError(exc.code, status=409) from exc
        except Exception:
            for path in copied:
                path.unlink(missing_ok=True)
            raise

__all__ = ["TaskExchange", "TaskError", "wav_info"]
