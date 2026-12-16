"""Check live work and database recovery eligibility before rebuilding a data root."""

from pathlib import Path
from typing import Literal

from sqlalchemy import select

from ..core.errors import FailureEvidence, StorageError
from ..database.manager import SIDECAR_SUFFIXES
from ..database.models import StorageOperation
from .config import load_storage_settings
from .initializer import DATABASE_FILE, DATABASE_RECOVERY_GUARD, load_manifest
from .locations import TERMINAL, check_idle_workspace_writes
from .paths import checked_path
from .root_rebuild import rebuild_record_path

ResetStep = Literal["preparing", "backing_up", "rebuilding", "completed", "failed"]


def require_idle(storage) -> None:
    """Refuse a reset while the live database still has active work."""
    with storage.db.session() as session:
        check_idle_workspace_writes(session)
        active = list(session.scalars(select(StorageOperation)
                                      .where(StorageOperation.kind == "import", StorageOperation.phase.not_in(TERMINAL))
                                      .order_by(StorageOperation.id).limit(100)))
    if active:
        raise StorageError("STORAGE_BUSY", "Finish or recover active storage jobs before resetting",
                           details={"active_operations": [
                               {"id": row.id, "kind": row.kind, "phase": row.phase} for row in active]},
                           diagnostic=FailureEvidence("reset_storage", "state_conflict"))


def recovery_hints(root: Path) -> dict:
    """Describe a Data Root that cannot be opened right now.

    ``database_recovery_available`` is true only when the restore route can act
    immediately: the database and its sidecars are absent, the settings file is
    valid or safely absent, the manifest is initialized, and neither a database
    recovery guard nor a reset journal is pending.
    """
    try:
        load_storage_settings(root)
        invalid = False
    except StorageError:
        invalid = not _missing(root / "config/settings.json")
    return {
        "config_invalid": invalid,
        "database_recovery_available": not invalid and _database_absent(root)
        and _missing(root / DATABASE_RECOVERY_GUARD) and _missing(rebuild_record_path(root))
        and _initialized(root),
    }


def _missing(path: Path) -> bool:
    try:
        checked_path(path).lstat()
    except FileNotFoundError:
        return True
    except (OSError, StorageError):
        return False
    return False


def _database_absent(root: Path) -> bool:
    target = str(root / DATABASE_FILE)
    return all(_missing(Path(target + suffix)) for suffix in ("", *SIDECAR_SUFFIXES))


def _initialized(root: Path) -> bool:
    try:
        return load_manifest(root)["initialized"]
    except StorageError:
        return False
