"""Repository mixin for Quick Generation history persistence."""
from __future__ import annotations

from typing import Any

from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services.repositories.mappers import row_to_quick_generation


class QuickGenerationRepositoryMixin:
    db: Database

    def create_quick_generation(self, data: dict[str, Any]) -> dict[str, Any]:
        qid = data.get("id") or new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO quick_generations (
                    id, text, resolved_tts_text, caption, base_model, model_precision,
                    file_path, file_size, duration_ms, sample_rate, channels,
                    used_seed, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    qid,
                    str(data["text"]),
                    str(data["resolved_tts_text"]),
                    data.get("caption"),
                    str(data["base_model"]),
                    str(data.get("model_precision", "fp32")),
                    str(data["file_path"]),
                    int(data.get("file_size") or 0),
                    int(data.get("duration_ms") or 0),
                    int(data.get("sample_rate") or 48000),
                    int(data.get("channels") or 1),
                    data.get("used_seed"),
                    dumps_json(data.get("snapshot") or {}),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM quick_generations WHERE id = ?", (qid,)).fetchone()
        return row_to_quick_generation(row)

    def get_quick_generation(self, quick_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute(
                "SELECT * FROM quick_generations WHERE id = ?",
                (quick_id,),
            ).fetchone()
        return row_to_quick_generation(row) if row else None

    def list_quick_generations(self, limit: int = 30) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT * FROM quick_generations ORDER BY created_at DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        return [row_to_quick_generation(r) for r in rows]
