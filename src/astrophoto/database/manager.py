"""Independent SQLite lifecycle with explicit schema and identity checks."""

import logging
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from functools import lru_cache
from itertools import chain
from pathlib import Path
from time import monotonic

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlalchemy.dialects.sqlite import dialect

from ..core.config import sync_directory
from ..core.errors import FailureEvidence, StorageError, commit_started
from ..core.paths import rename_noreplace
from ..core.paths import checked_path
from .. import change_log
from . import catalog_models, library_models  # noqa: F401 - register the asset schema
from .equipment_models import TRIGGERS
from .models import Base

SCHEMA_REVISION = 3
logger = logging.getLogger(__name__)
EQUIPMENT_TABLES = frozenset({"equipment", "optical_trains"})
LIBRARY_TABLES = frozenset({"assets", "asset_locations", "asset_attributes", "asset_import_frames",
                            "subframe_collections", "subframes", "videos", "image_results",
                            "calibration_masters", "calibration_bindings"})
SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
SQLITE_BUSY_CODES = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


def _sqlite_failure(exc: DBAPIError | sqlite3.Error, stage: str) -> StorageError:
    original = exc.orig if isinstance(exc, DBAPIError) else exc
    # SQLite's extended result codes keep the primary result in the low byte.
    code = getattr(original, "sqlite_errorcode", 0) & 0xff
    if code in SQLITE_BUSY_CODES:
        return StorageError("STORAGE_BUSY", diagnostic=FailureEvidence(stage, "state_conflict"))
    if code in {sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_PERM}:
        return StorageError("STORAGE_UNAVAILABLE", diagnostic=FailureEvidence(stage, "read_failed"))
    if code == sqlite3.SQLITE_READONLY:
        return StorageError("STORAGE_UNAVAILABLE", diagnostic=FailureEvidence(stage, "write_failed"))
    if code == sqlite3.SQLITE_FULL:
        return StorageError("INSUFFICIENT_DISK_SPACE", diagnostic=FailureEvidence(stage, "write_failed"))
    return StorageError("DATABASE_INVALID", diagnostic=FailureEvidence(stage, "read_failed"))


def require_empty_database_target(target: Path, *, sidecars_only: bool = False) -> None:
    suffixes = SIDECAR_SUFFIXES if sidecars_only else ("", *SIDECAR_SUFFIXES)
    for suffix in suffixes:
        path = checked_path(str(target) + suffix)
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise FileExistsError(path)


def normalize_sql(value):
    return " ".join(value.split())


@lru_cache(maxsize=1)
def expected_schema():
    sqlite = dialect()
    schema = {table.name: str(CreateTable(table).compile(dialect=sqlite)) for table in Base.metadata.sorted_tables}
    schema.update({index.name: str(CreateIndex(index).compile(dialect=sqlite))
                   for table in Base.metadata.sorted_tables for index in table.indexes})
    schema.update({name: f"CREATE TRIGGER {name} {body}" for name, body in TRIGGERS.items()})
    return {name: normalize_sql(sql) for name, sql in schema.items()}


class DatabaseManager:
    def __init__(self, path: Path, *, read_only: bool = False):
        self.path = path
        self.read_only = read_only
        self.engine = create_engine(
            "sqlite://", poolclass=NullPool, creator=self._connect
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)
        self.on_library_changed = None
        self.on_equipment_changed = None

        @event.listens_for(self.sessions, "before_flush")
        def mark_library_changes(session, _context, _instances):
            for row in chain(session.new, session.dirty, session.deleted):
                table = getattr(row, "__tablename__", "")
                if table in LIBRARY_TABLES or (table == "library_records" and row.kind == "import_group"):
                    session.info["library_changed"] = True
                if table in EQUIPMENT_TABLES:
                    session.info["equipment_changed"] = True

        @event.listens_for(self.sessions, "do_orm_execute")
        def mark_bulk_changes(state):
            if state.is_update or state.is_delete or state.is_insert:
                table = getattr(getattr(state.statement, "table", None), "name", None)
                if table in LIBRARY_TABLES:
                    state.session.info["library_changed"] = True
                if table in EQUIPMENT_TABLES:
                    state.session.info["equipment_changed"] = True

        @event.listens_for(self.engine, "connect")
        def configure(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=3000")
            connection.execute("PRAGMA synchronous=FULL")

    def _connect(self):
        path = checked_path(self.path)
        if path.stat().st_nlink != 1:
            raise StorageError("RECOVERY_REQUIRED")
        mode = "ro" if self.read_only else "rw"
        return sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True, timeout=3, check_same_thread=False)

    def _check_sidecars(self, stage: str):
        for suffix in SIDECAR_SUFFIXES:
            sidecar = checked_path(str(self.path) + suffix)
            if sidecar.exists() and sidecar.stat().st_nlink != 1:
                raise StorageError("RECOVERY_REQUIRED", "Unsafe database sidecar",
                                   diagnostic=FailureEvidence(stage, "store_path_unsafe"))

    @staticmethod
    def _require_schema_revision(revision, stage: str):
        if revision != SCHEMA_REVISION:
            raise StorageError(
                "DEV_SCHEMA_RESET_REQUIRED",
                "Unsupported asset database schema. Start AstroPhoto with a new Data Root.",
                details={"schema": revision, "expected_schema": SCHEMA_REVISION},
                diagnostic=FailureEvidence(stage, "store_schema_invalid"),
            )

    def _check_existing_revision(self, path, *, creating):
        # The host holds its Data Root lock. A normal read-only connection
        # includes committed WAL transactions when inspecting the revision.
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
            objects = connection.execute(
                "SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if not objects and creating:
                return
            self._require_schema_revision(connection.execute("PRAGMA user_version").fetchone()[0], "open_asset_database")

    def initialize(self, instance_id: str, *, creating: bool) -> None:
        path = checked_path(self.path)
        existing = path.exists()
        if not existing and not creating:
            raise StorageError("RECOVERY_REQUIRED", "Asset database missing or unsafe",
                               diagnostic=FailureEvidence("open_asset_database", "read_failed"))
        if existing and path.stat().st_nlink != 1:
            raise StorageError("RECOVERY_REQUIRED", "Asset database missing or unsafe",
                               diagnostic=FailureEvidence("open_asset_database", "store_path_unsafe"))
        self._check_sidecars("open_asset_database")
        try:
            if existing:
                self._check_existing_revision(path, creating=creating)
            else:
                with path.open("xb"):
                    pass
            with self.engine.connect() as connection:
                if connection.exec_driver_sql("PRAGMA quick_check").scalars().all() != ["ok"]:
                    raise StorageError("DATABASE_INVALID",
                                       diagnostic=FailureEvidence("open_asset_database", "read_failed"))
                revision = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
                if revision == 0 and creating and not inspect(connection).get_table_names():
                    fresh = True
                else:
                    fresh = False
                    self._require_schema_revision(revision, "open_asset_database")
                    self._check_schema(connection, "open_asset_database")
                    identity = connection.exec_driver_sql(
                        "SELECT instance_id FROM storage_identity WHERE id=1"
                    ).scalar()
                    if identity != instance_id:
                        raise StorageError("RECOVERY_REQUIRED", "Database belongs to another instance",
                                           diagnostic=FailureEvidence("open_asset_database", "state_conflict"))
                actual_mode = connection.exec_driver_sql("PRAGMA journal_mode=WAL").scalar_one()
                if actual_mode.lower() != "wal":
                    raise StorageError("WAL_UNAVAILABLE",
                                       diagnostic=FailureEvidence("open_asset_database", "write_failed"))
                connection.commit()
                if fresh:
                    connection.exec_driver_sql("BEGIN IMMEDIATE")
                    Base.metadata.create_all(connection)
                    for name, body in TRIGGERS.items():
                        connection.exec_driver_sql(f"CREATE TRIGGER {name} {body}")
                    connection.exec_driver_sql(f"PRAGMA user_version={SCHEMA_REVISION}")
                    connection.exec_driver_sql("INSERT INTO storage_identity VALUES (1, ?)", (instance_id,))
                    self._check_schema(connection, "open_asset_database")
                if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                    raise StorageError("DATABASE_INVALID",
                                       diagnostic=FailureEvidence("open_asset_database", "read_failed"))
                if fresh:
                    connection.commit()
        except (DBAPIError, sqlite3.Error) as exc:
            raise _sqlite_failure(exc, "open_asset_database") from exc

    @staticmethod
    def _check_schema(connection, stage: str):
        schema = dict(connection.exec_driver_sql(
            "SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL"
        ).all())
        if any(normalize_sql(schema.get(name, "")) != sql for name, sql in expected_schema().items()):
            raise StorageError("DEV_SCHEMA_RESET_REQUIRED", "Asset database does not match the current schema",
                               diagnostic=FailureEvidence(stage, "store_schema_invalid"))

    @contextmanager
    def session(self, *, transaction=None):
        with self.sessions() as session:
            with session.begin():
                if transaction is not None:
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE" if transaction == "write" else "BEGIN")
                yield session
                if transaction == "write" and commit_started.get() is False:
                    commit_started.set(True)
            change_log.publish(session)
            if session.info.get("equipment_changed") and self.on_equipment_changed is not None:
                try:
                    self.on_equipment_changed()
                except Exception:
                    logger.exception("Could not publish equipment change notification")
            if session.info.get("library_changed") and self.on_library_changed is not None:
                try:
                    self.on_library_changed()
                except Exception:
                    logger.exception("Could not publish library change notification")

    def health(self, *, instance_id: str | None = None, require_wal: bool = True) -> dict:
        if not self.path.is_file():
            raise StorageError("DATABASE_INVALID",
                               diagnostic=FailureEvidence("check_asset_database", "read_failed"))
        if instance_id is not None:
            self._check_sidecars("check_asset_database")
        try:
            with self.engine.connect() as conn:
                revision = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
                self._require_schema_revision(revision, "check_asset_database")
                self._check_schema(conn, "check_asset_database")
                identity = conn.exec_driver_sql("SELECT instance_id FROM storage_identity WHERE id=1").scalar()
                if identity is None or (instance_id is not None and identity != instance_id):
                    raise StorageError("RECOVERY_REQUIRED", "Database belongs to another instance",
                                       diagnostic=FailureEvidence("check_asset_database", "state_conflict"))
                if instance_id is not None and (conn.exec_driver_sql("PRAGMA quick_check").scalars().all() != ["ok"]
                                                or conn.exec_driver_sql("PRAGMA foreign_key_check").first() is not None):
                    raise StorageError("DATABASE_INVALID",
                                       diagnostic=FailureEvidence("check_asset_database", "read_failed"))
                mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar_one()
                foreign_keys = bool(conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one())
                if require_wal and mode.lower() != "wal":
                    raise StorageError("WAL_UNAVAILABLE",
                                       diagnostic=FailureEvidence("check_asset_database", "write_failed"))
                if not foreign_keys:
                    raise StorageError("DATABASE_INVALID",
                                       diagnostic=FailureEvidence("check_asset_database", "state_conflict"))
                return {"assets": "ready", "schema": revision, "journal_mode": mode, "foreign_keys": foreign_keys,
                        "knowledge": "not_initialized", "memory": "not_initialized"}
        except (DBAPIError, sqlite3.Error) as exc:
            raise _sqlite_failure(exc, "check_asset_database") from exc

    @contextmanager
    def backup_snapshot(self, target: Path):
        """Stage a consistent SQLite snapshot on the target volume."""
        target = checked_path(target)
        last_progress = monotonic()

        def check_progress(status, _remaining, _total):
            nonlocal last_progress
            if status not in SQLITE_BUSY_CODES:
                last_progress = monotonic()
            elif monotonic() - last_progress >= 3:
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("backup_asset_database", "state_conflict"))

        with tempfile.TemporaryDirectory(prefix=".assets-backup-", dir=target.parent) as directory:
            staging = Path(directory) / target.name
            try:
                with closing(self._connect()) as source, closing(sqlite3.connect(staging)) as copy:
                    source.backup(copy, pages=256, progress=check_progress)
                    if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                        raise StorageError("DATABASE_INVALID",
                                           diagnostic=FailureEvidence("backup_asset_database", "read_failed"))
                    if copy.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                        raise StorageError("WAL_UNAVAILABLE",
                                           diagnostic=FailureEvidence("backup_asset_database", "write_failed"))
            except sqlite3.Error as exc:
                raise _sqlite_failure(exc, "backup_asset_database") from exc
            yield staging

    def backup(self, target: Path) -> None:
        require_empty_database_target(target)
        with self.backup_snapshot(target) as staging:
            require_empty_database_target(target)
            rename_noreplace(staging, target)
            sync_directory(target.parent)

