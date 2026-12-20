"""One switch per installed software bundle, scoped to the open library."""

import asyncio
from collections import Counter
from contextlib import contextmanager
from threading import RLock

from ..core.errors import StorageError
from ..storage.config import load_storage_settings, write_storage_settings


def uses_nodes(prompt, outputs, node_ids):
    """Follow only the dependencies of outputs accepted by the host."""
    pending = list(outputs)
    visited = set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        node = prompt.get(key)
        if not node:
            continue
        if node["class_type"] in node_ids:
            return True
        for value in node["inputs"].values():
            if (isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)
                    and isinstance(value[1], int)):
                pending.append(value[0])
    return False


class SoftwareLifecycle:
    def __init__(self, storage, bundles, queue, notify=None):
        self.storage = storage
        self.queue = queue
        self.notify = notify
        self.lock = RLock()
        self.nodes = {bundle.id: tuple(item.node_id for item in bundle.registrations) for bundle in bundles}
        if len(self.nodes) != len(bundles):
            raise ValueError("Duplicate software ID")
        saved = load_storage_settings(storage.root).get("software", {})
        self.enabled = {
            bundle.id: saved.get(bundle.id, {}).get("enabled", bundle.enabled_by_default) for bundle in bundles
        }
        self.in_use = Counter()
        self.submissions = {}

    def status(self, key):
        with self.lock:
            if key not in self.nodes:
                raise StorageError("SOFTWARE_NOT_FOUND", key)
            return {"id": key, "enabled": self.enabled[key], "node_ids": list(self.nodes[key])}

    def set_enabled(self, key, enabled):
        with self.storage.workspaces.lock(), self.lock:
            current = self.status(key)
            if current["enabled"] == enabled:
                return current
            if not enabled and self._busy(key):
                raise StorageError("SOFTWARE_BUSY", key)
            settings = load_storage_settings(self.storage.root)
            settings.setdefault("software", {})[key] = {"enabled": enabled}
            write_storage_settings(self.storage.root, settings, settings["revision"])
            self.enabled[key] = enabled
            result = self.status(key)
        if self.notify:
            self.notify(key)
        return result

    def _busy(self, key):
        if self.in_use[key] or any(key in ids for ids in self.submissions.values()):
            return True
        node_ids = set(self.nodes[key])
        return any(uses_nodes(item[2], item[4], node_ids) for group in self.queue() for item in group)

    def check(self, key):
        with self.lock:
            if key in self.nodes and not self.enabled[key]:
                raise StorageError("SOFTWARE_DISABLED", f"{key} is disabled")

    def admit(self, key):
        """The host validates and enqueues in the same HTTP request task."""
        with self.lock:
            self.check(key)
            if key not in self.nodes:
                return
            task = asyncio.current_task()
            if task not in self.submissions:
                self.submissions[task] = set()
                task.add_done_callback(self._submitted)
            self.submissions[task].add(key)

    def _submitted(self, task):
        with self.lock:
            self.submissions.pop(task, None)

    @contextmanager
    def use(self, keys):
        """Hold execution or preview access until the worker actually exits."""
        with self.lock:
            active = self.nodes.keys() & set(keys)
            for key in active:
                self.check(key)
            self.in_use.update(active)
        try:
            yield
        finally:
            with self.lock:
                self.in_use.subtract(active)
