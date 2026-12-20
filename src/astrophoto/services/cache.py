"""Synchronize one host's disposable canvas and node directories."""

import atexit
from pathlib import Path
from threading import Lock
from typing import Annotated

from pydantic import Field, field_validator

from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..core.logging import fallback
from ..schemas.common import InputModel, OutputModel
from ..storage.cache import ensure, inventory, label, node_directories, remove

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


class CanvasCache:
    def __init__(self, root: Path) -> None:
        self.root = root / "cache"
        self._lock = Lock()
        self.available = False
        self._node_types: frozenset[str] = frozenset()

    def start(self, node_types: frozenset[str]) -> None:
        try:
            remove(self.root)
            ensure(self.root)
        except (OSError, ValueError) as exc:
            fallback(f"stage=initialize_canvas_cache exception={type(exc).__name__}")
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
            try:
                remove(self.root)
            except (OSError, ValueError) as exc:
                fallback(f"stage=clear_canvas_cache exception={type(exc).__name__}")

    def _require_available(self) -> None:
        if not self.available:
            raise AstroPhotoError(ErrorCode.CACHE_UNAVAILABLE)

    def read(self) -> CacheInventory:
        with self._lock:
            self._require_available()
            return CacheInventory(canvases=inventory(self.root))

    def discard(self, canvas: str) -> None:
        with self._lock:
            self._require_available()
            remove(self.root / label(canvas))

    def sync(self, snapshot: CanvasSnapshot) -> None:
        with self._lock:
            self._require_available()
            canvas = self.root / label(snapshot.canvas)
            previous = self.root / label(snapshot.previous) if snapshot.previous else None
            try:
                if snapshot.nodes is None:
                    if previous is not None and previous.is_dir():
                        ensure(canvas, previous)
                    return
                if not any(node.type in self._node_types for node in snapshot.nodes):
                    remove(previous or canvas)
                    return
                ensure(canvas, previous)
                existing = node_directories(canvas)
                for node in snapshot.nodes:
                    target = canvas / f"{label(node.name)} #{node.id}"
                    current = existing.pop(node.id, None)
                    if current is None or current.name != target.name:
                        ensure(target, current)
                for obsolete in existing.values():
                    remove(obsolete)
            except FileExistsError as exc:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT) from exc
