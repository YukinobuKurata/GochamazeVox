"""Application settings persistence and portable JSON export/import."""
from __future__ import annotations

from typing import Any

from app.core.config import APP_DISPLAY_NAME, AppPaths, build_default_app_settings
from app.db.database import Database, dumps_json, loads_json, utc_now_iso


class SettingsRepositoryMixin:
    db: Database
    paths: AppPaths

    _SETTINGS_NAMING_KEYS = frozenset({"take_filename_template", "export_filename_template"})
    _SETTINGS_PATH_KEYS = frozenset(
        {
            "irodori_tts_dir",
            "irodori_python_path",
            "speaker_inversion_dir",
            "lora_dir",
            "reference_audio_dirs",
            "character_image_dirs",
            "allowed_asset_roots",
        }
    )
    _SETTINGS_ENGINE_KEYS = frozenset(
        {
            "engine_mode",
            "irodori_server_url",
            "default_base_model",
            "default_model_precision",
            "default_codec_device",
            "default_model_device",
            "default_speed",
            "default_num_steps",
            "default_cfg_scale_text",
            "default_cfg_scale_caption",
            "default_cfg_scale_speaker",
            "default_cfg_guidance_mode",
            "default_t_schedule_mode",
            "default_sway_coeff",
            "default_trim_tail",
            "default_speaker_uncond_mode",
            "max_concurrent_jobs",
        }
    )

    def get_app_settings(self) -> dict[str, Any]:
        defaults = build_default_app_settings(self.paths)
        with self.db.readonly() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'main'").fetchone()
        if row is None:
            return defaults
        stored = loads_json(row["value_json"], {})
        merged = {**defaults, **stored}
        # Always use the current application display name rather than stale DB values
        merged["app_name"] = APP_DISPLAY_NAME
        return merged

    def update_app_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        current = self.get_app_settings()
        updated = {**current, **patch}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES ('main', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (dumps_json(updated), now),
            )
        return updated

    def export_app_settings(self) -> dict[str, Any]:
        current = self.get_app_settings()
        allowed = self._SETTINGS_NAMING_KEYS | self._SETTINGS_PATH_KEYS | self._SETTINGS_ENGINE_KEYS
        exported_settings = {k: current[k] for k in sorted(allowed) if k in current}
        return {
            "export_type": "irodori_settings",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "settings": exported_settings,
        }

    def import_app_settings(
        self,
        payload: dict[str, Any],
        *,
        include_naming: bool = True,
        include_engine: bool = True,
        include_paths: bool = True,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("export_type") != "irodori_settings":
            raise ValueError("Irodori 設定形式の JSON ファイルではありません。")
        raw_settings = payload.get("settings")
        if not isinstance(raw_settings, dict):
            raise ValueError("インポート対象の設定データが含まれていません。")

        allowed_keys: set[str] = set()
        if include_naming:
            allowed_keys |= self._SETTINGS_NAMING_KEYS
        if include_engine:
            allowed_keys |= self._SETTINGS_ENGINE_KEYS
        if include_paths:
            allowed_keys |= self._SETTINGS_PATH_KEYS

        patch = {k: raw_settings[k] for k in allowed_keys if k in raw_settings}
        updated = self.update_app_settings(patch) if patch else self.get_app_settings()
        ui_theme = payload.get("ui_theme") if include_engine else None
        if ui_theme not in {"system", "light", "dark"}:
            ui_theme = None
        return {
            "settings": updated,
            "applied_keys": sorted(patch.keys()),
            "ui_theme": ui_theme,
        }
