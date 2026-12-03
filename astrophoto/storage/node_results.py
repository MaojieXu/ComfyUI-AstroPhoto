"""Current file and folder outputs owned by one workflow node scope."""

import logging
import threading
from contextlib import contextmanager
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, mkdtemp
from uuid import UUID

from ..core.errors import StorageError
from .paths import checked_path, retry_windows_file_operation, safe_join_workspace

logger = logging.getLogger(__name__)
RESULT_DIRECTORIES = ("outputs", "previews")


class NodeResultStore:
    def __init__(self, data_root):
        self.root = checked_path(data_root / "runtime/cache/nodes")
        self.lock = threading.RLock()
        self.retired = set()

    def for_scope(self, scope):
        try:
            if str(UUID(scope)) == scope:
                return NodeResults(checked_path(self.root / scope), self, scope)
        except (TypeError, ValueError, AttributeError):
            pass
        raise StorageError("INVALID_REQUEST", "Invalid node result scope")

    def retire(self, scope):
        results = self.for_scope(scope)
        with self.lock:
            self.retired.add(scope)
            results.clear()
            results.remove_empty()

    def check_active(self, scope):
        if scope in self.retired:
            raise StorageError("OPERATION_CANCELLED")

    def recover(self):
        if not self.root.is_dir():
            return
        for entry in self.root.iterdir():
            try:
                results = self.for_scope(entry.name)
            except StorageError:
                continue
            try:
                if results.root.is_dir():
                    results.clear()
                    for child in results.root.iterdir():
                        if child.name.startswith(("working-", "retired-")):
                            rmtree(checked_path(child))
                    if not any(results.root.iterdir()):
                        results.root.rmdir()
            except (OSError, StorageError):
                logger.warning("Could not recover node cache %s", entry.name, exc_info=True)


class NodeResults:
    def __init__(self, root, store, scope):
        self.root = root
        self.store = store
        self.scope = scope

    @contextmanager
    def prepare(self, *, temporary_directory=TemporaryDirectory):
        with self.store.lock:
            self.store.check_active(self.scope)
            self.root.mkdir(parents=True, exist_ok=True)
            temporary = temporary_directory(prefix="working-", dir=self.root)
        try:
            with temporary as path:
                yield path
        finally:
            with self.store.lock:
                if self.scope in self.store.retired:
                    self.remove_empty()

    def remove_empty(self):
        try:
            self.root.rmdir()
        except FileNotFoundError:
            pass
        except OSError:
            if self.root.exists() and not any(self.root.iterdir()):
                raise

    @staticmethod
    def output(root: Path, port: str, filename: str | None = None):
        if "/" in port or (filename is not None and "/" in filename):
            raise StorageError("INVALID_RELATIVE_KEY")
        folder = safe_join_workspace(root, f"outputs/{port}")
        return safe_join_workspace(folder, filename) if filename is not None else folder

    @staticmethod
    def preview(root: Path, filename: str):
        if "/" in filename:
            raise StorageError("INVALID_RELATIVE_KEY")
        return safe_join_workspace(root, f"previews/{filename}")

    def publish(self, staging: Path, *, files=(), folders=()):
        """Replace the complete set. The caller serializes publication and reads."""
        with self.store.lock:
            self.store.check_active(self.scope)
            return self._publish(staging, files=files, folders=folders, names=RESULT_DIRECTORIES)

    def publish_previews(self, staging: Path, *, files):
        with self.store.lock:
            self.store.check_active(self.scope)
            return self._publish(staging, files=files, names=("previews",))

    def publish_version(self, staging: Path, version: str):
        """Install a complete result whose path stays valid until its owner releases it."""
        with self.store.lock:
            self.store.check_active(self.scope)
            staging = checked_path(staging)
            if staging.parent != self.root or not staging.name.startswith("working-"):
                raise StorageError("INVALID_STORAGE_PATH")
            destination = safe_join_workspace(self.root, f"versions/{version}")
            destination.parent.mkdir(exist_ok=True)
            if destination.exists():
                raise StorageError("OBJECT_CONFLICT")
            prepared = safe_join_workspace(staging, "version")
            retry_windows_file_operation(lambda: prepared.rename(destination))
            return destination

    def discard_version(self, version: str):
        with self.store.lock:
            path = safe_join_workspace(self.root, f"versions/{version}")
            if path.is_dir():
                rmtree(path)

    def _publish(self, staging: Path, *, files=(), folders=(), names):
        staging = checked_path(staging)
        if staging.parent != self.root or not staging.name.startswith("working-"):
            raise StorageError("INVALID_STORAGE_PATH")
        if (any(not checked_path(path).is_relative_to(staging) or not path.is_file() for path in files)
                or any(not checked_path(path).is_relative_to(staging) or not path.is_dir() for path in folders)):
            raise StorageError("SOURCE_NOT_FOUND", "Required node output was not produced")
        directories = [
            (checked_path(self.root / name), checked_path(staging / name))
            for name in names
        ]
        retired = Path(mkdtemp(prefix="retired-", dir=self.root))
        installed = []
        moved = []
        try:
            for current, prepared in directories:
                name = current.name
                if current.exists():
                    retry_windows_file_operation(lambda: current.rename(retired / name))
                    moved.append(name)
                if prepared.exists():
                    retry_windows_file_operation(lambda: prepared.rename(current))
                    installed.append(name)
        except OSError:
            for name in reversed(installed):
                retry_windows_file_operation(lambda: (self.root / name).rename(staging / name))
            for name in reversed(moved):
                retry_windows_file_operation(lambda: (retired / name).rename(self.root / name))
            retired.rmdir()
            raise
        self._discard_retired(retired)

    @staticmethod
    def _discard_retired(retired):
        try:
            rmtree(retired)
        except OSError:
            logger.warning("Could not clean retired node results %s", retired, exc_info=True)

    def clear(self):
        for name in (*RESULT_DIRECTORIES, "versions"):
            path = checked_path(self.root / name)
            if path.is_dir():
                rmtree(path)
