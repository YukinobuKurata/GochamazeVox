from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import AppPaths
from app.db.database import Database
from app.db.migrations import run_migrations
from app.services import library_service
from app.services.repository import StudioRepository


@pytest.fixture
def library(tmp_path: Path) -> StudioRepository:
    paths = AppPaths(user_data_dir=tmp_path)
    db = Database(tmp_path / "library.db")
    run_migrations(db)
    existing = tmp_path / "existing.wav"
    existing.touch()
    with db.transaction() as conn:
        conn.executescript("""
            INSERT INTO projects (id, name, archived, created_at, updated_at) VALUES
            ('p1', 'Library', 0, '', ''), ('p2', 'Video', 0, '', ''), ('p3', 'Archived', 1, '', '');
            INSERT INTO characters (id, slug, name, created_at, updated_at) VALUES
            ('c1', 'speaker1', 'Speaker One', '', ''), ('c2', 'speaker2', 'Speaker Two', '', '');
            INSERT INTO character_presets (id, character_id, name, created_at, updated_at)
            VALUES ('fallback', 'c2', 'Fallback preset', '', '');
            INSERT INTO dialogues (id, project_id, category, text, tags_json, created_at, updated_at) VALUES
            ('d1', 'p1', '　挨拶' || char(9), 'Hello', '["Écho"]', '', ''),
            ('d2', 'p2', '返答', 'Reply', '["Drama"]', '', ''),
            ('d3', 'p3', 'Hidden', 'Archived', '[]', '', '');
            INSERT INTO dialogue_characters
            (id, dialogue_id, character_id, preset_id, emotion, caption, selected_audio_type,
             selected_audio_id, created_at, updated_at) VALUES
            ('dc1', 'd1', 'c1', NULL, 'ÉNERGIQUE', 'Fallback caption', NULL, 'legacy', '', ''),
            ('dc2', 'd2', 'c2', 'fallback', 'Calm', 'Warm caption', 'variant', 'speed', '', ''),
            ('dc3', 'd3', 'c1', NULL, '', NULL, 'take', 'hidden', '', '');
        """)
        conn.executemany(
            """INSERT INTO audio_takes
            (id, dialogue_character_id, take_number, file_path, duration_ms, snapshot_json,
             review_status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("draft", "dc1", 1, str(tmp_path / "draft.wav"), 500, "{}", "unreviewed", "2026-01-02"),
                ("legacy", "dc1", 2, str(existing), 1000,
                 '{"preset_id":"previous","speed":0.8,"resolved_tts_text":"Äudio"}', "adopted", "2026-01-02"),
                ("source", "dc2", 1, str(tmp_path / "source.wav"), 2000, "{}", "unreviewed", "2026-01-01"),
                ("hidden", "dc3", 1, str(tmp_path / "hidden.wav"), 2500, "{}", "adopted", "2026-01-03"),
            ],
        )
        conn.execute(
            """INSERT INTO audio_variants
            (id, source_take_id, dialogue_character_id, file_path, duration_ms, post_speed, review_status, created_at)
            VALUES ('speed', 'source', 'dc2', ?, 800, 1.5, 'adopted', '2026-01-02')""",
            (str(tmp_path / "variant.wav"),),
        )
    return StudioRepository(db, paths)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["legacy", "speed", "draft", "source"]),
        ({"adopted_only": True}, ["legacy", "speed"]),
        ({"audio_kind": "take"}, ["legacy", "draft", "source"]),
        ({"audio_kind": "variant"}, ["speed"]),
        ({"audio_kind": "variant", "character_id": "c1"}, []),
        ({"character_id": "c2"}, ["speed", "source"]),
        ({"project_id": "p1"}, ["legacy", "draft"]),
        ({"exclude_project_id": "p1"}, ["speed", "source"]),
        ({"project_id": "p3"}, []),
        ({"category": "挨拶"}, ["legacy", "draft"]),
        ({"tag": "ÉC"}, ["legacy", "draft"]),
        ({"emotion": "éner"}, ["legacy", "draft"]),
        ({"review_status": "unreviewed"}, ["draft", "source"]),
        ({"preset_id": "previous"}, ["legacy"]),
        ({"preset_id": "fallback"}, ["speed", "source"]),
        ({"min_duration_ms": 800, "max_duration_ms": 1000}, ["legacy", "speed"]),
        ({"min_speed": 0.8, "max_speed": 0.8}, ["legacy"]),
        ({"min_speed": 1.5, "max_speed": 1.5}, ["speed"]),
        ({"query": "ÄUDIO"}, ["legacy"]),
        ({"query": "écho"}, ["legacy", "draft"]),
        ({"query": "warm caption"}, ["speed", "source"]),
    ],
)
def test_library_filters_and_order(library, filters, expected):
    result = library_service.search_library_audio(library, **({"adopted_only": False} | filters))
    assert [item["audio_id"] for item in result["items"]] == expected
    assert result["total"] == len(expected)


def test_only_page_checks_files_and_decodes_json(library, monkeypatch):
    checked = []
    decoded = []
    original_is_file = Path.is_file
    original_loads = library_service.loads_json

    def track_file(path):
        checked.append(path.name)
        return original_is_file(path)

    def track_json(raw, default):
        decoded.append(raw)
        return original_loads(raw, default)

    monkeypatch.setattr(Path, "is_file", track_file)
    monkeypatch.setattr(library_service, "loads_json", track_json)
    result = library_service.search_library_audio(library, offset=1, limit=1, adopted_only=False)
    assert result["total"] == 4
    assert result["categories"] == ["　挨拶\t", "返答"]
    assert len(result["items"]) == 1
    variant = result["items"][0]
    assert variant["audio_id"] == "speed"
    assert variant["file_exists"] is False
    assert variant["preset_name"] == "Fallback preset"
    assert variant["caption"] == "Warm caption"
    assert variant["speed"] == 1.5
    assert checked == ["variant.wav"]
    assert decoded == ["{}", '["Drama"]', "[]"]

    first = library_service.search_library_audio(library, offset=-5, limit=0)
    assert [item["audio_id"] for item in first["items"]] == ["legacy"]
    assert first["items"][0]["file_exists"] is True
    end = library_service.search_library_audio(library, offset=100, limit=1)
    assert end == {"total": 2, "categories": result["categories"], "items": []}
