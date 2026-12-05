"""Siril capability HTTP routes with shared request authorization."""

from functools import partial

from ._dependencies import contract
from .commands import catalogue
from .preview_routes import preview_routes
from .schemas import CommandCatalogue, SoftwareDiscovery, SoftwareEnabled, SoftwarePath, SoftwareStatus


def status(bundle, _service, _call):
    return bundle.software.status()


def discover(bundle, _service, _call):
    return bundle.software.discover()


def save(bundle, _service, call):
    return bundle.software.save(call.body.path)


def clear(bundle, _service, _call):
    return bundle.software.clear()


def set_enabled(bundle, _service, call):
    return bundle.software.set_enabled(call.body.enabled)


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
