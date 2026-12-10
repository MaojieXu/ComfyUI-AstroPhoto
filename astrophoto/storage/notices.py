"""Persistent, individually acknowledged storage notices."""

import json
from datetime import datetime, timezone
from pathlib import Path
from stat import S_ISREG

from filelock import Timeout

from ..core.config import CONFIG_JSON_SIZE_LIMIT, read_json, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from .initializer import acquire_bootstrap_lock
from .paths import checked_path

NOTICE_FILE = Path("config/notices.json")
REPEATABLE_NOTICE_TYPES = {"storage_created", "settings_restored"}


def notice_file(root: Path) -> Path | None:
    path = checked_path(root / NOTICE_FILE)
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    if not S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise StorageError("RECOVERY_REQUIRED", "Invalid storage notices", details={"path": str(path)},
                           diagnostic=FailureEvidence("read_storage_notices", "store_path_unsafe"))
    return path


def _read(root: Path) -> dict:
    path = notice_file(root)
    if path is None:
        return {"notices": [], "acknowledged": []}
    try:
        data = read_json(path)
        notices, acknowledged = data.get("notices"), data.get("acknowledged")
        repeatable_ids = data.get("repeatable_ids", {})
        if (not isinstance(notices, list) or not isinstance(acknowledged, list)
                or any(not isinstance(item, str) for item in acknowledged)
                or not isinstance(repeatable_ids, dict) or repeatable_ids.keys() - REPEATABLE_NOTICE_TYPES
                or any(not isinstance(item, str) or not item for item in repeatable_ids.values())):
            raise ValueError("Invalid notices")
        for notice in notices:
            if (not isinstance(notice, dict)
                    or any(not isinstance(notice.get(key), str) or not notice[key]
                           for key in ("id", "type", "created_at"))
                    or not isinstance(notice.get("details"), dict)
                    or ("pending" in notice and type(notice["pending"]) is not bool)):
                raise ValueError("Invalid notice")
        return data
    except (ValueError, TypeError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid storage notices", details={"path": str(path)},
                           diagnostic=FailureEvidence("read_storage_notices", "read_failed")) from exc


def _write(root: Path, data: dict) -> None:
    path = checked_path(root / NOTICE_FILE)
    if len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")) > CONFIG_JSON_SIZE_LIMIT:
        raise StorageError("RECOVERY_REQUIRED", "Storage notices exceed the size limit", details={"path": str(path)},
                           diagnostic=FailureEvidence("write_storage_notices", "write_failed"))
    write_json_atomically(path, data)


def record_notice(root: Path, kind: str, details: dict, *, event_id: str, pending: bool = False) -> None:
    """Caller holds the bootstrap lock; event_id makes retries idempotent."""
    data = _read(root)
    if event_id in data["acknowledged"] or any(notice["id"] == event_id for notice in data["notices"]):
        return
    if kind in REPEATABLE_NOTICE_TYPES:
        repeatable_ids = data.setdefault("repeatable_ids", {})
        repeatable_ids[kind] = event_id
        # Only the current persisted event of each type can replay during normal startup.
        data["acknowledged"] = [item for item in data["acknowledged"] if item in repeatable_ids.values()]
    data["notices"].append({"id": event_id, "type": kind,
                            "created_at": datetime.now(timezone.utc).isoformat(), "details": details, "pending": pending})
    _write(root, data)


def _publish_pending_notices(root: Path) -> None:
    """Caller holds the bootstrap lock after initialization succeeds."""
    data = _read(root)
    if any(notice.get("pending", False) for notice in data["notices"]):
        for notice in data["notices"]:
            notice.pop("pending", None)
        _write(root, data)


def publish_notices(root: Path) -> None:
    """Publish durable events only after the caller has completed opening."""
    try:
        with acquire_bootstrap_lock(root):
            _publish_pending_notices(root)
    except Timeout as exc:
        raise StorageError("STORAGE_BUSY", "Storage notices could not be published",
                           diagnostic=FailureEvidence("publish_storage_notices", "store_lock_held")) from exc


def list_notices(root: Path) -> list[dict]:
    return [{k: v for k, v in notice.items() if k != "pending"}
            for notice in _read(root)["notices"] if not notice.get("pending", False)]


def acknowledge_notices(root: Path, ids: list[str]) -> dict:
    if not (root / "config").is_dir():
        raise StorageError("STORAGE_UNAVAILABLE",
                           diagnostic=FailureEvidence("acknowledge_notices", "read_failed"))
    with acquire_bootstrap_lock(root):
        data = _read(root)
        published = {notice["id"] for notice in data["notices"] if not notice.get("pending", False)}
        selected = published.intersection(ids)
        acknowledged = set(data["acknowledged"])
        if selected:
            data["notices"] = [notice for notice in data["notices"] if notice["id"] not in selected]
            repeatable_ids = data.get("repeatable_ids", {}).values()
            data["acknowledged"] = [item for item in repeatable_ids if item in selected or item in acknowledged]
            _write(root, data)
    return {"acknowledged": [item for item in dict.fromkeys(ids) if item in selected or item in acknowledged]}
