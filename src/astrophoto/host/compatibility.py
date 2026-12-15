"""Report the host and frontend versions against the verified range."""

from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, version

# Only versions exercised by this repository's verification matrix are advertised.
BACKEND = ((0, 46, 0), (0, 46, 1))
FRONTEND = ((1, 59, 6), (1, 59, 7))


def _parts(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?(?:[-+].*)?", str(value or "").strip())
    if not match:
        return None
    return tuple(int(item or 0) for item in match.groups())


def _range_state(value, bounds):
    parsed = _parts(value)
    if parsed is None:
        return "unverified", None
    low, high = bounds
    return ("supported" if low <= parsed < high else "unsupported"), parsed


def _frontend_version():
    try:
        return version("comfyui_frontend_package")
    except (PackageNotFoundError, ValueError, OSError):
        return None


def _backend_version():
    try:
        import comfyui_version
        return comfyui_version.__version__
    except (ImportError, AttributeError):
        return None


def _component(component, detected, bounds, label=None):
    state, parsed = _range_state(detected, bounds)
    return {
        "component": component,
        "label": label or component,
        "detected": detected,
        "supported": state == "supported",
        "state": state,
        "range": "=%d.%d.%d" % bounds[0],
    }


def payload(_runtime):
    """Report the two components loaded by this distribution."""
    backend = _component("backend", _backend_version(), BACKEND, "ComfyUI")
    frontend = _component("frontend", _frontend_version(), FRONTEND, "Frontend")
    states = {item["state"] for item in (backend, frontend)}
    overall = "unsupported" if "unsupported" in states else "unverified" if "unverified" in states else "supported"
    return {"state": overall, "components": [backend, frontend]}
