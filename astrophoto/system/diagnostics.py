"""User-triggered, redacted diagnostics assembled from existing JSONL logs."""

from __future__ import annotations

import io
import json
import platform
import re
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..core.errors import StorageError
from ..host.compatibility import payload as compatibility_payload

MAX_BYTES = 25 * 1024 * 1024
MAX_RANGE = timedelta(days=1)
_SENSITIVE = {"path", "source_path", "target_path", "root_path", "file_name", "name",
              "relative_key", "backup_path", "workspace_path", "log_tail", "raw", "raw_log",
              "stdout", "stderr", "request_body", "response_body", "authorization", "cookie"}
_WINDOWS_PATH = re.compile(r"(?i)\b[A-Z]:[\\/][^\s\"'<>|]+")
_UNC_PATH = re.compile(r"\\\\[^\s\"'<>|]+")
_POSIX_PATH = re.compile(r"(?<![A-Za-z0-9])/(?:[A-Za-z0-9._-]+/){2,}[A-Za-z0-9._-]+")


def _redact_text(value, roots=()):
    text = str(value)
    for root in sorted((str(item) for item in roots if item), key=len, reverse=True):
        text = text.replace(root, "<data-root>")
    text = _WINDOWS_PATH.sub("<path>", text)
    text = _UNC_PATH.sub("<path>", text)
    return _POSIX_PATH.sub("<path>", text)


def _redact(value, roots):
    if isinstance(value, str):
        return _redact_text(value, roots)
    if isinstance(value, (list, tuple, set)):
        return [_redact(item, roots) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item, roots) for key, item in value.items()
                if key not in _SENSITIVE}
    return value


def _parse_time(value):
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError as exc:
        raise StorageError("INVALID_REQUEST", "Invalid diagnostics time range") from exc


def _task_created_ns(runtime, operation_id):
    storage = getattr(runtime, "storage", None)
    if storage is None or not operation_id:
        return None
    try:
        from ..database.library_models import LibraryRecord
        from ..database.models import StorageOperation
        with storage.db.session() as session:
            row = session.get(StorageOperation, operation_id)
            if row is not None:
                return row.created_ns
            job = session.get(LibraryRecord, operation_id)
            if job is not None and job.kind == "direct_import" and isinstance(job.data, dict):
                return job.data.get("created_ns")
    except Exception:
        return None
    return None


def _window(filters, now, runtime):
    since = _parse_time(filters.get("since"))
    if since is None:
        created = _task_created_ns(runtime, filters.get("operation_id"))
        if isinstance(created, int):
            since = datetime.fromtimestamp(created / 1_000_000_000, UTC) - timedelta(minutes=5)
        else:
            since = now - timedelta(minutes=30)
    until = _parse_time(filters.get("until")) or now
    if since > until or until - since > MAX_RANGE:
        raise StorageError("INVALID_REQUEST", "Diagnostics time range is invalid or too large")
    return since, until


def _record_time(record):
    try:
        return datetime.fromisoformat(str(record.get("timestamp")).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _matches(record, filters, since, until):
    stamp = _record_time(record)
    if stamp is None or not since <= stamp <= until:
        return False
    keys = ("trace_id", "operation_id", "request_id", "run_id")
    wanted = {key: filters.get(key) for key in keys if filters.get(key)}
    return not wanted or any(record.get(key) == value for key, value in wanted.items())


def _log_files(root):
    directory = root / "runtime/logs"
    for name in ("host", "mcp"):
        folder = directory / name
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.jsonl*")):
            if path.is_file() and not path.name.endswith(".lock"):
                yield name, path


def _selected(root, filters, since, until):
    host, mcp = [], []
    for source, path in _log_files(root):
        try:
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    try:
                        record = json.loads(line)
                    except (TypeError, ValueError):
                        continue
                    if not isinstance(record, dict) or not _matches(record, filters, since, until):
                        continue
                    (host if source == "host" else mcp).append(record)
        except OSError:
            continue
    return host, mcp


def _task_summary(runtime, operation_id):
    storage = getattr(runtime, "storage", None)
    if storage is None or not operation_id:
        return None
    try:
        from ..database.library_models import LibraryRecord
        from ..database.models import StorageOperation
        with storage.db.session() as session:
            row = session.get(StorageOperation, operation_id)
            if row is not None:
                receipt = row.receipt if isinstance(row.receipt, dict) else {}
                return {"operation_id": row.id, "kind": row.kind, "phase": row.phase,
                        "created_ns": row.created_ns, "cancel_requested": row.cancel_requested,
                        "error": row.error,
                        "receipt": {key: receipt[key] for key in
                                    ("processed", "total", "copied", "skipped", "failed",
                                     "verification", "completed_bytes", "finished_ns")
                                    if key in receipt}}
            job = session.get(LibraryRecord, operation_id)
            if job is not None and job.kind == "direct_import":
                data = job.data if isinstance(job.data, dict) else {}
                return {"operation_id": job.id, "kind": "import", "phase": data.get("phase"),
                        "created_ns": data.get("created_ns"), "finished_ns": data.get("finished_ns"),
                        "total": data.get("total"), "copied": data.get("copied"),
                        "binding_error": data.get("binding_error"), "project_error": data.get("project_error")}
    except Exception:
        return None
    return None


def _raw_siril(root, filters, records):
    if not filters.get("include_raw_output"):
        return {}
    ids = {record.get("run_id") for record in records if isinstance(record.get("run_id"), str)}
    if filters.get("run_id"):
        ids.add(filters["run_id"])
    result = {}
    directory = root / "runtime/logs/siril"
    for run_id in sorted(ids):
        if not re.fullmatch(r"[0-9a-f]{32}", run_id or ""):
            continue
        path = directory / f"{run_id}.log"
        try:
            result[f"siril/{run_id}.log"] = path.read_bytes()
        except OSError:
            continue
    return result


def build(runtime, filters):
    root = getattr(getattr(runtime, "runlog", None), "root", None)
    if root is None:
        root = getattr(getattr(runtime, "storage", None), "root", None)
    if root is None:
        root = getattr(getattr(runtime, "config", None), "data_home", None)
    if root is None:
        raise StorageError("DIAGNOSTICS_NOT_FOUND", "No data root is available")
    if filters.get("include_raw_output") and not filters.get("raw_acknowledged"):
        raise StorageError("INVALID_REQUEST", "Raw Siril output requires explicit confirmation")
    now = datetime.now(UTC)
    since, until = _window(filters, now, runtime)
    host, mcp = _selected(Path(root), filters, since, until)
    records = host + mcp
    raw = _raw_siril(Path(root), filters, records)
    if not host and not mcp and not raw:
        raise StorageError("DIAGNOSTICS_NOT_FOUND", "No matching diagnostics were found")
    roots = {Path(root)}
    redacted_host = [_redact(record, roots) for record in host]
    redacted_mcp = [_redact(record, roots) for record in mcp]
    errors = [record for record in records if record.get("error_code")]
    siril = [record for record in records if record.get("source") == "host.siril"
             or str(record.get("event", "")).startswith(("siril.", "preview."))]
    task = _task_summary(runtime, filters.get("operation_id"))
    manifest = {
        "format": "astrophoto-diagnostics",
        "generated_at": now.isoformat(),
        "range": {"since": since.isoformat(), "until": until.isoformat()},
        "filters": {key: value for key, value in filters.items() if value not in (None, False)},
        "counts": {"host": len(host), "mcp": len(mcp), "errors": len(errors), "siril": len(siril)},
        "redaction": "default: paths and sensitive detail keys removed; raw Siril output optional",
        "raw_siril_included": bool(filters.get("include_raw_output")),
        "environment": _redact(compatibility_payload(runtime), roots),
        "platform": {"os": platform.system(), "release": platform.release()},
    }
    files = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2).encode(),
        "host.jsonl": b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in redacted_host),
        "mcp.jsonl": b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in redacted_mcp),
        "errors.json": json.dumps([_redact(row, roots) for row in errors], ensure_ascii=False, indent=2).encode(),
        "siril.json": json.dumps([_redact(row, roots) for row in siril], ensure_ascii=False, indent=2).encode(),
        "tasks.json": json.dumps([_redact(task, roots)] if task else [], ensure_ascii=False, indent=2).encode(),
        "README.txt": ("AstroPhoto diagnostics. Default redaction removes paths, request/response bodies, "
                       "asset content and workflow data. Raw Siril output is included only when explicitly "
                       "selected and may contain paths and file names.\n").encode(),
    }
    files.update(raw)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            if sum(len(item) for item in files.values()) > MAX_BYTES:
                raise StorageError("DIAGNOSTICS_TOO_LARGE", "Diagnostics exceed the size limit")
            archive.writestr(name, content)
    return buffer.getvalue(), f"astrophoto-diagnostics-{now.strftime('%Y%m%d-%H%M%S')}.zip"


def request_model():
    from .schemas import DiagnosticsRequest
    return DiagnosticsRequest
