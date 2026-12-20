from __future__ import annotations

import secrets
from dataclasses import dataclass, field

from fastapi import Request

from app.core.config import AppPaths
from app.db.database import Database
from app.services.events import EventBus
from app.services.generation_service import GenerationService
from app.services.line_service import LineService
from app.services.settings_service import SettingsService
from app.services.setup_files import Profile
from app.services.sync_service import SyncService
from app.services.task_exchange import TaskExchange
from colab_runner.runner import ColabRunner


@dataclass
class Container:
    paths: AppPaths
    db: Database
    settings: SettingsService
    bus: EventBus
    generation: GenerationService
    sync: SyncService
    lines: LineService
    exchange: TaskExchange
    colab: ColabRunner
    setup_profile: Profile | None = None
    production_instance: str = field(default_factory=lambda: secrets.token_hex(16))


def get_container(request: Request) -> Container:
    return request.app.state.container
