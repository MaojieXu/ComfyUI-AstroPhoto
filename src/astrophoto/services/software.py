"""Project installed SDK registrations into the host's software settings."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from ..core.config.environment import SavedEnvironment
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..node_sdk import ExternalProgram, Registration, SoftwareBundle
from ..schemas.software import Group, ProgramInfo, SaveProgram, SoftwareItem, SoftwareList, Toggle
from .environment import Environment


def _identity(path: Path) -> tuple[int, ...] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


@dataclass(frozen=True)
class Program:
    path: Path
    version: str
    identity: tuple[int, ...]

    def current(self) -> bool:
        return _identity(self.path) == self.identity


class Software:
    def __init__(self, environment: Environment | None):
        self.environment = environment
        self.notify: Callable[[bool], None] | None = None
        self.items: dict[str, SoftwareItem] = {}
        self._external: dict[str, ExternalProgram] = {}
        self._programs: dict[str, Program] = {}
        self._lock = RLock()

    def install(self, bundles: tuple[SoftwareBundle, ...], entries: tuple[Registration, ...]) -> None:
        for bundle in bundles:
            groups = Counter(node.category or bundle.name for node in bundle.nodes)
            registered = [entry.node for entry in entries if entry.bundle is bundle]
            info = None
            if bundle.external:
                self._external[bundle.id] = bundle.external
                path = self.environment.saved.software_paths.get(bundle.id) if self.environment else None
                info, program = self._probe(bundle.id, path)
                if program:
                    self._programs[bundle.id] = program
            self.items[bundle.id] = SoftwareItem(
                id=bundle.id,
                name=bundle.name,
                description=bundle.description,
                enabled=bundle.enabled_by_default,
                external=info,
                available=bundle.enabled_by_default and (not info or info.status == "ready"),
                node_ids=[node.node_id for node in registered],
                groups=[
                    Group(name=name, count=count, titles=[n.title for n in registered if (n.category or bundle.name) == name])
                    for name, count in groups.items()
                ],
            )

    def _probe(self, key: str, path: str | None) -> tuple[ProgramInfo, Program | None]:
        spec = self._external.get(key)
        if not spec:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if path is not None and ("\x00" in path or not Path(path).is_absolute()):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST)
        candidate = Path(path) if path else spec.detect()
        status, version = spec.validate(candidate) if candidate else ("not_found", None)
        program = None
        if candidate and status == "ready" and version:
            stamp = _identity(candidate)
            if stamp:
                program = Program(candidate, version, stamp)
            else:
                status = "not_found"
        info = ProgramInfo.model_validate(
            dict(
                path=str(candidate) if candidate else None,
                source="manual" if path else "automatic",
                version=version,
                status=status,
                download_url=spec.download_url,
            )
        )
        return info, program

    def probe(self, key: str, path: str | None) -> ProgramInfo:
        return self._probe(key, path)[0]

    def close(self) -> None:
        for spec in self._external.values():
            if spec.shutdown:
                spec.shutdown()

    def save_program(self, key: str, change: SaveProgram) -> SoftwareList:
        if not self.environment:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        info, program = self._probe(key, change.path)
        if not program:
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST)
        with self._lock:
            saved = self.environment.set_program(key, change.path, change.expected_revision)
            previous = self._programs.get(key)
            program_changed = previous != program
            self._programs[key] = program
            self.items[key].external = info
            result = self.snapshot(saved)
        shutdown = self._external[key].shutdown
        if self.notify and (program_changed or saved.revision != change.expected_revision):
            self.notify(program_changed)
        if previous and program_changed and shutdown:
            shutdown()
        return result

    def program(self, bundle: SoftwareBundle) -> Program | None:
        if not bundle.external:
            return None
        program = self._programs.get(bundle.id)
        if not program or not program.current():
            raise RuntimeError(f"Check {bundle.name.en} in Settings > Software")
        return program

    def enabled(self, bundle: SoftwareBundle) -> bool:
        if bundle.external:
            program = self._programs.get(bundle.id)
            if not program or not program.current():
                return False
        if self.environment and bundle.id in self.items:
            return self.environment.saved.software.get(bundle.id, bundle.enabled_by_default)
        return bundle.enabled_by_default

    def snapshot(self, saved: SavedEnvironment | None = None) -> SoftwareList:
        with self._lock:
            saved = saved or (self.environment.saved if self.environment else SavedEnvironment())
            items = []
            for item in self.items.values():
                enabled = saved.software.get(item.id, item.enabled)
                info = item.external
                if info and info.status == "ready" and not self._programs[item.id].current():
                    info = info.model_copy(update={"status": "invalid", "version": None})
                available = enabled and (not info or info.status == "ready")
                items.append(item.model_copy(update={"enabled": enabled, "available": available, "external": info}))
            return SoftwareList(revision=saved.revision, items=items)

    def toggle(self, key: str, change: Toggle) -> SoftwareList:
        if key not in self.items or not self.environment:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        saved = self.environment.set_software(key, change.enabled, self.items[key].enabled, change.expected_revision)
        if self.notify and saved.revision != change.expected_revision:
            self.notify(False)
        return self.snapshot(saved)
