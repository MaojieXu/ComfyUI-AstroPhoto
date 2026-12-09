"""Report implemented capabilities, never infer availability from directories."""

import logging

from ..core.errors import StorageError
from ..host.compatibility import payload as compatibility_payload

logger = logging.getLogger(__name__)


def capabilities(*, node_registered: bool, routes_registered: bool, trusted_local: bool = False) -> dict:
    result = {
        "status_api": {"available": routes_registered, "reason": None if routes_registered else "not_registered"},
        "canvas_bridge": {"available": routes_registered and trusted_local,
                          "reason": "not_registered" if not routes_registered else
                          None if trusted_local else "local_storage_disabled"},
    }
    for name in ("storage", "assets", "software", "processing", "knowledge", "memory", "experiments"):
        result[name] = {"available": False, "reason": "not_implemented"}
    return result


def storage_capabilities(runtime, snapshot, storage) -> dict:
    reason = (snapshot.get("error") or {}).get("code")
    if storage is None:
        reason = reason or ("STORAGE_NOT_OPEN" if snapshot["status"] in {"not_open", "opening"} else
                            "STORAGE_UNAVAILABLE")
    else:
        try:
            storage.db.health()
        except StorageError as exc:
            reason = exc.code
        except Exception:
            logger.exception("Storage health check failed unexpectedly")
            reason = "INTERNAL_STORAGE_ERROR"
    ready = reason is None
    domain_reason = reason or ("not_registered" if not runtime.routes_registered else
                               "local_storage_disabled" if not runtime.trusted_local else None)
    bundle = runtime.processing_bundle
    software_reason = domain_reason or ("not_implemented" if bundle is None else None)
    processing_reason = software_reason
    if bundle is not None and processing_reason is None:
        state = bundle.processing_state()
        processing_reason = None if state == "ready" else state
    return {
        **{name: {"available": domain_reason is None, "reason": domain_reason}
           for name in ("equipment", "optical_trains")},
        "software": {"available": software_reason is None, "reason": software_reason},
        "processing": {"available": processing_reason is None, "reason": processing_reason},
        "storage": {"available": ready, "reason": reason},
        "database": {"available": ready, "reason": reason},
        "diagnostics": (runtime.runlog.capabilities() if getattr(runtime, "runlog", None) is not None
                        else {"available": False, "reason": "store_not_attached"}),
        "assets": {"available": ready and runtime.trusted_local,
                   "reason": reason or (None if runtime.trusted_local else "local_storage_disabled")},
    }


def status_payload(runtime) -> dict:
    registered = runtime.node_registered()
    active = capabilities(node_registered=registered, routes_registered=runtime.routes_registered,
                          trusted_local=runtime.trusted_local)
    snapshot, storage = runtime.lifecycle.view()
    active.update(storage_capabilities(runtime, snapshot, storage))
    healthy = snapshot["status"] in {"not_open", "opening"} or active["database"]["available"]
    # The public endpoint reports availability. Authorized callers can obtain detail from /storage.
    snapshot = {**snapshot, "notices": [], "notice_error": None}
    snapshot.pop("reset", None)
    if snapshot.get("error") is not None:
        code = snapshot["error"]["code"]
        snapshot["error"] = {"code": code, "message": code}
    return {
        "extension": {"id": runtime.config.extension_id, "version": runtime.config.version},
        "api_version": "v1",
        "status": "ok" if registered and runtime.routes_registered and healthy else "degraded",
        "runtime": {"node_registered": registered, "routes_registered": runtime.routes_registered},
        "data_home": snapshot["data_root"]["path"],
        "storage_instance_id": snapshot["storage_instance_id"],
        **(runtime.runlog.notification_identity() if getattr(runtime, "runlog", None) is not None else {}),
        "storage": snapshot,
        "capabilities": active,
        "compatibility": compatibility_payload(runtime),
    }
