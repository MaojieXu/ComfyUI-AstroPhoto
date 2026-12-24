"""Own the PostgreSQL instance and validate the application schema before publication."""

import os
import shutil
import stat
from pathlib import Path
from uuid import UUID, uuid4

from filelock import FileLock

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from ...core.filesystem.operations import read_json_document, rename_without_replacement, write_atomic_json
from ...core.filesystem.paths import resolve_checked_path
from ...database.engine import Endpoint, create_database_engine
from ...database.postgres.cluster import Cluster
from ...database.postgres.credentials import CredentialStore
from ...database.schema import create_database, validate_database
from .layout import StorageLayout, acquire_root, can_initialize

IDENTITY_MAX_BYTES = 1024


def read_identity(layout: StorageLayout) -> str:
    """Check the library identifier without opening any database."""
    identity = resolve_checked_path(layout.identity)
    if identity.stat().st_nlink != 1:
        raise ValueError("Shared identity file")
    data = read_json_document(identity, maximum_document_bytes=IDENTITY_MAX_BYTES)
    value = data.get("instance_id")
    if set(data) != {"instance_id"} or not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid storage identity")
    return value


def validate_postgres(layout: StorageLayout, settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS) -> str:
    """Inspect static identity and major version without launching the server."""
    layout.check_volume()
    identity = read_identity(layout)
    version = resolve_checked_path(layout.postgres / "PG_VERSION")
    control = resolve_checked_path(layout.postgres / "global" / "pg_control")
    if not resolve_checked_path(layout.postgres_logs).is_dir() or not control.is_file():
        raise ValueError("Invalid PostgreSQL layout")
    if version.read_bytes().strip() != str(settings.major).encode():
        raise ValueError("Unsupported PostgreSQL version")
    return identity


def _discard_stage(stage: StorageLayout) -> None:
    """Remove only a stopped, credential-bound staging tree without links."""
    folder = resolve_checked_path(stage.database)
    allowed = {"postgres", "logs", "launch", "identity.json"}
    if stage.staging is None or any(item.name not in allowed for item in folder.iterdir()):
        raise ValueError("Unexpected staging contents")
    if stage.identity.exists() and read_identity(stage) != str(stage.staging):
        raise ValueError("Unexpected staging identity")
    for parent, directories, files in os.walk(folder):
        for name in directories + files:
            if (Path(parent) / name).lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Unexpected link in staging directory")
    shutil.rmtree(folder)


class PostgresRuntime:
    """Manage an isolated library from acquisition to confirmed shutdown."""

    def __init__(
        self, layout: StorageLayout, store: CredentialStore, settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS
    ):
        """Configure one exclusive root with user-scoped credentials."""
        self.layout = layout
        self.store = store
        self.settings = settings
        self.cluster: Cluster | None = None
        self._lock: FileLock | None = None

    def _recover_stage(self) -> None:
        """Retire only our recorded staging process, never scan or delete adjacent roots."""
        root = self.layout.root
        identity = self.store.interrupted(root)
        if identity is None:
            return
        stage = StorageLayout(root, UUID(identity))
        if not resolve_checked_path(stage.database).exists():
            if validate_postgres(self.layout, self.settings) != identity:
                raise ValueError("Missing staging directory")
            self.store.load(identity, self.layout.postgres)
            self.store.pending(root).unlink()
            return
        self.store.load(identity, stage.postgres)
        self.cluster = Cluster(stage.postgres, stage.postgres_logs, self.settings)
        self.cluster.recover()
        self.cluster = None
        _discard_stage(stage)
        self.store.discard_unpublished(root, identity)

    def _initialize(self) -> None:
        """Initialize a sibling, shut it down and publish without replacing any files."""
        root = self.layout.root
        root.mkdir(exist_ok=True)
        stage_id = uuid4()
        identity = str(stage_id)
        stage = StorageLayout(root, stage_id)
        stage.database.mkdir()
        stage.postgres.mkdir()
        stage.postgres_logs.mkdir()
        credentials = self.store.create(identity, stage.postgres)
        self.cluster = Cluster(stage.postgres, stage.postgres_logs, self.settings)
        self.store.remember(root, identity)
        self.cluster.initialize(credentials.admin)
        self.cluster.start()
        self.cluster.bootstrap(credentials)
        create_database(Endpoint(self.cluster.handle.port, credentials.admin, "postgres", postgres=self.settings), identity)
        self.cluster.stop()
        self.cluster = None
        write_atomic_json(stage.identity, {"instance_id": identity}, should_replace_destination=False)
        validate_postgres(stage, self.settings)
        if not can_initialize(self.layout):
            raise ValueError("The target directory changed during initialization")
        rename_without_replacement(resolve_checked_path(stage.database), resolve_checked_path(self.layout.database))
        self.store.pending(root).unlink()

    def open(self) -> tuple[str, Endpoint]:
        """Publish readiness only after application authentication succeeds."""
        if self._lock is not None:
            raise RuntimeError("Already open")
        self._lock = acquire_root(self.layout)
        try:
            self._recover_stage()
            if can_initialize(self.layout):
                self._initialize()
            identity = validate_postgres(self.layout, self.settings)
            credentials = self.store.load(identity, self.layout.postgres)
            self.cluster = Cluster(self.layout.postgres, self.layout.postgres_logs, self.settings)
            self.cluster.recover()
            handle = self.cluster.start()
            endpoint = Endpoint(handle.port, credentials.application, postgres=self.settings)
            engine = create_database_engine(endpoint, read_only=True)
            try:
                validate_database(engine, identity)
            finally:
                engine.dispose()
            return identity, endpoint
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Retain the lock if shutdown cannot be confirmed."""
        if self.cluster:
            self.cluster.stop()
            self.cluster = None
        if self._lock:
            self._lock.release()
            self._lock = None
