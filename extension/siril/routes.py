"""Siril capability HTTP routes with shared request authorization."""

from functools import partial
from time import monotonic

from ._dependencies import contract, errors, runlog
from .commands import catalogue
from .preview_routes import preview_routes
from .schemas import CommandCatalogue, SoftwareDiscovery, SoftwareEnabled, SoftwarePath, SoftwareStatus


def status(bundle, _service, _call):
    return bundle.software.status()


def discover(bundle, _service, _call):
    started = monotonic()
    try:
        result = bundle.software.discover()
    except Exception as exc:
        _failure("search", "search_software", started, exc)
        raise
    candidates = result["candidates"]
    counts = {}
    for candidate in candidates:
        if candidate["state"] != "ready":
            code = candidate["state"]
            counts[code] = counts.get(code, 0) + 1
    attrs = {"action": "search", "candidate_count": len(candidates),
             "available_count": sum(candidate["state"] == "ready" for candidate in candidates)}
    if counts:
        attrs["error_counts"] = counts
    runlog.record("siril.software", "finished", outcome="succeeded", stage="search_software",
                  duration_ms=(monotonic() - started) * 1000, source="host.siril", attrs=attrs)
    return result


def save(bundle, _service, call):
    started = monotonic()
    action = "bind_or_replace"

    def classified(value):
        nonlocal action
        action = value

    try:
        result = bundle.software.save(call.body.path, on_binding=classified)
    except Exception as exc:
        _failure(action, "bind_software", started, exc)
        raise
    _success(action, "bind_software", started)
    return result


def clear(bundle, _service, _call):
    return _change("clear", bundle.software.clear)


def set_enabled(bundle, _service, call):
    action = "enable" if call.body.enabled else "disable"
    return _change(action, lambda: bundle.software.set_enabled(call.body.enabled))


def _success(action, stage, started):
    runlog.record("siril.software", "finished", outcome="succeeded", stage=stage,
                  duration_ms=(monotonic() - started) * 1000, source="host.siril", attrs={"action": action})


def _failure(action, stage, started, exc):
    evidence = exc.diagnostic if isinstance(exc, errors.StorageError) else None
    attrs = {"action": action}
    if not isinstance(exc, errors.StorageError):
        attrs.update(exception_type=type(exc).__name__, missing_evidence="specific_software_cause")
    runlog.record("siril.software", "finished", outcome="failed", stage=evidence.stage if evidence else stage,
                  reason_code=evidence.reason_code if evidence else "handler_exception",
                  error_code=exc.code if isinstance(exc, errors.StorageError) else "INTERNAL_STORAGE_ERROR",
                  failure_role="primary", duration_ms=(monotonic() - started) * 1000,
                  source="host.siril", attrs=attrs)


def _change(action, operation):
    started = monotonic()
    try:
        result = operation()
    except Exception as exc:
        _failure(action, "configure_software", started, exc)
        raise
    _success(action, "configure_software", started)
    return result


def commands(_service, _call):
    return catalogue()


def spcc_references(bundle, service, _runtime, _request, _body):
    from .nodes.spcc import list_spcc_references

    return list_spcc_references(service, bundle.software, lambda: None)


def siril_routes(bundle):
    def route(method, path, action, response, body=None):
        return contract.RouteSpec(method, path, action, group="siril", auth="storage",
                                  body_model=body, response_model=response)

    software = "/software/siril"
    return [
        route("GET", software, partial(status, bundle), SoftwareStatus),
        route("POST", software + "/discover", partial(discover, bundle), SoftwareDiscovery),
        route("PUT", software, partial(save, bundle), SoftwareStatus, SoftwarePath),
        route("DELETE", software, partial(clear, bundle), SoftwareStatus),
        route("PUT", software + "/enabled", partial(set_enabled, bundle), SoftwareStatus, SoftwareEnabled),
        route("GET", software + "/commands", commands, CommandCatalogue),
        ("GET", "/siril/spcc-references", partial(spcc_references, bundle), 200),
        *preview_routes(bundle),
    ]
