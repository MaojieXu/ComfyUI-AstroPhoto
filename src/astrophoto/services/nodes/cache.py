"""Synchronize one host's disposable canvas and node directories."""

import atexit
from itertools import count
from pathlib import Path
from threading import Lock
from typing import Annotated
from urllib.parse import unquote

from pydantic import Field, field_validator

from ...core.config.system import RuntimeCacheSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...schemas.common import InputModel, OutputModel
from ...storage.nodes.cache import (
    encode_cache_label,
    ensure_cache_directory,
    inspect_cache_inventory,
    map_node_directories,
    remove_cache_tree,
)
from .results import NodeResults

Name = Annotated[str, Field(min_length=1)]


class CacheNode(InputModel):
    name: Name
    type: Name
    id: str = Field(pattern=r"^[0-9]+(?:\.[0-9]+)*$")


class CanvasName(InputModel):
    canvas: Name


class CanvasSnapshot(CanvasName):
    previous: Name | None = None
    # A restored tab may have no graph yet. Only [] means a known empty graph.
    nodes: list[CacheNode] | None

    @field_validator("nodes")
    @classmethod
    def distinct_ids(cls, nodes: list[CacheNode] | None) -> list[CacheNode] | None:
        if nodes is not None and len({node.id for node in nodes}) != len(nodes):
            raise ValueError("Duplicate node ID")
        return nodes


class CacheInventory(OutputModel):
    canvases: dict[str, dict[str, str]]


class CanvasScope(OutputModel):
    canvas_id: int | None


class CanvasCache:
    def __init__(self, root: Path, settings: RuntimeCacheSettings | None = None) -> None:
        """Bind per-canvas cache management to the selected storage root."""
        self.results = NodeResults(settings if settings is not None else RuntimeCacheSettings())
        self._ids = count(1)
        self._canvases: dict[Path, int] = {}
        self.root = root / "cache"
        self._lock = Lock()
        self.available = False
        self._node_types: frozenset[str] = frozenset()

    def start(self, node_types: frozenset[str]) -> None:
        try:
            remove_cache_tree(self.root, self.root)
            ensure_cache_directory(self.root)
        except (OSError, ValueError) as exc:
            write_fallback_message(f"stage=initialize_canvas_cache exception={type(exc).__name__}")
            return
        self._node_types = node_types
        self.available = True
        # ComfyUI's main loop may exit without calling aiohttp cleanup.
        atexit.register(self.close)

    def close(self) -> None:
        atexit.unregister(self.close)
        with self._lock:
            if not self.available:
                return
            self.available = False
            with self.results.lock:
                for scope in self._canvases.values():
                    self.results.drain(scope, {}, set())
                self._canvases.clear()
            try:
                remove_cache_tree(self.root, self.root)
            except (OSError, ValueError) as exc:
                write_fallback_message(f"stage=clear_canvas_cache exception={type(exc).__name__}")

    def _require_available(self) -> None:
        if not self.available:
            raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)

    def read(self) -> CacheInventory:
        with self._lock:
            self._require_available()
            return CacheInventory(canvases=inspect_cache_inventory(self.root))

    def _discard(self, path: Path) -> None:
        scope = self._canvases.pop(path, None)
        if scope is not None:
            self.results.drain(scope, {}, set())
        remove_cache_tree(self.root, path)

    def discard(self, canvas: str) -> None:
        with self._lock, self.results.lock:
            self._require_available()
            self._discard(self.root / encode_cache_label(canvas))

    def sync(self, snapshot: CanvasSnapshot) -> CanvasScope:
        with self._lock, self.results.lock:
            self._require_available()
            canvas = self.root / encode_cache_label(snapshot.canvas)
            previous = self.root / encode_cache_label(snapshot.previous) if snapshot.previous else canvas
            if not previous.is_dir():
                previous = canvas
            scope = self._canvases.get(previous)
            nodes = snapshot.nodes
            if nodes is None:
                if scope is None or previous.name == canvas.name:
                    return CanvasScope(canvas_id=scope)
                nodes = [
                    CacheNode(name=unquote(state.path.name.rsplit(" #", 1)[0]), id=key[1], type=state.node_type)
                    for key, state in self.results.nodes.items()
                    if key[0] == scope
                ]
            if not any(node.type in self._node_types for node in nodes):
                self._discard(previous)
                return CanvasScope(canvas_id=None)
            if previous != canvas and canvas.exists():
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if scope is None:
                scope = next(self._ids)
            targets = {node.id: canvas / f"{encode_cache_label(node.name)} #{node.id}" for node in nodes}
            existing = map_node_directories(previous) if previous.is_dir() else {}
            moving = {key for key, path in existing.items() if key in targets and str(path) != str(targets[key])}
            replaced = {node.id for node in nodes if (state := self.results.nodes.get((scope, node.id))) and state.node_type != node.type}
            self.results.drain(scope, {node.id: node.type for node in nodes}, moving)
            try:
                ensure_cache_directory(canvas, previous)
                self._canvases.pop(previous, None)
                self._canvases[canvas] = scope
                for node in nodes:
                    target = targets[node.id]
                    old = existing.pop(node.id, None)
                    current = canvas / old.name if old else None
                    if current and node.id in replaced:
                        remove_cache_tree(self.root, current)
                        current = None
                    if current is None or current.name != target.name:
                        ensure_cache_directory(target, current)
                    self.results.attach(scope, node.id, target, node.type)
                for obsolete in existing.values():
                    remove_cache_tree(self.root, canvas / obsolete.name)
            except FileExistsError as exc:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT) from exc
            return CanvasScope(canvas_id=scope)
