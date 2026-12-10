"""Write startup milestones for one ComfyUI runtime to JSON Lines."""

import errno
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from threading import Lock

from ..core.errors import FailureEvidence, StorageError
from ..core.paths import checked_path, rename_noreplace

logger = logging.getLogger(__name__)


class StartupLog:
    """Own the startup log path and serialize appends from the host and HTTP workers."""

    def __init__(self, directory: Path, runtime_id: str) -> None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        self.path = directory / f"astrophoto-{stamp}-{runtime_id}.jsonl"
        self.pending_directory = directory
        self._lock = Lock()

    def park(self) -> None:
        """Keep the current session writable while its Data Root is renamed."""
        self.move_to(self.pending_directory)

    def move_to(self, directory: Path) -> None:
        """Move this session's file to the opened data root under the append lock."""
        with self._lock:
            pending = self.path.parent
            if pending == directory:
                return
            target = directory / self.path.name
            try:
                checked_path(directory).mkdir(parents=True, exist_ok=True)
                source = checked_path(self.path)
                target = checked_path(target)
                try:
                    rename_noreplace(source, target)
                except OSError as exc:
                    if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:
                        raise
                    with TemporaryDirectory(prefix=".session-log-", dir=directory) as temporary:
                        staged = Path(temporary) / target.name
                        with source.open("rb") as existing, staged.open("xb") as copy:
                            copyfileobj(existing, copy)
                            copy.flush()
                            os.fsync(copy.fileno())
                        rename_noreplace(staged, target)
                    try:
                        source.unlink()
                    except OSError:
                        logger.warning("Could not remove the old copy of the migrated session log")
                self.path = target
                if pending == self.pending_directory and not any(pending.iterdir()):
                    pending.rmdir()
            except (OSError, StorageError) as exc:
                raise StorageError("STORAGE_INITIALIZATION_FAILED", "Could not move the startup log into the Data Root",
                                   diagnostic=FailureEvidence("move_startup_log", "write_failed")) from exc

    def snapshot(self) -> tuple[str, bytes]:
        """Read the current session file while appends and relocation are paused."""
        with self._lock:
            try:
                return self.path.name, self.path.read_bytes()
            except OSError as exc:
                raise StorageError("DIAGNOSTICS_UNAVAILABLE", "Could not read the current session log",
                                   diagnostic=FailureEvidence("read_session_log", "read_failed")) from exc

    def append_event(self, event: dict) -> bool:
        """Append a validated diagnostic event under the session file lock."""
        with self._lock:
            return self._append(event)

    def _append(self, entry: dict) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
            return True
        except (OSError, UnicodeError) as exc:
            logger.warning("AstroPhoto could not append %s to the session log (%s, errno=%s)",
                           entry.get("event_name"), type(exc).__name__, getattr(exc, "errno", None))
            return False
