"""Local PostgreSQL access for trusted isolated tests and diagnostic tools."""

from contextlib import contextmanager
from pathlib import Path

from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS
from astrophoto.database.postgres.cluster import Cluster
from astrophoto.database.postgres.credentials import CredentialStore
from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.library.postgres import PostgresRuntime, validate_postgres


@contextmanager
def connection(root: Path, *, admin=False, write=False):
    """Use a verified host or open a closed test library for this inspection only."""
    layout = StorageLayout(root.resolve())
    store = CredentialStore()
    identity = validate_postgres(layout)
    credentials = store.load(identity, layout.postgres)
    server = Cluster(layout.postgres, layout.postgres_logs, RUNTIME_DEFAULT_POSTGRES_SETTINGS)
    server.handle = server.status()
    runtime = None
    if not server.handle:
        runtime = PostgresRuntime(layout, store)
        runtime.open()
        server = runtime.cluster
    try:
        password = credentials.admin if admin else credentials.application
        with server.connect(password, admin=admin, database="astrophoto") as db:
            if not write:
                db.execute("SET default_transaction_read_only = on")
            yield db
    finally:
        if runtime:
            runtime.close()
