"""Own preview versions, shared reader lifetimes and byte-bounded RAM and disk eviction."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

import psutil

from ...core.config import write_json_atomically
from ...core.errors import StorageError
from ...storage.paths import checked_path, safe_join_workspace
from ..execution.batch import FrameFailure
from .compute import Call, revision


@dataclass(eq=False)
class Version:
    """One immutable computation, potentially shared by several role pointers."""
    call: Call
    root: Path
    binning: int
    id: str = field(default_factory=lambda: uuid4().hex)
    paths: dict[str, Path] = field(default_factory=dict)
    stamps: dict[str, tuple] = field(default_factory=dict)
    frame_bytes: dict[str, int] = field(default_factory=dict)
    readers: int = 0
    display_ranges: dict[str, tuple[float, float]] = field(default_factory=dict)
    original: dict[str, tuple[int, int]] = field(default_factory=dict)
    dimensions: dict[str, tuple[int, int]] = field(default_factory=dict)
    failures: list[FrameFailure] = field(default_factory=list)
    members: dict[str, tuple] = field(default_factory=dict)

    @property
    def directory(self):
        """Return the private version path."""
        return checked_path(self.root / "data" / self.id)

    def slot(self, port):
        """Keep input and output identities distinct even on the same node."""
        return self.call.scope, "input" if self.call.source else "output", port, self.call.frame

    def valid(self, port):
        """Reject a missing or externally replaced cache file."""
        try:
            return port in self.paths and revision(self.paths[port]) == self.stamps.get(port)
        except StorageError:
            return False


class PreviewCache:
    """Share the storage lock for reference changes, never for algorithm execution."""

    def __init__(self, store, memory_limit, node_write=None):
        self.store = store
        self.limit = memory_limit
        self.memory = OrderedDict()
        self.used = 0
        self.versions = OrderedDict()
        self.current = {}
        self.best = {}
        self.node_write = node_write or store.budget

    def get(self, key):
        """Touch an existing immutable array or encoded view."""
        with self.store.lock:
            if key in self.memory:
                self.memory.move_to_end(key)
                return self.memory[key][0]

    def put(self, key, value, size):
        """Account for backing arrays once per version, independently of role count."""
        with self.store.lock:
            self._drop(key)
            self.memory[key] = value, size
            self.used += size
            self.trim()

    def _drop(self, key):
        if key in self.memory:
            self.used -= self.memory.pop(key)[1]

    def trim(self):
        """Respond to system pressure even under a manual ceiling."""
        stats = psutil.virtual_memory()
        ceiling = self.limit if self.limit is not None else stats.total // 5
        target = max(0, min(ceiling, self.used + stats.available - stats.total // 10))
        for key in list(self.memory):
            if self.used <= target:
                break
            if key[0].readers:
                continue
            self._drop(key)

    @contextmanager
    def _reserve(self, size, acquire, protected=()):
        with ExitStack() as lease:
            with self.store.lock:
                while True:
                    try:
                        lease.enter_context(acquire(size))
                        break
                    except StorageError as exc:
                        if exc.code not in {"CACHE_LIMIT_EXCEEDED", "INSUFFICIENT_DISK_SPACE"}:
                            raise
                        victim = next((v for v in self.versions if v.paths and not v.readers
                                       and v not in protected and v not in self.best.values()), None)
                        if victim is None:
                            raise StorageError(exc.code, f"Preview needs {size} bytes, no idle files remain: {exc}") from exc
                        self.invalidate(victim)
            yield

    @contextmanager
    def writing(self, size):
        """Reserve before writing and check the real peak while temporary inputs still exist."""
        with self._reserve(size, self.node_write):
            yield
        with self.store.budget(0):
            pass

    def write_json(self, path, payload, protected=()):
        """Include the temporary file used by atomic replacement in the peak budget."""
        size = len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        with self._reserve(size, self.store.budget, protected):
            write_json_atomically(path, payload)

    def hold(self, version, resources):
        """Protect a version until every dependent backend or renderer has returned."""
        version.readers += 1
        self.versions[version] = None
        self.versions.move_to_end(version)
        resources.callback(self.release, version)

    def release(self, version):
        """Collect orphaned versions immediately after the last active user."""
        with self.store.lock:
            version.readers -= 1
            self.collect(version)
            self.trim()

    def collect(self, version):
        """Delete only data created by this cache, never an original file."""
        if version.readers or version in self.current.values() or version in self.best.values():
            return
        for key in list(self.memory):
            if key[0] is version:
                self._drop(key)
        if version.directory.exists():
            rmtree(version.directory)
        self.versions.pop(version, None)

    def point(self, role, slot, version=None):
        """Switch one role after checking the replacement, or unlink it."""
        scope, direction, port, frame = slot
        table = self.current if role == "current" else self.best
        old = table.get(slot)
        if old is version:
            return
        root = self.store.for_scope(scope).root
        if direction == "output" and role == "current":
            self._publish_outputs(root, slot, version)
            return
        ref = safe_join_workspace(root, f"preview/{role}/{direction}/{port}/{frame}/ref.json")
        if version is None:
            ref.unlink(missing_ok=True)
            table.pop(slot, None)
        else:
            if not version.valid(port):
                raise StorageError("OUTPUT_NOT_FOUND", f"Preview {version.id}/{port} unavailable before {role} switch")
            ref.parent.mkdir(parents=True, exist_ok=True)
            self.write_json(ref, {"version": version.id, "parameters": version.call.params}, (old, version))
            table[slot] = version
        if old:
            self.collect(old)

    def _publish_outputs(self, root, slot, version):
        # One atomic file is the commit point for all enabled outputs of this invocation.
        scope, _, _, frame = slot
        ref = safe_join_workspace(root, f"preview/current/output/{frame}/ref.json")
        previous = {key: item for key, item in self.current.items()
                    if key[0] == scope and key[1] == "output" and key[3] == frame}
        if version is None:
            ref.unlink(missing_ok=True)
        else:
            for port in version.paths:
                if not version.valid(port):
                    raise StorageError("OUTPUT_NOT_FOUND", f"Missing preview output {version.id}/{port}")
            ref.parent.mkdir(parents=True, exist_ok=True)
            self.write_json(ref, {"version": version.id, "ports": list(version.paths), "parameters": version.call.params},
                            previous.values())
        for key in previous:
            self.current.pop(key, None)
        if version:
            self.current.update((version.slot(port), version) for port in version.paths)
        for prior in set(previous.values()):
            self.collect(prior)

    def invalidate(self, version):
        """Remove all pointers to a superseded computation."""
        for table, role in ((self.current, "current"), (self.best, "best")):
            for slot, item in list(table.items()):
                if item is version:
                    self.point(role, slot)

    def retire(self, scope):
        """Drop the in-memory index when NodeResultStore removes a scope."""
        for version in list(self.versions):
            if version.call.scope == scope:
                self.invalidate(version)
