"""Speaker settings, reference groups and immutable copies of their assets."""
from __future__ import annotations

import hashlib
import io
import re
import sqlite3
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)

from app.core.config import AppPaths
from app.core.errors import AppError
from app.core.security import is_safe_name, safe_join
from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.domain.audio_io import AudioCodecError, as_wav_path
from app.domain.voice import DEFAULT_CFG
from app.services import character_assets as assets
from app.services import repo

VoiceMode = Literal["none", "reference", "voice_caption", "speaker_inversion"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9]{1,60}$")]
Strength = Annotated[float, Field(ge=0, le=20, allow_inf_nan=False)]


class SpeakerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)

    slug: Slug | None = None
    display_name: Name
    voice_mode: VoiceMode = "none"
    voice_caption: str = Field(default="", max_length=10000)
    default_style_caption: str = Field(default="", max_length=10000)
    default_speed: float | None = Field(default=None, ge=0.25, le=4)
    seed_mode: Literal["random", "fixed"] = "random"
    fixed_seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    cfg: dict[str, Strength] = Field(default_factory=dict)

    @field_validator("cfg")
    @classmethod
    def known_strengths(cls, value: dict[str, float]) -> dict[str, float]:
        if not value.keys() <= DEFAULT_CFG.keys():
            raise ValueError("unknown strength")
        return value


class ArchivedClip(BaseModel):
    name: str
    file: str
    duration_sec: float | None = None


class ArchivedGroup(BaseModel):
    name: Name
    is_default: bool
    clips: list[ArchivedClip]


class SpeakerArchive(BaseModel):
    format: Literal["gochamazevox-speaker"]
    version: Literal[1]
    settings: SpeakerSettings
    ref_sets: list[ArchivedGroup]
    image: bool = False
    speaker_group: Name | None = None
    inversion: str | None = None
    inversion_model: str | None = None
    lora: bool = False


def _missing() -> AppError:
    return AppError("not_found", status=404)


def _invalid(code: str = "character_invalid") -> AppError:
    return AppError(code, status=422)


def _mp3_duration(data: bytes, ffmpeg_path: str = "") -> float | None:
    with TemporaryDirectory(prefix="gv-ref-") as temp_dir:
        source = Path(temp_dir) / "clip.mp3"
        source.write_bytes(data)
        try:
            with as_wav_path(source, ffmpeg_path=ffmpeg_path) as wav_path, wave.open(str(wav_path), "rb") as wav:
                rate = wav.getframerate()
                return wav.getnframes() / rate if rate > 0 else None
        except AudioCodecError as exc:
            if exc.code == "ffmpeg_not_found":
                raise AppError("ffmpeg_not_found", status=409) from exc
            return None
        except (OSError, EOFError, wave.Error):
            return None


def _settings(row: sqlite3.Row) -> dict[str, Any]:
    return {
        **{key: row[key] for key in SpeakerSettings.model_fields if key != "cfg"},
        "cfg": loads_json(row["cfg_json"], {}),
    }


def _settings_columns(values: SpeakerSettings) -> dict[str, Any]:
    fields = values.model_dump()
    fields["cfg_json"] = dumps_json(fields.pop("cfg"))
    if fields["seed_mode"] == "fixed" and fields["fixed_seed"] is None:
        fields["fixed_seed"] = 0
    return fields


class CharacterService:
    def __init__(self, db: Database, paths: AppPaths) -> None:
        self.db = db
        self.paths = paths

    def summary(self) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            names: dict[str, list[str]] = {}
            defaults = {}
            for group in conn.execute("SELECT * FROM ref_sets ORDER BY sort_order, name"):
                names.setdefault(group["character_id"], []).append(group["name"])
                if group["is_default"]:
                    defaults.setdefault(group["character_id"], group["name"])
            return [
                {
                    **{key: row[key] for key in ("id", "slug", "display_name", "voice_mode", "image_rel_path", "sort_order", "speaker_group_id")},
                    "image_url": self._image_url(row),
                    "ref_sets": names.get(row["id"], []),
                    "default_ref_set": defaults.get(row["id"]),
                }
                for row in conn.execute("SELECT * FROM characters WHERE deleted_at IS NULL ORDER BY sort_order, created_at, id")
            ]

    @staticmethod
    def _image_url(row: sqlite3.Row) -> str | None:
        if not row["image_rel_path"]:
            return None
        return f"/api/v1/characters/{row['id']}/image?v={row['updated_at']}"

    @staticmethod
    def _find(conn: sqlite3.Connection, character_id: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM characters WHERE id = ? AND deleted_at IS NULL", (character_id,)).fetchone()
        if row is None:
            raise _missing()
        return row

    def _path(self, relative: str) -> Path:
        try:
            path = safe_join(self.paths.data_dir, relative)
        except ValueError as exc:
            raise _missing() from exc
        return path

    def folder(self, character_id: str) -> Path:
        with self.db.readonly() as conn:
            self._find(conn, character_id)
        path = self._path(f"characters/{character_id}")
        path.mkdir(exist_ok=True, parents=True)
        return path

    def image(self, character_id: str) -> Path:
        with self.db.readonly() as conn:
            path = self._find(conn, character_id)["image_rel_path"]
        if not path or not (image := self._path(path)).is_file():
            raise _missing()
        return image

    @staticmethod
    def _groups(conn: sqlite3.Connection, character_id: str) -> list[sqlite3.Row]:
        return conn.execute("SELECT * FROM ref_sets WHERE character_id = ? ORDER BY sort_order, id", (character_id,)).fetchall()

    @staticmethod
    def _clips(conn: sqlite3.Connection, group_id: str) -> list[sqlite3.Row]:
        return conn.execute("SELECT * FROM ref_clips WHERE ref_set_id = ? ORDER BY sort_order, id", (group_id,)).fetchall()

    def detail(self, character_id: str) -> dict[str, Any]:
        with self.db.readonly() as conn:
            row = self._find(conn, character_id)
            groups = [
                {
                    "id": group["id"], "name": group["name"], "is_default": bool(group["is_default"]),
                    "clips": [self._clip_info(clip) for clip in self._clips(conn, group["id"])],
                }
                for group in self._groups(conn, character_id)
            ]
        return {
            **_settings(row), "id": character_id, "image_url": self._image_url(row), "ref_sets": groups,
            "speaker_group_id": row["speaker_group_id"],
            "si_name": Path(row["si_rel_path"]).name if row["si_rel_path"] else None,
            "lora_name": "adapter_model.safetensors" if row["lora_rel_path"] else None,
        }

    def _clip_info(self, clip: sqlite3.Row) -> dict[str, Any]:
        duration = clip["duration_sec"]
        verified = False
        try:
            path = self._path(clip["file_rel_path"])
            if path.is_file() and path.stat().st_size <= assets.MAX_AUDIO_BYTES:
                with path.open("rb") as file:
                    verified = hashlib.file_digest(file, "sha256").hexdigest() == clip["sha256"]
                if verified and duration is None and path.suffix.lower() == ".wav":
                    duration = assets.audio_duration(path.name, path.read_bytes(), None)
        except (AppError, OSError):
            verified = False
        return {"id": clip["id"], "name": clip["original_name"] or Path(clip["file_rel_path"]).name, "duration_sec": duration, "verified": verified}

    @staticmethod
    def _name_taken(conn: sqlite3.Connection, name: str, except_id: str = "") -> bool:
        return conn.execute(
            "SELECT 1 FROM characters WHERE TRIM(display_name) = ? AND deleted_at IS NULL AND id != ?",
            (name, except_id),
        ).fetchone() is not None

    @staticmethod
    def _slug_taken(conn: sqlite3.Connection, slug: str, except_id: str = "") -> bool:
        # Q-11b: a deleted speaker's ID can be used again. Deleted rows keep their data but give the ID up
        # (rows deleted before this change give it up here, the first time the ID is wanted).
        conn.execute(
            "UPDATE characters SET slug = '~deleted~' || id WHERE deleted_at IS NOT NULL AND slug = ? COLLATE NOCASE", (slug,),
        )
        return conn.execute("SELECT 1 FROM characters WHERE slug = ? COLLATE NOCASE AND id != ?", (slug, except_id)).fetchone() is not None

    def _create(self, conn: sqlite3.Connection, values: SpeakerSettings, *, copy: bool = False) -> dict[str, Any]:
        fields = _settings_columns(values)
        name, slug = fields.pop("display_name"), fields.pop("slug")
        if self._name_taken(conn, name):
            if not copy:
                raise _invalid("character_name_taken")
            base = name
            n = 2
            while self._name_taken(conn, name):
                tail = f" ({n})"
                name = base[:200 - len(tail)] + tail
                n += 1
        if slug and (not is_safe_name(slug) or self._slug_taken(conn, slug)):
            if not copy:
                raise _invalid("character_slug_taken")
            slug = None
        if slug is None:
            if re.fullmatch("[a-zA-Z0-9]{1,60}", name) and is_safe_name(name) and not self._slug_taken(conn, name):
                slug = name
            else:
                n = 1
                while self._slug_taken(conn, f"speaker{n:02d}"):
                    n += 1
                slug = f"speaker{n:02d}"
        order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM characters WHERE deleted_at IS NULL").fetchone()[0]
        return repo.create_character(conn, slug, name, sort_order=order, **fields)

    def create(self, values: SpeakerSettings, group_name: Name) -> dict[str, Any]:
        with self.db.transaction() as conn:
            row = self._create(conn, values)
            repo.add_ref_set(conn, row["id"], group_name, is_default=True)
        return self.detail(row["id"])

    def patch(self, character_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        changes = dict(changes)
        has_group = "speaker_group_id" in changes
        group_id = changes.pop("speaker_group_id", None)
        if has_group and group_id is not None and not isinstance(group_id, str):
            raise _invalid()
        with self.db.transaction() as conn:
            row = self._find(conn, character_id)
            if has_group:
                if group_id is not None and not self._speaker_group_exists(conn, group_id):
                    raise _missing()
                self._update(conn, character_id, {"speaker_group_id": group_id})
            stored = _settings(row)
            if isinstance(changes.get("cfg"), dict) and changes["cfg"]:
                changes = {**changes, "cfg": {**stored["cfg"], **changes["cfg"]}}
            try:
                values = SpeakerSettings.model_validate({**stored, **changes})
            except ValidationError as exc:
                raise _invalid() from exc
            if not values.slug or not is_safe_name(values.slug) or self._slug_taken(conn, values.slug, character_id):
                raise _invalid("character_slug_taken")
            if self._name_taken(conn, values.display_name, character_id):
                raise _invalid("character_name_taken")
            self._update(conn, character_id, _settings_columns(values))
            self._ensure_default(conn, character_id)
        return self.detail(character_id)

    @staticmethod
    def _update(conn: sqlite3.Connection, character_id: str, changes: dict[str, Any]) -> None:
        columns = {**changes, "updated_at": utc_now_iso()}
        conn.execute(
            "UPDATE characters SET " + ", ".join(f"{key} = ?" for key in columns) + " WHERE id = ?",
            (*columns.values(), character_id),
        )

    def delete(self, character_id: str) -> None:
        with self.db.transaction() as conn:
            self._find(conn, character_id)
            self._update(conn, character_id, {"deleted_at": utc_now_iso(), "slug": f"~deleted~{character_id}"})

    @staticmethod
    def _reorder(conn: sqlite3.Connection, table: Literal["characters", "ref_clips", "ref_sets"], current: set[str], order: list[str]) -> None:
        if set(order) != current or len(order) != len(current):
            raise AppError("character_order_changed", status=422 if table == "ref_sets" else 409)
        conn.executemany(f"UPDATE {table} SET sort_order = ? WHERE id = ?", enumerate(order))

    def reorder(self, order: list[str]) -> None:
        with self.db.transaction() as conn:
            ids = {r[0] for r in conn.execute("SELECT id FROM characters WHERE deleted_at IS NULL")}
            self._reorder(conn, "characters", ids, order)

    # --- Speaker groups (docs/STAGE_S.md S-3). Not to be confused with reference groups (ref_sets). ---

    @staticmethod
    def _speaker_group_exists(conn: sqlite3.Connection, group_id: str) -> bool:
        return conn.execute("SELECT 1 FROM speaker_groups WHERE id = ?", (group_id,)).fetchone() is not None

    @staticmethod
    def _speaker_group_named(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
        return conn.execute("SELECT * FROM speaker_groups WHERE name = ?", (name,)).fetchone()

    def speaker_groups(self) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            return self._speaker_group_rows(conn)

    @staticmethod
    def _speaker_group_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
        return [
            {"id": row["id"], "name": row["name"]}
            for row in conn.execute("SELECT * FROM speaker_groups ORDER BY sort_order, created_at, id")
        ]

    @staticmethod
    def _add_speaker_group(conn: sqlite3.Connection, name: str) -> str:
        group_id = new_id()
        order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM speaker_groups").fetchone()[0]
        conn.execute(
            "INSERT INTO speaker_groups (id, name, sort_order, created_at) VALUES (?, ?, ?, ?)",
            (group_id, name, order, utc_now_iso()),
        )
        return group_id

    def add_speaker_group(self, name: str) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            if self._speaker_group_named(conn, name):
                raise _invalid("speaker_group_taken")
            self._add_speaker_group(conn, name)
            return self._speaker_group_rows(conn)

    def rename_speaker_group(self, group_id: str, name: str) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            if not self._speaker_group_exists(conn, group_id):
                raise _missing()
            other = self._speaker_group_named(conn, name)
            if other and other["id"] != group_id:
                raise _invalid("speaker_group_taken")
            conn.execute("UPDATE speaker_groups SET name = ? WHERE id = ?", (name, group_id))
            return self._speaker_group_rows(conn)

    def delete_speaker_group(self, group_id: str) -> list[dict[str, Any]]:
        """The speakers stay; they move to 「話者グループなし」."""
        with self.db.transaction() as conn:
            if not self._speaker_group_exists(conn, group_id):
                raise _missing()
            conn.execute("UPDATE characters SET speaker_group_id = NULL WHERE speaker_group_id = ?", (group_id,))
            conn.execute("DELETE FROM speaker_groups WHERE id = ?", (group_id,))
            return self._speaker_group_rows(conn)

    def reorder_speaker_groups(self, order: list[str]) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            ids = {row[0] for row in conn.execute("SELECT id FROM speaker_groups")}
            if set(order) != ids or len(order) != len(ids):
                raise AppError("character_order_changed", status=409)
            conn.executemany("UPDATE speaker_groups SET sort_order = ? WHERE id = ?", enumerate(order))
            return self._speaker_group_rows(conn)

    def _group(self, conn: sqlite3.Connection, character_id: str, group_id: str) -> sqlite3.Row:
        self._find(conn, character_id)
        row = conn.execute("SELECT * FROM ref_sets WHERE character_id = ? AND id = ?", (character_id, group_id)).fetchone()
        if row is None:
            raise _missing()
        return row

    def _ensure_default(self, conn: sqlite3.Connection, character_id: str) -> None:
        groups = self._groups(conn, character_id)
        if not groups:
            repo.add_ref_set(conn, character_id, "通常", is_default=True)
            return
        default_id = next((group["id"] for group in groups if group["is_default"]), groups[0]["id"])
        self._set_default(conn, character_id, default_id)

    @staticmethod
    def _set_default(conn: sqlite3.Connection, character_id: str, group_id: str) -> None:
        conn.execute("UPDATE ref_sets SET is_default = (id = ?) WHERE character_id = ?", (group_id, character_id))

    def add_group(self, character_id: str, name: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self._find(conn, character_id)
            if any(group["name"] == name for group in self._groups(conn, character_id)):
                raise _invalid("character_group_taken")
            repo.add_ref_set(conn, character_id, name, is_default=False)
            self._ensure_default(conn, character_id)
        return self.detail(character_id)

    def reorder_groups(self, character_id: str, order: list[str]) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self._find(conn, character_id)
            ids = {row["id"] for row in self._groups(conn, character_id)}
            self._reorder(conn, "ref_sets", ids, order)
        return self.detail(character_id)

    def patch_group(self, character_id: str, group_id: str, name: str | None, default: bool) -> dict[str, Any]:
        with self.db.transaction() as conn:
            row = self._group(conn, character_id, group_id)
            if name is not None and name != row["name"]:
                if any(group["name"] == name for group in self._groups(conn, character_id)):
                    raise _invalid("character_group_taken")
                conn.execute("UPDATE ref_sets SET name = ? WHERE id = ?", (name, group_id))
                speaker = self._find(conn, character_id)["display_name"]
                conn.execute(
                    "UPDATE lines SET ref_set_name = ?, updated_at = ? WHERE TRIM(speaker) = ? AND TRIM(ref_set_name) = ?",
                    (name, utc_now_iso(), speaker.strip(), row["name"]),
                )
            if default:
                self._set_default(conn, character_id, group_id)
            self._ensure_default(conn, character_id)
        return self.detail(character_id)

    def delete_group(self, character_id: str, group_id: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self._group(conn, character_id, group_id)
            if len(self._groups(conn, character_id)) == 1:
                raise _invalid("character_last_group")
            conn.execute("DELETE FROM ref_sets WHERE id = ?", (group_id,))
            self._ensure_default(conn, character_id)
        return self.detail(character_id)

    @contextmanager
    def _asset_transaction(self) -> Iterator[tuple[sqlite3.Connection, list[Path]]]:
        created: list[Path] = []
        try:
            with self.db.transaction() as conn:
                yield conn, created
        except BaseException:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            raise

    def _store(self, folder: str, name: str, data: bytes, created: list[Path]) -> str:
        relative = f"{folder}/{name}"
        path = self._path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            created.append(path)
            file.write(data)
        return relative

    def _store_clip(self, conn: sqlite3.Connection, character_id: str, group_id: str, name: str, data: bytes, duration: float | None, created: list[Path]) -> None:
        seconds = assets.audio_duration(name, data, duration)
        folder = f"characters/{character_id}/references"
        relative = self._store(folder, f"{new_id()}{Path(name).suffix.lower()}", data, created)
        clip_id = repo.add_ref_clip(conn, group_id, relative, assets.digest(data), name)
        conn.execute("UPDATE ref_clips SET duration_sec = ? WHERE id = ?", (seconds, clip_id))

    def add_clip(self, character_id: str, group_id: str, name: str, data: bytes, duration: float | None) -> dict[str, Any]:
        with self._asset_transaction() as (conn, created):
            self._group(conn, character_id, group_id)
            self._store_clip(conn, character_id, group_id, name, data, duration, created)
        return self.detail(character_id)

    def add_voice(
        self, character_id: str, name: str, data: bytes, *,
        group_id: str | None = None, new_group: str | None = None, use_reference: bool = False,
        duration: float | None = None, ffmpeg_path: str = "",
    ) -> dict[str, Any]:
        """Add a trial voice or take to a reference group, making the group first when ``new_group`` is given (STAGE5B V-1)."""
        resolved_duration = duration if duration is not None and duration > 0 else None
        if resolved_duration is None and Path(name).suffix.lower() == ".mp3":
            resolved_duration = _mp3_duration(data, ffmpeg_path)
        with self._asset_transaction() as (conn, created):
            self._find(conn, character_id)
            if new_group is not None:
                if any(group["name"] == new_group for group in self._groups(conn, character_id)):
                    raise _invalid("character_group_taken")
                group_id = repo.add_ref_set(conn, character_id, new_group, is_default=False)
            elif group_id is None:
                raise _invalid()
            else:
                self._group(conn, character_id, group_id)
            self._store_clip(conn, character_id, group_id, name, data, resolved_duration, created)
            self._ensure_default(conn, character_id)
            if use_reference:
                self._update(conn, character_id, {"voice_mode": "reference"})
        return self.detail(character_id)

    def reorder_clips(self, character_id: str, group_id: str, order: list[str]) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self._group(conn, character_id, group_id)
            self._reorder(conn, "ref_clips", {row["id"] for row in self._clips(conn, group_id)}, order)
        return self.detail(character_id)

    def reference_clip_file(self, character_id: str, group_id: str, clip_id: str) -> Path:
        with self.db.readonly() as conn:
            row = conn.execute(
                "SELECT clip.file_rel_path FROM ref_clips AS clip "
                "JOIN ref_sets AS grp ON grp.id = clip.ref_set_id "
                "JOIN characters AS speaker ON speaker.id = grp.character_id "
                "WHERE speaker.id = ? AND speaker.deleted_at IS NULL AND grp.id = ? AND clip.id = ?",
                (character_id, group_id, clip_id),
            ).fetchone()
        unavailable = AppError("character_clip_reveal_failed", status=404)
        if row is None:
            raise unavailable
        try:
            path = self._path(row["file_rel_path"]).resolve()
            folder = self.paths.data_dir.resolve() / "characters" / character_id / "references"
            if path.parent == folder and path.is_file():
                return path
        except (AppError, OSError, RuntimeError) as exc:
            raise unavailable from exc
        raise unavailable

    def delete_clip(self, character_id: str, group_id: str, clip_id: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self._group(conn, character_id, group_id)
            if not conn.execute("DELETE FROM ref_clips WHERE ref_set_id = ? AND id = ?", (group_id, clip_id)).rowcount:
                raise _missing()
        return self.detail(character_id)

    def _store_asset(self, character_id: str, kind: str, files: dict[str, bytes], created: list[Path]) -> dict[str, Any]:
        base = f"characters/{character_id}"
        if kind == "lora":
            folder = f"{base}/lora/{new_id()}"
            for name, data in files.items():
                self._store(folder, name, data, created)
            return {"lora_rel_path": folder, "lora_sha256": assets.digest(files["adapter_model.safetensors"]), "lora_base_model": assets.BASE_MODEL}
        (name, data), = files.items()
        if kind == "image":
            return {"image_rel_path": self._store(f"{base}/image", f"{new_id()}.png", data, created)}
        path = self._store(f"{base}/speaker-inversion/{new_id()}", name, data, created)
        return {"si_rel_path": path, "si_sha256": assets.digest(data), "si_base_model": assets.BASE_MODEL}

    def put_asset(self, character_id: str, kind: str, files: dict[str, bytes]) -> dict[str, Any]:
        with self._asset_transaction() as (conn, created):
            self._find(conn, character_id)
            self._update(conn, character_id, self._store_asset(character_id, kind, files, created))
        return self.detail(character_id)

    def remove_asset(self, character_id: str, kind: Literal["image", "si", "lora"]) -> dict[str, Any]:
        changes = {f"{kind}_rel_path": None}
        if kind != "image":
            changes.update({f"{kind}_base_model": None, f"{kind}_sha256": None})
        with self.db.transaction() as conn:
            self._find(conn, character_id)
            self._update(conn, character_id, changes)
        return self.detail(character_id)

    def export(self, character_id: str) -> tuple[str, bytes]:
        out = io.BytesIO()
        total_size = 0
        with self.db.transaction() as conn, ZipFile(out, "w", ZIP_DEFLATED) as archive:
            row = self._find(conn, character_id)
            manifest = SpeakerArchive(format="gochamazevox-speaker", version=1, settings=SpeakerSettings.model_validate(_settings(row)), ref_sets=[])

            def write(relative: str, member: str, expected: str | None = None) -> None:
                nonlocal total_size
                try:
                    path = self._path(relative)
                    total_size += path.stat().st_size
                    if total_size > assets.MAX_ARCHIVE_BYTES:
                        raise AppError("character_file_too_large", status=413)
                    data = path.read_bytes()
                except OSError as exc:
                    raise _invalid("character_asset_missing") from exc
                if expected and assets.digest(data) != expected:
                    raise _invalid("character_asset_missing")
                archive.writestr(member, data)

            for i, group in enumerate(self._groups(conn, character_id)):
                clips = []
                for j, clip in enumerate(self._clips(conn, group["id"])):
                    member = f"references/{i}-{j}{Path(clip['file_rel_path']).suffix.lower()}"
                    write(clip["file_rel_path"], member, clip["sha256"])
                    clips.append(ArchivedClip(name=clip["original_name"] or member.split("/")[-1], file=member, duration_sec=clip["duration_sec"]))
                manifest.ref_sets.append(ArchivedGroup(name=group["name"], is_default=bool(group["is_default"]), clips=clips))
            if row["speaker_group_id"]:
                group = conn.execute("SELECT name FROM speaker_groups WHERE id = ?", (row["speaker_group_id"],)).fetchone()
                manifest.speaker_group = group["name"] if group else None
            if row["image_rel_path"]:
                write(row["image_rel_path"], "image.png")
                manifest.image = True
            if row["si_rel_path"]:
                manifest.inversion = Path(row["si_rel_path"]).name
                manifest.inversion_model = row["si_base_model"]
                write(row["si_rel_path"], "speaker-inversion.safetensors", row["si_sha256"])
            if row["lora_rel_path"]:
                for name in sorted(assets.LORA_FILES):
                    expected = row["lora_sha256"] if name == "adapter_model.safetensors" else None
                    write(f"{row['lora_rel_path']}/{name}", f"lora/{name}", expected)
                manifest.lora = True
            manifest_bytes = manifest.model_dump_json(indent=2).encode()
            if len(archive.filelist) >= 1000 or total_size + len(manifest_bytes) > assets.MAX_ARCHIVE_BYTES:
                raise AppError("character_file_too_large", status=413)
            archive.writestr("speaker.json", manifest_bytes)
        return row["slug"], out.getvalue()

    def import_archive(self, data: bytes, group_name: str) -> dict[str, Any]:
        files = assets.read_zip(data)
        try:
            manifest = SpeakerArchive.model_validate_json(files.pop("speaker.json"))
            if len({group.name for group in manifest.ref_sets}) != len(manifest.ref_sets):
                raise ValueError("duplicate group")
            with self._asset_transaction() as (conn, created):
                character_id = self._create(conn, manifest.settings, copy=True)["id"]
                for group in manifest.ref_sets:
                    group_id = repo.add_ref_set(conn, character_id, group.name, is_default=group.is_default)
                    for clip in group.clips:
                        if not clip.file.startswith("references/"):
                            raise ValueError("invalid reference")
                        self._store_clip(conn, character_id, group_id, clip.name, files.pop(clip.file), clip.duration_sec, created)
                if not manifest.ref_sets:
                    repo.add_ref_set(conn, character_id, group_name, is_default=True)
                self._ensure_default(conn, character_id)
                if manifest.speaker_group:
                    found = self._speaker_group_named(conn, manifest.speaker_group)
                    group_id = found["id"] if found else self._add_speaker_group(conn, manifest.speaker_group)
                    self._update(conn, character_id, {"speaker_group_id": group_id})
                if manifest.image:
                    data = files.pop("image.png")
                    assets.check_image(data)
                    self._update(conn, character_id, self._store_asset(character_id, "image", {"image.png": data}, created))
                if manifest.inversion:
                    data = files.pop("speaker-inversion.safetensors")
                    assets.check_inversion(manifest.inversion, data, manifest.inversion_model or "")
                    self._update(conn, character_id, self._store_asset(character_id, "si", {manifest.inversion: data}, created))
                if manifest.lora:
                    adapter = assets.check_lora({name: files.pop(f"lora/{name}") for name in assets.LORA_FILES})
                    self._update(conn, character_id, self._store_asset(character_id, "lora", adapter, created))
                if files:
                    raise ValueError("unexpected archive members")
        except (KeyError, ValueError) as exc:
            raise _invalid("character_archive_invalid") from exc
        return self.detail(character_id)
