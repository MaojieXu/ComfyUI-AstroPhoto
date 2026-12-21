"""One immutable preference snapshot per ComfyUI host."""

import os
import shutil
import threading
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from ..core.config.app import AppSettings
from ..core.config.environment import Preferences, SavedEnvironment
from ..core.config.mcp import ListenerPort
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, ConfigurationError, FailureEvidence
from ..core.files import read_json, write_json_atomic
from ..database.repositories.assets.queries import registered_bytes
from ..schemas.environment import EnvironmentDetails, EnvironmentPatch, EnvironmentResult
from ..storage.initialization import validate_root
from ..storage.layout import StorageLayout
from .media.runtime import MediaRuntime


def _check_home(current: Path, target: Path) -> None:
    if current == target:
        return
    if current in target.parents or target in current.parents:
        raise ValueError("Nested data directory")
    layout = StorageLayout(target)
    layout.check_volume()
    if target.exists() and any(target.iterdir()):
        validate_root(layout)
    parent = next((p for p in target.parents if p.exists()), None)
    if not parent or not parent.is_dir() or not os.access(parent, os.W_OK) or (target.exists() and not os.access(target, os.W_OK)):
        raise ValueError("Directory not writable")


class Environment:
    def __init__(self, path: Path, settings: AppSettings, http_port: int):
        self.path = path
        self._lock = threading.Lock()
        self.http_port = http_port
        try:
            self.saved = SavedEnvironment.model_validate(read_json(path, max_bytes=65536))
        except FileNotFoundError:
            self.saved = SavedEnvironment()
        except (ValueError, OSError) as exc:
            raise ConfigurationError(diagnostic=FailureEvidence("environment", "invalid_environment_file")) from exc
        self.external: dict[str, str | int] = {}
        if os.getenv("ASTROPHOTO_DATA_HOME"):
            self.external["data_home"] = str(settings.data_home)
        if os.getenv("ASTROPHOTO_MCP_PORT"):
            try:
                self.external["mcp_port"] = ListenerPort().port
            except ValidationError:
                # Invalid external configuration is reported by the independent listener.
                self.external["mcp_port"] = 0
        self.startup = self.saved.values.model_copy(update=self.external)
        self.settings = settings.model_copy(update={"data_home": Path(self.startup.data_home)})

    def snapshot(self) -> EnvironmentResult:
        saved = self.saved
        values = saved.values.model_copy(update=self.external)
        active = values.model_copy(update={"data_home": self.startup.data_home, "mcp_port": self.startup.mcp_port})
        media = values.media(self.settings.media)
        return EnvironmentResult(
            revision=saved.revision,
            values=values,
            defaults=Preferences(),
            choices=Preferences.choices,
            effective=active,
            sources={
                k: "external" if k in self.external else "user" if k in saved.values.model_fields_set else "default"
                for k in Preferences.model_fields
            },
            restart_required=[k for k in ("data_home", "mcp_port") if getattr(values, k) != getattr(active, k)],
            pixel_limit=min(media.max_decoded_bytes, media.import_pixel_budget),
        )

    def details(self, media: MediaRuntime | None) -> EnvironmentDetails:
        storage: dict[str, int | bool | None] = {"can_open": media is not None and hasattr(os, "startfile")}
        if media:
            try:
                usage = shutil.disk_usage(media.files.layout.root)
                storage.update(total=usage.total, free=usage.free)
            except OSError:
                pass
            try:
                with media.database.read() as session:
                    storage["registered"] = registered_bytes(session)
            except (SQLAlchemyError, AstroPhotoError):
                storage["registered"] = None
        return EnvironmentDetails(**dict(self.snapshot()), storage=storage)

    def save(self, patch: EnvironmentPatch, media: MediaRuntime | None) -> EnvironmentResult:
        with self._lock:
            if patch.expected_revision != self.saved.revision:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if patch.changes.keys() - Preferences.model_fields.keys() or patch.changes.keys() & self.external.keys():
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST)
            fields = self.saved.values.model_dump(exclude_unset=True)
            for key, value in patch.changes.items():
                if value is None:
                    fields.pop(key, None)
                else:
                    fields[key] = value
            try:
                values = Preferences.model_validate(fields)
                if "mcp_port" in patch.changes and values.mcp_port == self.http_port:
                    raise ValueError("HTTP port conflict")
                if "data_home" in patch.changes:
                    if Path(values.data_home) in self.path.parents:
                        raise ValueError("Cannot use the host settings directory")
                    _check_home(self.settings.data_home, Path(values.data_home))
            except (ValueError, OSError, SQLAlchemyError, AstroPhotoError) as exc:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST) from exc
            self._commit(self.saved.model_copy(update={"values": values}))
            if media:
                media.settings = values.media(self.settings.media)
            return self.snapshot()

    def set_software(self, key: str, enabled: bool, default: bool, revision: int) -> SavedEnvironment:
        with self._lock:
            if revision != self.saved.revision:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if self.saved.software.get(key, default) != enabled:
                overrides = {**self.saved.software, key: enabled}
                if enabled == default:
                    overrides.pop(key)
                self._commit(self.saved.model_copy(update={"software": overrides}))
            return self.saved

    def set_program(self, key: str, path: str | None, revision: int) -> SavedEnvironment:
        with self._lock:
            if revision != self.saved.revision:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            paths = dict(self.saved.software_paths)
            if path is None:
                paths.pop(key, None)
            else:
                paths[key] = path
            if paths != self.saved.software_paths:
                self._commit(self.saved.model_copy(update={"software_paths": paths}))
            return self.saved

    def _commit(self, snapshot: SavedEnvironment) -> None:
        updated = snapshot.model_copy(update={"revision": self.saved.revision + 1})
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(self.path, updated.model_dump(exclude_unset=True), max_bytes=65536)
        except (ValueError, OSError) as exc:
            raise ConfigurationError(diagnostic=FailureEvidence("environment", "write_failed")) from exc
        self.saved = updated
