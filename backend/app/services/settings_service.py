"""App settings stored in app_settings. Only known keys with valid values are accepted."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.errors import AppError
from app.db.database import Database, dumps_json, loads_json, utc_now_iso
from app.domain.filenames import DEFAULT_TAKE_TEMPLATE
from app.domain.voice import MODEL_KINDS

ENGINE_SETTINGS = {"itts_v5_dir", "itts_v5_python", "pdd4_dir", "pdd4_python", "model_kind",
                   *(f"model_{kind}_path" for kind in MODEL_KINDS)}


def _one_of(*allowed: str) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, str) and value in allowed


def _text(max_length: int = 1024) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, str) and len(value) <= max_length and "\n" not in value


def _int_between(low: int, high: int) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _one_of_ints(*allowed: int) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, int) and not isinstance(value, bool) and value in allowed


COLAB_GPUS = ("A100", "L4", "T4", "G4", "H100")


def _gpu_order(value: Any) -> bool:
    return (
        isinstance(value, list) and 1 <= len(value) <= len(COLAB_GPUS)
        and all(isinstance(v, str) and v in COLAB_GPUS for v in value) and len(set(value)) == len(value)
    )


# key -> (default, validator). Later stages add keys here (v5 folder, model, file names, ...).
SETTING_SPECS: dict[str, tuple[Any, Callable[[Any], bool]]] = {
    "language": ("ja", _one_of("ja", "en")),
    "color_mode": ("system", _one_of("system", "light", "dark")),
    # Irodori-TTS v5 (decisions 18-8, 18-12, 26-7). Empty python = <folder>\.venv\Scripts\python.exe
    "itts_v5_dir": ("", _text()),
    "itts_v5_python": ("", _text()),
    "model_kind": ("normal", _one_of(*MODEL_KINDS)),
    "pdd4_dir": ("", _text()),
    "pdd4_python": ("", _text()),
    "model_pdd4_path": ("", _text()),
    "model_normal_path": ("", _text()),
    "model_int8_path": ("", _text()),
    "take_filename_template": (DEFAULT_TAKE_TEMPLATE, _text(300)),
    "last_take_count": (5, _int_between(1, 50)),
    # Writing back to the source script (decision 3-2a). Google asks for edit access only when on.
    "writeback_enabled": (True, lambda value: isinstance(value, bool)),
    # Where to generate (D-40, D-45). Colab needs the user's consent first (sends audio and text).
    "generation_location": ("local", _one_of("local", "colab")),
    "colab_consented": (False, lambda value: isinstance(value, bool)),
    "colab_cli_path": ("", _text()),
    "colab_gpu_order": (["A100", "L4", "T4"], _gpu_order),
    "colab_wait_limit_min": (20, _int_between(1, 180)),
    "colab_retry_wait_sec": (60, _int_between(10, 600)),
    "colab_idle_stop_min": (10, _int_between(1, 120)),
    "colab_max_units_per_run": (30, _int_between(0, 2000)),  # 0 = no limit
    # Stage 6 (docs/STAGE6.md). Each worker adds its keys only inside its own block.
    # --- 6-A --- (export: export_filename_template)
    "export_filename_template": ("", _text(300)),
    # --- 6-A end ---
    # --- 6-B --- (backup: backup_dir, daily_backup_keep)
    "backup_dir": ("", _text()),
    "daily_backup_keep": (14, _int_between(1, 365)),
    # --- 6-B end ---
    # --- 6-C --- (notices: notify_enabled, notify_method, notify_on_stop)
    "notify_enabled": (True, lambda value: isinstance(value, bool)),
    "notify_method": ("both", _one_of("sound", "windows", "both")),
    "notify_on_stop": (True, lambda value: isinstance(value, bool)),
    # --- 6-C end ---
    # --- D-54 --- (MP3 audio saving and FFmpeg location)
    "take_audio_format": ("wav", _one_of("wav", "mp3")),
    "take_mp3_bitrate_kbps": (192, _one_of_ints(128, 192)),
    "ffmpeg_path": ("", _text()),
    # --- D-54 end ---
}


class SettingsService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get_all(self) -> dict[str, Any]:
        values = {key: default for key, (default, _) in SETTING_SPECS.items()}
        with self.db.readonly() as conn:
            for row in conn.execute("SELECT key, value_json FROM app_settings"):
                if row["key"] in SETTING_SPECS:
                    values[row["key"]] = loads_json(row["value_json"], values[row["key"]])
        return values

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        with self.db.transaction() as conn:
            self.update_in(conn, changes)
        return self.get_all()

    def update_in(self, conn, changes):
        for key, value in changes.items():
            if key not in SETTING_SPECS:
                raise AppError("unsupported_setting", status=422, params={"key": key})
            if not SETTING_SPECS[key][1](value):
                raise AppError("validation_error", status=422, params={"fields": [key]})
        now = utc_now_iso()
        if changes:
            current = self.get_all()
            if any(current[k] != changes[k] for k in ENGINE_SETTINGS.intersection(changes)):
                if conn.execute("SELECT 1 FROM generation_jobs WHERE status IN ('queued','running','paused') LIMIT 1").fetchone():
                    raise AppError("model_settings_busy", status=409)
            effective = current | changes
            if effective["model_kind"] == "pdd4" and effective["generation_location"] != "local":
                raise AppError("pdd4_local_only", status=409)
            for key, value in changes.items():
                conn.execute(
                    "INSERT INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
                    "updated_at = excluded.updated_at",
                    (key, dumps_json(value), now),
                )
