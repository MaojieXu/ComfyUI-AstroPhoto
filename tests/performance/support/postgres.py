"""Production PostgreSQL lifecycle for benchmark operations."""

import os
import shutil
from pathlib import Path
from uuid import uuid4

from astrophoto.database import Database
from astrophoto.database.postgres.credentials import CredentialStore
from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.library.postgres import PostgresRuntime


class BenchmarkDatabase(Database):
    """Own a real server separately from any temporary media directory."""

    def __init__(self, **kwargs):
        """Create a private benchmark cluster with separate credentials."""
        self.root = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True) / f"astrophoto-bench-{uuid4().hex}"
        self.root.mkdir()
        self.created = self.root.lstat()
        self.server = PostgresRuntime(StorageLayout(self.root / "library"), CredentialStore(self.root / "keys"))
        self.options = kwargs
        try:
            self._connect()
        except BaseException:
            self.server.close()
            self._cleanup()
            raise

    def _connect(self):
        """Open the same library on a fresh local port."""
        identity, self.endpoint = self.server.open()
        super().__init__(self.endpoint, instance_id=identity, **self.options)

    def suspend(self):
        """Close pools and server, retaining the benchmark for a reopen measurement."""
        super().close()
        self.server.close()

    def reopen(self):
        """Reopen persisted state without resetting the measured data."""
        self._connect()
        return self

    def _cleanup(self):
        """Remove only the verified temporary directory after confirmed shutdown."""
        if self.root.resolve(strict=True) != self.root or not os.path.samestat(self.created, self.root.lstat()):
            raise RuntimeError("Benchmark root replaced")
        if list(self.root.rglob("postmaster.pid")):
            raise RuntimeError("Benchmark still running")
        shutil.rmtree(self.root)

    def close(self):
        """Finish the benchmark and dispose of its isolated files."""
        if self.root.exists():
            self.suspend()
            self._cleanup()
