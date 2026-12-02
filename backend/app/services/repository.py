"""Compatibility facade composing aggregate SQLite repositories into `StudioRepository`.

Aggregate implementations live under `app.services.repositories`:
- `mappers.py`: SQLite row-to-dict mappers
- `common.py`: shared DB/conversion helpers
- `settings_repo.py`: app settings & portable export/import
- `project_repo.py`: projects CRUD & portable JSON export/import/duplicate
- `character_preset_repo.py`: characters, presets, local bootstrap, portable preset JSON
- `dialogue_repo.py`: dialogues, M:N dialogue_characters, bulk edit, effective config resolution
- `take_variant_repo.py`: audio takes & FFmpeg non-destructive audio variants
- `dictionary_repo.py`: dictionaries, entries, assignments, 6-tier rules, reading overrides
- `import_meta_repo.py`: import_mappings & import_sources
"""
from __future__ import annotations

from app.core.config import AppPaths
from app.db.database import Database
from app.services.repositories.character_preset_repo import CharacterPresetRepositoryMixin
from app.services.repositories.dialogue_repo import DialogueRepositoryMixin
from app.services.repositories.dictionary_repo import DictionaryRepositoryMixin
from app.services.repositories.import_meta_repo import ImportMetaRepositoryMixin
from app.services.repositories.mappers import (
    coerce_bool as _coerce_bool,
)
from app.services.repositories.mappers import (
    row_to_character as _row_to_character,
)
from app.services.repositories.mappers import (
    row_to_dc as _row_to_dc,
)
from app.services.repositories.mappers import (
    row_to_dialogue as _row_to_dialogue,
)
from app.services.repositories.mappers import (
    row_to_job as _row_to_job,
)
from app.services.repositories.mappers import (
    row_to_preset as _row_to_preset,
)
from app.services.repositories.mappers import (
    row_to_project as _row_to_project,
)
from app.services.repositories.mappers import (
    row_to_take as _row_to_take,
)
from app.services.repositories.mappers import (
    row_to_variant as _row_to_variant,
)
from app.services.repositories.project_repo import ProjectRepositoryMixin
from app.services.repositories.quick_repo import QuickGenerationRepositoryMixin
from app.services.repositories.settings_repo import SettingsRepositoryMixin
from app.services.repositories.take_variant_repo import TakeVariantRepositoryMixin


class StudioRepository(
    SettingsRepositoryMixin,
    ProjectRepositoryMixin,
    CharacterPresetRepositoryMixin,
    DialogueRepositoryMixin,
    TakeVariantRepositoryMixin,
    DictionaryRepositoryMixin,
    ImportMetaRepositoryMixin,
    QuickGenerationRepositoryMixin,
):
    """Unified SQLite repository facade preserving the v0.5.0 public contract."""

    def __init__(self, db: Database, paths: AppPaths) -> None:
        self.db = db
        self.paths = paths


__all__ = [
    "StudioRepository",
    "_coerce_bool",
    "_row_to_character",
    "_row_to_dc",
    "_row_to_dialogue",
    "_row_to_job",
    "_row_to_preset",
    "_row_to_project",
    "_row_to_take",
    "_row_to_variant",
]
