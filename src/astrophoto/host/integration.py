"""Own the persisted switch and per-extension runtime resources."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from threading import RLock

from ..core.errors import StorageError
from ..storage.config import load_storage_settings, write_storage_settings
from ..storage.paths import checked_path


class ExtensionLifecycle:
    """Coordinate one configured target without assuming its connection type."""

    def __init__(self, root: Path, extension_id: str, settings_lock: Callable[[], AbstractContextManager],
                 start: Callable[[], None],
                 stop: Callable[[], None]):
        if not extension_id.isascii() or not extension_id.isalnum():
            raise ValueError("Invalid extension identifier")
        self.root = root
        self.directory = root / "extensions" / extension_id
        self._key = f"{extension_id}_enabled"
        self._settings_lock = settings_lock
        self._start = start
        self._stop = stop
        self.lock = RLock()
        self.active = False

    def enabled(self, settings: dict) -> bool:
        """Read the saved user selection from the current settings snapshot."""
        return settings.get("software", {}).get(self._key) is True

    def start(self) -> None:
        """Initialize directories and start resources once for this runtime."""
        if self.active:
            return
        try:
            for name in ("logs", "settings", "resources"):
                checked_path(self.directory / name).mkdir(parents=True, exist_ok=True)
            self._start()
        except OSError as exc:
            raise StorageError("INTERNAL_STORAGE_ERROR", "Could not initialize extension resources") from exc
        self.active = True

    def close(self) -> None:
        """Release the current resources while retaining the saved setting."""
        with self.lock:
            if self.active:
                self._stop()
                self.active = False

    def set_enabled(self, enabled: bool, validate: Callable[[], object], *,
                    clear: Callable[[dict], object] | None = None, busy: Callable[[], bool],
                    busy_code: str = "STORAGE_BUSY") -> None:
        """Apply a switch change and optional configuration removal together."""
        with self.lock:
            if not enabled and busy():
                raise StorageError(busy_code)
            with self._settings_lock():
                settings = load_storage_settings(self.root)
                software = settings.setdefault("software", {})
                if enabled:
                    validate()
                    was_active = self.active
                    self.start()
                if clear is not None:
                    clear(software)
                software[self._key] = enabled
                try:
                    write_storage_settings(self.root, settings, settings["revision"])
                except Exception:
                    if enabled and not was_active:
                        self.close()
                    raise
            if not enabled:
                self.close()
