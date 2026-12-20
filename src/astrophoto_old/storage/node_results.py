"""Current file and folder outputs owned by one workflow node scope."""

import hashlib
import logging
import os
import re
import stat
import threading
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, mkdtemp
from uuid import UUID, uuid4

from ..core.config import write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from .manager import fingerprint
from .paths import checked_path, retry_windows_file_operation, safe_join_workspace

logger = logging.getLogger(__name__)
OUTPUT_DIRECTORY = "outputs"
RESULT_DIRECTORIES = (OUTPUT_DIRECTORY, "previews")
# Caller-supplied per-instance tokens carry no workflow identity, so they get a namespace of their
# own that can never collide with the wf-* workflow directories.
EXPLICIT_SCOPES = "explicit"
WORKFLOW_PREFIX = "wf-"
TAB_PREFIX = "tab-"
NODE_PREFIX = "node-"
EXECUTION_TOKEN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ENCODED_NAME_LENGTH = 66
LITERAL_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-_")
WORKFLOW_NAME = re.compile(rf"(?:{WORKFLOW_PREFIX}|{TAB_PREFIX})[a-z0-9%._-]{{1,{ENCODED_NAME_LENGTH}}}")
NODE_NAME = re.compile(rf"{NODE_PREFIX}[a-z0-9%._-]{{1,{ENCODED_NAME_LENGTH}}}")


@dataclass(frozen=True, slots=True)
class NodeResultLease:
    path: Path
    fingerprint: tuple[int, ...]


def node_scope(workflow_id, node_execution_id) -> str:
    """Cache scope of one node execution, keyed by workflow and complete execution identity."""
    workflow = _encoded_identity(workflow_id, "workflow id")
    node = _encoded_identity(node_execution_id, "node execution id")
    return f"{WORKFLOW_PREFIX}{workflow}/{NODE_PREFIX}{node}"


def tab_node_scope(tab_id: str, node_execution_id: str | int) -> str:
    """Locate one node within the lifetime of a ComfyUI workflow tab."""
    if not EXECUTION_TOKEN.fullmatch(tab_id):
        raise StorageError("INVALID_REQUEST", "Invalid workflow tab identity")
    node = _encoded_identity(node_execution_id, "node execution id")
    return f"{TAB_PREFIX}{tab_id}/{NODE_PREFIX}{node}"


def _encoded_identity(value, label: str) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not value:
        raise StorageError("INVALID_REQUEST", f"A node result scope needs a {label}")
    return _encoded_name(value)


def _encoded_name(value: str) -> str:
    """Encode one identity as a Windows-safe directory name that survives case folding."""
    last = len(value) - 1
    encoded = "".join(
        char if char in LITERAL_NAME_CHARS or (char == "." and 0 < index < last)
        else "".join(f"%{byte:02x}" for byte in char.encode("utf-8", "surrogatepass"))
        for index, char in enumerate(value)
    )
    if len(encoded) <= ENCODED_NAME_LENGTH:
        return encoded
    # Percent escapes always start with a hex digit, so literal IDs cannot produce %h.
    return "%h" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()


def node_cache_bytes(root: Path) -> int:
    """Count files in the node namespace, including staging and leased versions."""
    total = 0
    try:
        workflows = list(root.iterdir())
    except FileNotFoundError:
        return 0
    for workflow in workflows:
        explicit = workflow.name == EXPLICIT_SCOPES
        if not explicit and not WORKFLOW_NAME.fullmatch(workflow.name):
            continue
        try:
            if not checked_path(workflow).is_dir():
                continue
            for node in workflow.iterdir():
                pattern = EXECUTION_TOKEN if explicit else NODE_NAME
                if pattern.fullmatch(node.name):
                    total += _directory_bytes(node)
        except FileNotFoundError:
            continue
        except StorageError as exc:
            if exc.code != "INVALID_STORAGE_PATH":
                raise
    return total


def _directory_bytes(path: Path) -> int:
    try:
        info = path.lstat()
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return 0
        if stat.S_ISDIR(info.st_mode):
            return sum(_directory_bytes(child) for child in path.iterdir())
        if stat.S_ISREG(info.st_mode):
            return info.st_size
    except FileNotFoundError:
        pass
    return 0


class NodeResultStore:
    def __init__(self, data_root, *, budget=None):
        self.root = checked_path(data_root / "runtime/cache")
        self.budget = budget or (lambda _required: nullcontext())
        self.lock = threading.RLock()
        self.retired = set()
        self._published = {}
        self._formal = {}
        self._readers = {}
        self._pending_deletion = {}
        self._tab_owners: dict[str, str] = {}
        self._tab_nodes: dict[str, set[str]] = {}
        self._page_revisions: dict[str, int] = {}
        self._users: dict[str, int] = {}
        self._execution_heads: dict[str, Path] = {}
        self._execution_readers: dict[Path, int] = {}
        self._execution_writers: dict[str, str] = {}
        self.preview_entries: dict[tuple[str, str], tuple] = {}
        self.preview_retire = None
        self._closing = False

    def _relative_scope(self, scope):
        """Normalize a scope token to the cache-relative path that owns it."""
        parts = scope.split("/") if isinstance(scope, str) else ()
        if len(parts) == 2 and WORKFLOW_NAME.fullmatch(parts[0]) and NODE_NAME.fullmatch(parts[1]):
            return scope
        if len(parts) == 2 and parts[0] == EXPLICIT_SCOPES and EXECUTION_TOKEN.fullmatch(parts[1]):
            return scope
        if len(parts) == 1 and EXECUTION_TOKEN.fullmatch(parts[0]):
            return f"{EXPLICIT_SCOPES}/{parts[0]}"
        raise StorageError("INVALID_REQUEST", "Invalid node result scope")

    def for_scope(self, scope):
        relative = self._relative_scope(scope)
        return NodeResults(checked_path(self.root.joinpath(*relative.split("/"))), self, relative)

    def sync_page(self, page: str, revision: int, tabs: dict[str, list[str] | None]) -> None:
        """Reconcile open tabs and loaded node identities for one browser document."""
        with self.lock:
            if self._closing:
                raise StorageError("OPERATION_CANCELLED")
            if revision <= self._page_revisions.get(page, -1):
                return
            prefixes = {TAB_PREFIX + tab_id for tab_id in tabs}
            for prefix in prefixes:
                existing = self._tab_owners.get(prefix)
                if existing is not None and (existing != page or prefix not in self._tab_nodes):
                    raise StorageError("INVALID_REQUEST", "Workflow tab identity is already assigned")
            for tab_id, node_ids in tabs.items():
                previous = self._tab_nodes.get(TAB_PREFIX + tab_id, set())
                nodes = previous if node_ids is None else {tab_node_scope(tab_id, node_id) for node_id in node_ids}
                if any(scope in self.retired and (self._users.get(scope) or
                       any(owner == scope for owner, _ in self._readers)) for scope in nodes - previous):
                    raise StorageError("OPERATION_CANCELLED")
            for prefix, owner in list(self._tab_owners.items()):
                if owner == page and prefix not in prefixes:
                    self._retire_tab(prefix)
            for tab_id, node_ids in tabs.items():
                prefix = TAB_PREFIX + tab_id
                self._tab_owners[prefix] = page
                previous = self._tab_nodes.get(prefix, set())
                nodes = previous if node_ids is None else {tab_node_scope(tab_id, node_id) for node_id in node_ids}
                # Keep the tab directory even when its canvas is empty.
                checked_path(self.root / prefix).mkdir(parents=True, exist_ok=True)
                self._tab_nodes[prefix] = nodes
                for scope in previous - nodes:
                    self.retire(scope)
                for scope in nodes:
                    if scope in self.retired:
                        self._finish_retirement(scope)
                    else:
                        self.for_scope(scope).root.mkdir(exist_ok=True)
            self._page_revisions[page] = revision

    def close_page(self, page: str) -> None:
        """Retire only the tabs registered to the previous browser document."""
        with self.lock:
            self._page_revisions.pop(page, None)
            for prefix, owner in list(self._tab_owners.items()):
                if owner == page:
                    self._retire_tab(prefix)

    def _retire_tab(self, prefix: str) -> None:
        self._tab_owners.pop(prefix, None)
        for scope in self._tab_nodes.pop(prefix, ()):
            self.retire(scope)
        directory = checked_path(self.root / prefix)
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()

    def retire(self, scope):
        scope = self._relative_scope(scope)
        with self.lock:
            self.retired.add(scope)
            self._finish_retirement(scope)

    def _finish_retirement(self, scope: str) -> None:
        if self._users.get(scope) or any(owner == scope for owner, _ in self._readers):
            return
        results = self.for_scope(scope)
        for key in tuple(self.preview_entries):
            if key[0] == scope:
                del self.preview_entries[key]
        results.clear()
        results.remove_empty()
        if scope in self._tab_nodes.get(scope.split("/", 1)[0], ()):
            results.root.mkdir(parents=True, exist_ok=True)
            self.retired.remove(scope)
        elif scope.startswith(TAB_PREFIX):
            self.retired.discard(scope)

    def check_active(self, scope):
        scope = self._relative_scope(scope)
        if self._closing:
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("check_result_scope", "storage_closing"))
        if scope in self.retired:
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("check_result_scope", "result_scope_retired"))
        if scope.startswith(TAB_PREFIX) and scope not in self._tab_nodes.get(scope.split("/", 1)[0], ()):
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("check_result_scope", "result_tab_not_active"))

    @contextmanager
    def use(self, scope: str) -> Iterator[None]:
        """Defer deletion while a producer or consumer holds this node directory."""
        scope = self._relative_scope(scope)
        with self.lock:
            self.check_active(scope)
            self._users[scope] = self._users.get(scope, 0) + 1
        try:
            yield
        finally:
            with self.lock:
                self._users[scope] -= 1
                if self._users[scope] == 0:
                    del self._users[scope]
                    if scope in self.retired:
                        self._finish_retirement(scope)

    @contextmanager
    def lease_version(self, scope: str, version: str, relative_key: str) -> Iterator[NodeResultLease]:
        """Hold a verified immutable output until its run owner releases it."""
        scope = self._relative_scope(scope)
        results = self.for_scope(scope)
        identity = (scope, version)
        with self.lock:
            self.check_active(scope)
            outputs = self._formal.get(identity, {})
            if relative_key not in outputs:
                raise StorageError("OUTPUT_NOT_FOUND")
            path, current = results._output_file(version, relative_key, self._published[identity])
            verified = tuple(fingerprint(current))
            if outputs[relative_key] != verified:
                raise StorageError("SOURCE_CHANGED")
            self._readers[identity] = self._readers.get(identity, 0) + 1
        try:
            yield NodeResultLease(path, verified)
        finally:
            with self.lock:
                remaining = self._readers[identity] - 1
                if remaining:
                    self._readers[identity] = remaining
                else:
                    del self._readers[identity]
                    if scope in self.retired or identity in self._pending_deletion:
                        try:
                            if scope in self.retired:
                                self._finish_retirement(scope)
                            else:
                                results.discard_version(version)
                                results.remove_empty()
                        except (OSError, StorageError):
                            # Cleanup can retry this owned cache at the next shutdown.
                            logger.warning("Deferred node output cleanup failed for %s/%s",
                                           scope, version, exc_info=True)

    @contextmanager
    def read_execution(self, path: Path) -> Iterator[None]:
        """Pin an execution directory while a consumer reads any of its ports."""
        if not path.is_relative_to(self.root):
            yield
            return
        parts = path.relative_to(self.root).parts
        if len(parts) < 6 or parts[2:4] != ("execution", "data"):
            yield
            return
        scope = "/".join(parts[:2])
        run = self.root.joinpath(*parts[:5])
        with self.use(scope):
            with self.lock:
                if self._execution_heads.get(scope) != run and run not in self._execution_readers:
                    raise StorageError("OUTPUT_NOT_FOUND", f"Execution {run.name} is no longer available")
                self._execution_readers[run] = self._execution_readers.get(run, 0) + 1
            try:
                yield
            finally:
                with self.lock:
                    self._execution_readers[run] -= 1
                    if not self._execution_readers[run]:
                        del self._execution_readers[run]
                        if self._execution_heads.get(scope) != run:
                            self._remove_execution(run)

    @staticmethod
    def _remove_execution(path: Path) -> None:
        try:
            rmtree(checked_path(path))
        except (OSError, StorageError):
            logger.warning("Deferred execution cleanup until cache recovery for %s", path.name, exc_info=True)

    def close(self):
        with self.lock:
            self._closing = True
            if self._readers or self._users:
                raise StorageError("STORAGE_BUSY", "Formal workflow results are still in use")
            self.recover()

    def recover(self):
        with self.lock:
            if not self.root.is_dir():
                return
            for workflow in list(self.root.iterdir()):
                if not (WORKFLOW_NAME.fullmatch(workflow.name) or workflow.name == EXPLICIT_SCOPES):
                    continue
                if not workflow.is_dir():
                    continue
                for entry in list(workflow.iterdir()):
                    scope = f"{workflow.name}/{entry.name}"
                    try:
                        results = self.for_scope(scope)
                    except StorageError:
                        continue
                    try:
                        if results.root.is_dir():
                            results.clear()
                            for child in list(results.root.iterdir()):
                                if child.name.startswith(("working-", "retired-")):
                                    rmtree(checked_path(child))
                            results.remove_empty()
                    except (OSError, StorageError):
                        logger.warning("Could not recover node cache %s", scope, exc_info=True)
                if workflow.is_dir() and not any(workflow.iterdir()):
                    workflow.rmdir()


class NodeResults:
    def __init__(self, root, store, scope):
        self.root = root
        self.store = store
        self.scope = scope

    @contextmanager
    def prepare(self, *, temporary_directory=TemporaryDirectory):
        with self.store.use(self.scope):
            with self.store.lock, self.store.budget(1):
                self.store.check_active(self.scope)
                self.root.mkdir(parents=True, exist_ok=True)
                temporary = temporary_directory(prefix="working-", dir=self.root)
            with temporary as path:
                yield path

    @contextmanager
    def execution(self) -> Iterator[Path]:
        """Allocate a private run and supersede any unfinished writer for this scope."""
        name = f"run-{uuid4().hex}"
        with self.store.lock:
            self.store.check_active(self.scope)
            self.store._execution_writers[self.scope] = name
        try:
            with self.prepare() as work:
                run = Path(work) / name
                run.mkdir()
                yield run
        finally:
            with self.store.lock:
                if self.store._execution_writers.get(self.scope) == name:
                    del self.store._execution_writers[self.scope]

    def publish_execution(self, run: Path, checkpoint) -> Path:
        """Commit all port directories together; only the current pointer is replaced."""
        store = self.store
        with store.lock, store.budget(0):
            store.check_active(self.scope)
            if store._execution_writers.get(self.scope) != run.name:
                raise StorageError("OPERATION_CANCELLED", f"Execution {run.name} was superseded for {self.scope}")
            if checked_path(run).parent.parent != self.root or not run.parent.name.startswith("working-"):
                raise StorageError("INVALID_STORAGE_PATH", "Execution staging directory does not belong to this node")
            target = safe_join_workspace(self.root, f"execution/data/{run.name}")
            current = safe_join_workspace(self.root, "execution/current/ref.json")
            current.parent.mkdir(parents=True, exist_ok=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            ref = run.parent / "ref.json"
            write_json_atomically(ref, {"run_id": run.name})
            checkpoint()
            retry_windows_file_operation(lambda: run.rename(target))
            def commit_pointer():
                checkpoint()
                os.replace(ref, current)

            try:
                retry_windows_file_operation(commit_pointer)
            except BaseException:
                store._remove_execution(target)
                raise
            previous = store._execution_heads.get(self.scope)
            store._execution_heads[self.scope] = target
            if previous is not None and previous not in store._execution_readers:
                store._remove_execution(previous)
            return target

    def remove_empty(self):
        try:
            self.root.rmdir()
        except FileNotFoundError:
            pass
        except OSError:
            if self.root.exists() and not any(self.root.iterdir()):
                raise
        else:
            if self.root.parent.name in self.store._tab_nodes:
                return
            try:
                self.root.parent.rmdir()
            except OSError:
                # Other node results still keep the workflow directory.
                pass

    @staticmethod
    def output(root: Path, port: str, filename: str | None = None):
        if "/" in port or (filename is not None and "/" in filename):
            raise StorageError("INVALID_RELATIVE_KEY")
        folder = safe_join_workspace(root, f"{OUTPUT_DIRECTORY}/{port}")
        return safe_join_workspace(folder, filename) if filename is not None else folder

    @staticmethod
    def preview(root: Path, filename: str):
        if "/" in filename:
            raise StorageError("INVALID_RELATIVE_KEY")
        return safe_join_workspace(root, f"previews/{filename}")

    def publish(self, staging: Path, *, files=(), folders=()):
        """Replace the complete set. The caller serializes publication and reads."""
        with self.store.lock, self.store.budget(0):
            self.store.check_active(self.scope)
            return self._publish(staging, files=files, folders=folders, names=RESULT_DIRECTORIES)

    def publish_previews(self, staging: Path, *, files):
        with self.store.lock, self.store.budget(0):
            self.store.check_active(self.scope)
            return self._publish(staging, files=files, names=("previews",))

    def publish_version(self, staging: Path, version: str):
        """Install a complete result whose path stays valid until its owner releases it."""
        with self.store.lock, self.store.budget(0):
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
            self.store._published[(self.scope, version)] = destination.stat()
            return destination

    def _output_file(self, version: str, relative_key: str, directory_info: os.stat_result):
        if not relative_key.startswith(OUTPUT_DIRECTORY + "/"):
            raise StorageError("INVALID_RELATIVE_KEY")
        version_root = safe_join_workspace(self.root, f"versions/{version}")
        path = safe_join_workspace(version_root, relative_key)
        try:
            if not os.path.samestat(directory_info, version_root.stat()):
                raise StorageError("SOURCE_CHANGED")
            info = path.stat()
        except FileNotFoundError as exc:
            raise StorageError("OUTPUT_NOT_FOUND") from exc
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise StorageError("OUTPUT_NOT_FOUND", "Formal output is not a regular owned file")
        return path, info

    def mark_formal_version(self, version: str, relative_key: str, *, expected_fingerprint: tuple[int, ...] | list[int]) -> Path:
        """Promote a file published by this store to an explicitly selected formal result."""
        try:
            if str(UUID(version)) != version:
                raise ValueError()
        except (ValueError, TypeError, AttributeError) as exc:
            raise StorageError("INVALID_REQUEST", "Invalid node result version") from exc
        identity = (self.scope, version)
        with self.store.lock:
            self.store.check_active(self.scope)
            directory_info = self.store._published.get(identity)
            if directory_info is None:
                raise StorageError("OUTPUT_NOT_FOUND")
            path, current = self._output_file(version, relative_key, directory_info)
            verified = tuple(fingerprint(current))
            if verified != tuple(expected_fingerprint):
                raise StorageError("SOURCE_CHANGED")
            outputs = self.store._formal.setdefault(identity, {})
            if outputs.get(relative_key, verified) != verified:
                raise StorageError("SOURCE_CHANGED")
            outputs[relative_key] = verified
            return path

    def discard_version(self, version: str):
        with self.store.lock:
            identity = (self.scope, version)
            directory_info = self.store._published.pop(identity, self.store._pending_deletion.get(identity))
            self.store._formal.pop(identity, None)
            if directory_info is not None:
                self.store._pending_deletion[identity] = directory_info
            if identity in self.store._readers:
                return
            path = safe_join_workspace(self.root, f"versions/{version}")
            if path.is_dir():
                if directory_info is not None and not os.path.samestat(directory_info, path.stat()):
                    raise StorageError("SOURCE_CHANGED", "Published version directory was replaced")
                rmtree(path)
            elif path.is_file() and directory_info is None:
                path.unlink()
            self.store._pending_deletion.pop(identity, None)
            if path.parent.is_dir() and not any(path.parent.iterdir()):
                path.parent.rmdir()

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
                    moved.append((current, name))
                if prepared.exists():
                    retry_windows_file_operation(lambda: prepared.rename(current))
                    installed.append((current, prepared))
        except OSError:
            for current, prepared in reversed(installed):
                retry_windows_file_operation(lambda: current.rename(prepared))
            for current, name in reversed(moved):
                retry_windows_file_operation(lambda: (retired / name).rename(current))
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
        with self.store.lock:
            if self.store._users.get(self.scope):
                raise StorageError("STORAGE_BUSY", f"Cannot clear active node scope {self.scope}")
            if self.store.preview_retire is not None:
                self.store.preview_retire(self.scope)
            self.store._execution_heads.pop(self.scope, None)
            for name in (*RESULT_DIRECTORIES, "preview", "execution"):
                path = checked_path(self.root / name)
                if path.is_dir():
                    rmtree(path)
            versions = checked_path(self.root / "versions")
            if versions.is_dir():
                for version in list(versions.iterdir()):
                    self.discard_version(version.name)
                if versions.is_dir() and not any(versions.iterdir()):
                    versions.rmdir()
