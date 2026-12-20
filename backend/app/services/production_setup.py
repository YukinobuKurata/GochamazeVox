"""Additive production setup, with a fresh diff inside the save transaction."""

from contextlib import nullcontext, suppress
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.errors import AppError
from app.core.security import safe_join
from app.services import repo
from app.services.character_service import CharacterService, Name, SpeakerSettings, _settings
from app.services.production_receipts import digest, lookup, record
from app.services.review import Review
from app.services.setup_files import local, plain, read_wav

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Engine(Strict):
    candidate_id: Literal["normal-local"]
    policy: Literal["fill_missing"]


class Group(Strict):
    name: Name
    assets: list[Name] = Field(min_length=1, max_length=20)


class Speaker(Strict):
    display_name: Name
    voice_mode: Literal["reference", "voice_caption"]
    voice_caption: str = Field(max_length=1000, default="")
    default_ref_set: Name = "通常"
    ref_sets: list[Group] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def valid(self):
        names = [g.name for g in self.ref_sets]
        if not all(
            plain(s) for s in [self.display_name, self.voice_caption, self.default_ref_set, *names]
        ) or len(set(names)) != len(names):
            raise ValueError("invalid name")
        if self.voice_mode == "reference":
            if self.voice_caption or self.default_ref_set not in names:
                raise ValueError("select default group")
        elif names or not self.voice_caption.strip():
            raise ValueError("explicit caption required")
        return self

    def settings(self):
        return SpeakerSettings(
            display_name=self.display_name,
            voice_mode=self.voice_mode,
            voice_caption=self.voice_caption,
        )


class Setup(Strict):
    setup_request_id: Key
    engine: Engine | None = None
    speakers: list[Speaker] = Field(default_factory=list, max_length=10)
    existing: Literal["reuse_exact_or_stop"] = "reuse_exact_or_stop"
    preview_token: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if (
            not self.engine
            and not self.speakers
            or len({s.display_name for s in self.speakers}) != len(self.speakers)
            or sum(len(g.assets) for s in self.speakers for g in s.ref_sets) > 20
        ):
            raise ValueError("empty, duplicate or oversized setup")
        return self


def active(conn):
    return dict(
        conn.execute(
            "SELECT status,COUNT(*) FROM generation_jobs WHERE status IN ('queued','running','paused') GROUP BY status"
        )
    )


def find(conn, name):
    return conn.execute(
        "SELECT * FROM characters WHERE deleted_at IS NULL AND TRIM(display_name)=?", (name,)
    ).fetchall()


def impact(conn, name):
    # Match the resolver's Python strip, including full-width spaces.
    affected = [
        r
        for r in conn.execute("SELECT speaker, project_id, adopted_take_id FROM lines")
        if (r["speaker"] or "").strip() == name
    ]
    return {
        "projects": len({r["project_id"] for r in affected}),
        "lines": len(affected),
        "adopted": sum(bool(r["adopted_take_id"]) for r in affected),
    }


def snapshot(conn, service, row):
    cid = row["id"]
    groups = []
    for group in service._groups(conn, cid):
        clips = []
        for clip in service._clips(conn, group["id"]):
            path = service.paths.data_dir / clip["file_rel_path"]
            if not path.is_relative_to(service.paths.characters_dir):
                raise ValueError("invalid reference")
            _, info = read_wav(path)
            if info["sha256"] != clip["sha256"]:
                raise ValueError("changed reference")
            clips.append({"id": clip["id"], **info})
        groups.append(
            {
                "id": group["id"],
                "name": group["name"],
                "default": bool(group["is_default"]),
                "clips": clips,
            }
        )
    settings = _settings(row)
    settings.pop("slug")
    return {
        "id": cid,
        "settings": settings,
        "groups": groups,
        "lora": bool(row["lora_rel_path"]),
        "si": bool(row["si_rel_path"]),
    }


def matches(state, spec, groups):
    expected = spec.settings().model_dump(exclude={"slug"})

    def keys(items):
        return [(g["name"], g["default"], [item["sha256"] for item in g["clips"]]) for g in items]

    return (
        not state["lora"]
        and not state["si"]
        and state["settings"] == expected
        and keys(state["groups"]) == keys(groups)
    )


def load_sources(profile, specs):
    remaining = 256 * 1024**2
    loaded = {}
    for spec in specs:
        for group in spec.ref_sets:
            for key in group.assets:
                path = profile.source(key)
                data, info = read_wav(path, remaining)
                remaining -= len(data)
                loaded[key] = (path, data, info)
    return loaded


def state_digest(conn, service, ids, settings, engine):
    states = [snapshot(conn, service, service._find(conn, cid)) for cid in ids]
    runtime = (
        {
            k: settings[k]
            for k in (
                "itts_v5_dir",
                "itts_v5_python",
                "model_normal_path",
                "model_kind",
                "generation_location",
            )
        }
        if engine
        else {}
    )
    return digest([states, runtime])


def plan(conn, service, profile, body, settings, loaded):
    errors = []
    warnings = []
    updates = {}
    if body.engine:
        profile.verify()
        if (
            not profile.engine
            or settings["model_kind"] != "normal"
            or settings["generation_location"] != "local"
        ):
            errors.append("normal_engine_unavailable")
        for key, value in profile.engine.items():
            if not settings[key]:
                updates[key] = value
            elif Path(settings[key]) != Path(value):
                errors.append("engine_conflict")
        if updates and conn.execute("SELECT 1 FROM projects LIMIT 1").fetchone():
            errors.append("engine_affects_projects")
    seen = set()
    rows = []
    for spec in body.speakers:
        name = spec.display_name
        affected = impact(conn, name)
        groups = []
        for group in spec.ref_sets:
            clips = []
            for key in group.assets:
                _, _, info = loaded[key]
                sha = info["sha256"]
                if any(item["sha256"] == sha for item in clips):
                    errors.append("duplicate_audio")
                elif (
                    sha in seen
                    or conn.execute(
                        "SELECT 1 FROM ref_clips c JOIN ref_sets r ON c.ref_set_id=r.id JOIN characters s ON s.id=r.character_id WHERE c.sha256=? AND (s.display_name<>? OR r.name<>?)",
                        (sha, name, group.name),
                    ).fetchone()
                ):
                    warnings.append("shared_audio:" + key)
                seen.add(sha)
                clips.append({"asset": key, **info})
            groups.append(
                {"name": group.name, "default": group.name == spec.default_ref_set, "clips": clips}
            )
        if not groups:
            groups = [{"name": spec.default_ref_set, "default": True, "clips": []}]
        existing = find(conn, name)
        row = {
            "name": name,
            "mode": spec.voice_mode,
            "groups": groups,
            "affected": affected,
            "action": "new",
        }
        if existing:
            state = snapshot(conn, service, existing[0])
            if len(existing) != 1 or not matches(state, spec, groups):
                errors.append("speaker_conflict:" + name)
            row.update(action="reuse", id=state["id"], signature=digest(state))
        elif affected["lines"]:
            errors.append("affects_projects:" + name)
        elif spec.ref_sets:
            # The existing storage layer enforces a 240-character resolved path.
            try:
                safe_join(service.paths.characters_dir, "0" * 36, "references", "0" * 36 + ".wav")
            except ValueError:
                errors.append("storage_path_invalid")
        rows.append(row)
    changed = bool(updates or any(r["action"] == "new" for r in rows))
    if changed and active(conn):
        errors.append("jobs_active")
    return updates, {
        "speakers": rows,
        "engine_fields": sorted(updates),
        "warnings": warnings,
        "blocking_issues": errors,
        "no_change": not changed and not errors,
    }


def incomplete(conn, root):
    # A killed process may leave new files outside SQLite. Keep them isolated
    # under their unregistered UUID. Never recover or delete them by guessing.
    pending = []
    for folder in local(root).iterdir():
        if (
            len(folder.name) != 36
            or folder.is_symlink()
            or folder.is_junction()
            or not folder.is_dir()
        ):
            continue
        if (folder / "setup.pending").is_file() and not conn.execute(
            "SELECT 1 FROM characters WHERE id=?", (folder.name,)
        ).fetchone():
            pending.append(folder.name)
    return pending


def save(conn, created, service, body, loaded, delta, markers):
    ids = []
    for spec, row in zip(body.speakers, delta["speakers"], strict=True):
        if row["action"] == "reuse":
            ids.append(row["id"])
            continue
        cid = service._create(conn, spec.settings())["id"]
        ids.append(cid)
        if spec.ref_sets:
            service._store(f"characters/{cid}", "setup.pending", b"1", created)
            markers.append(created[-1])
        for group in row["groups"]:
            gid = repo.add_ref_set(conn, cid, group["name"], is_default=group["default"])
            for item in group["clips"]:
                path, data, info = loaded[item["asset"]]
                service._store_clip(conn, cid, gid, path.name, data, info["seconds"], created)
    return ids


def setup(c, body):
    profile = c.setup_profile
    if not profile:
        raise AppError("validation_error", status=403)
    service = CharacterService(c.db, c.paths)
    key = body.setup_request_id
    signature = digest(body.model_dump(exclude={"preview_token"}))
    markers = []
    loaded = load_sources(profile, body.speakers)
    context = service._asset_transaction() if body.preview_token else nullcontext()
    with context as tx, nullcontext(tx[0]) if tx else c.db.readonly() as conn:
        settings = c.settings.get_all()
        updates, delta = plan(conn, service, profile, body, settings, loaded)
        if updates and c.generation.engine.snapshot()["model_loaded"]:
            delta["blocking_issues"].append("model_loaded")
        if incomplete(conn, c.paths.characters_dir):
            delta["blocking_issues"].append("incomplete_setup_files")
        if c.generation.engine.snapshot()["state"] not in ("stopped", "idle"):
            delta["blocking_issues"].append("worker_busy")
        if delta["blocking_issues"]:
            delta["no_change"] = False
        prior = lookup(conn, "production_setup", key)
        if prior and (
            prior["signature"] != signature
            or not delta["no_change"]
            or prior["state"]
            != state_digest(conn, service, prior["speaker_ids"], settings, body.engine)
        ):
            raise AppError("preview_changed", status=409)
        if delta["blocking_issues"] or delta["no_change"]:
            if tx:
                raise AppError("preview_changed", status=409)
            return {"changes": delta, "completed": prior}
        details = {
            "data": str(c.paths.data_dir),
            "engine": profile.engine if body.engine else {},
            "hashes": profile.hashes if body.engine else {},
            "tokenizer": profile.stamp[2][0] if body.engine else None,
            "sources": {k: str(v[0]) for k, v in loaded.items()},
        }
        review = Review(body.preview_token).preview(
            delta, [signature, c.production_instance, details, settings]
        )
        if review:
            return {**review, "confirmation": details}
        c.settings.update_in(conn, updates)
        ids = save(conn, tx[1], service, body, loaded, delta, markers)
        result = {
            "signature": signature,
            "speaker_ids": ids,
            "engine": bool(body.engine),
            "asset_hashes": [v[2]["sha256"] for v in loaded.values()],
            "state": state_digest(conn, service, ids, settings | updates, body.engine),
        }
        record(conn, "production_setup", key, result)
    for marker in markers:
        with suppress(OSError):
            marker.unlink()
    if updates:
        try:
            c.generation.engine.stop_if_changed(settings | updates)
        except Exception:
            # SQLite has committed. An automatic retry would be unsafe.
            result["warning"] = "saved_check_worker"
    return {
        "setup_request_id": key,
        **result,
        "changes": delta,
        "next": "check_production_readiness",
    }
