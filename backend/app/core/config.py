"""App constants and the data folder layout (see docs/DATA_SCHEMA.md, chapter 1)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app import __version__

APP_NAME = "GochamazeVox"
APP_VERSION = __version__
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766  # 0.8.x uses 8765, so both can run at the same time.

# The data folder sits next to the app folder (layout GochamazeVox\app + GochamazeVox\user-data,
# docs/STAGE7.md). Its name and the database name carry no TTS or version, so later versions keep
# using the same folder through schema migrations. 0.8.x also used "user-data": a 0.8 folder is
# recognised by its database and refused (check_not_v08_data), so the versions never mix data.
DATA_DIR_ENV = "GOCHAMAZEVOX_ITTS_V5_DATA_DIR"
DEV_ENV = "GOCHAMAZEVOX_ITTS_V5_DEV"
DATA_DIR_NAME = "user-data"
DB_FILE_NAME = "gochamazevox.sqlite3"
# Names used during 0.9 development; a database found under one of them is renamed on start.
LEGACY_DB_FILE_NAMES = ("gochamazevox-itts-v5.sqlite3",)
V08_DATABASE = Path("database") / "irodori_studio.db"


class OldVersionDataError(RuntimeError):
    """The data folder belongs to GochamazeVox 0.8 and must not be used by 0.9."""


def check_not_v08_data(data_dir: Path) -> None:
    if (data_dir / V08_DATABASE).is_file():
        raise OldVersionDataError(
            f"{data_dir} は GochamazeVox バージョン 0.8 のデータのフォルダです。0.9 はこのフォルダを使いません。"
            "アプリのフォルダを別の場所に置くか、0.8 のデータのフォルダの名前を変えてください。 / "
            f"{data_dir} is a GochamazeVox 0.8 data folder; 0.9 does not use it. "
            "Put the app folder somewhere else, or rename the 0.8 data folder."
        )


# Files every 0.8-line app folder has (0.5.1 to 0.8.5) and 0.9 never has.
V08_APP_MARKERS = (
    Path("backend") / "worker" / "irodori_worker.py",
    Path("backend") / "app" / "api" / "routers" / "dialogues.py",
)


class OldVersionAppFolderError(RuntimeError):
    """The 0.9 app was extracted over, or inside, a GochamazeVox 0.8 app folder."""


def is_v08_app_folder(folder: Path) -> bool:
    return any((folder / marker).is_file() for marker in V08_APP_MARKERS)


def check_app_folder(app_root: Path) -> None:
    """Stop before anything is written when 0.9 shares a folder with a 0.8 app (docs/STAGE7.md).

    Over a 0.8 app folder, 0.8 files are mixed in. Inside one, deleting the 0.8 folder later would also
    delete 0.9 and its data folder next to it."""
    if is_v08_app_folder(app_root):
        raise OldVersionAppFolderError(
            f"{app_root} には、GochamazeVox バージョン 0.8 のファイルが混ざっています（0.8 のアプリのフォルダに、"
            "0.9 を上書きで展開した時に起きます）。0.9 は、空の新しいフォルダに展開し直してください。0.8 のデータは"
            "そのまま残っています。 / "
            f"{app_root} contains GochamazeVox 0.8 files (0.9 was extracted over a 0.8 app folder). "
            "Extract 0.9 again into a new, empty folder. Your 0.8 data is untouched."
        )
    if is_v08_app_folder(app_root.parent):
        raise OldVersionAppFolderError(
            f"{app_root} は、GochamazeVox バージョン 0.8 のアプリのフォルダ（{app_root.parent}）の中にあります。"
            "このままでは、0.8 のフォルダを消した時に、0.9 とそのデータも一緒に消えてしまいます。"
            "0.9 は、0.8 のフォルダの外（例：C:\\Apps\\GochamazeVox\\app）に展開し直してください。 / "
            f"{app_root} is inside a GochamazeVox 0.8 app folder ({app_root.parent}). Deleting the 0.8 folder "
            "would also delete 0.9 and its data. Extract 0.9 outside the 0.8 folder "
            "(for example C:\\Apps\\GochamazeVox\\app)."
        )


def adopt_legacy_db(data_dir: Path) -> None:
    """Rename a database kept under a development-time name (with its WAL files) to DB_FILE_NAME."""
    if (data_dir / DB_FILE_NAME).exists():
        return
    for legacy in LEGACY_DB_FILE_NAMES:
        if (data_dir / legacy).is_file():
            for suffix in ("", "-wal", "-shm"):
                source = data_dir / f"{legacy}{suffix}"
                if source.exists():
                    source.rename(data_dir / f"{DB_FILE_NAME}{suffix}")
            return


def repo_root() -> Path:
    # backend/app/core/config.py -> repository root
    return Path(__file__).resolve().parents[3]


def default_data_dir() -> Path:
    configured = os.environ.get(DATA_DIR_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return (repo_root().parent / DATA_DIR_NAME).resolve()


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / DB_FILE_NAME

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def characters_dir(self) -> Path:
        return self.data_dir / "characters"

    @property
    def trials_dir(self) -> Path:
        return self.data_dir / "trials"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    def backup_destination(self, configured: str = "") -> Path:
        return (
            Path(configured).expanduser() if configured else self.data_dir.parent / f"{self.data_dir.name}-backups"
        ).resolve()

    @property
    def pre_migrate_dir(self) -> Path:
        return self.backups_dir / "pre-migrate"

    @property
    def pre_restore_dir(self) -> Path:
        return self.backups_dir / "pre-restore"

    @property
    def daily_backups_dir(self) -> Path:
        return self.backups_dir / "daily"

    @property
    def secrets_dir(self) -> Path:
        return self.data_dir / "secrets"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def run_dir(self) -> Path:
        return self.data_dir / "run"

    @property
    def frontend_dist_dir(self) -> Path:
        return repo_root() / "frontend" / "dist"

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.projects_dir,
            self.characters_dir,
            self.trials_dir,
            self.exports_dir,
            self.pre_migrate_dir,
            self.pre_restore_dir,
            self.daily_backups_dir,
            self.secrets_dir,
            self.logs_dir,
            self.cache_dir,
            self.run_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
