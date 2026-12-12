"""Shared constants and doubles for the MCP tool tests."""

from copy import deepcopy
from types import SimpleNamespace

HOST_URL = "http://127.0.0.1:8188"
HOST_INSTANCE = "11111111-1111-4111-8111-111111111111"


class LibraryCalls:
    """Stand in for the injected catalog services and record what a tool asks for."""

    def __init__(self, results=None, *, failures=None):
        self.results = results or {}
        self.failures = failures or {}
        self.calls = []

    async def _call(self, action, instance_id, *args):
        self.calls.append((action, instance_id, *args))
        if action in self.failures:
            raise self.failures[action]
        result = self.results.get(action)
        return deepcopy(result(*args) if callable(result) else result)

    async def list_assets(self, instance_id, filters):
        return await self._call("list_assets", instance_id, filters)

    async def resolve(self, instance_id, request):
        return await self._call("resolve", instance_id, request)

    async def update_asset(self, instance_id, request):
        return await self._call("update_asset", instance_id, request)

    async def list_subframes(self, instance_id, request):
        return await self._call("list_subframes", instance_id, request)

    async def inspect_folder(self, instance_id, request, query):
        return await self._call("inspect_folder", instance_id, request, query)

    async def calibration_candidates(self, instance_id, filters):
        return await self._call("calibration_candidates", instance_id, filters)

    async def import_candidates(self, instance_id, body, query):
        return await self._call("import_candidates", instance_id, body, query)

    async def bind_calibration_by_name(self, instance_id, body):
        return await self._call("bind_calibration_by_name", instance_id, body)

    async def batch_calibration(self, instance_id, body):
        return await self._call("batch_calibration", instance_id, body)

    async def deletion_impact(self, instance_id, request):
        return await self._call("deletion_impact", instance_id, request)

    async def delete_named(self, instance_id, request):
        return await self._call("delete_named", instance_id, request)


class ImportCalls:
    """Stand in for the injected import services and record what a tool asks for."""

    def __init__(self, results=None, *, failures=None):
        self.results = results or {}
        self.failures = failures or {}
        self.calls = []

    async def _call(self, action, *args):
        self.calls.append((action, *args))
        if action in self.failures:
            raise self.failures[action]
        result = self.results.get(action)
        return deepcopy(result(*args) if callable(result) else result)

    async def submit(self, instance_id, operation_id, sources, catalog, project):
        return await self._call("submit", instance_id, operation_id, sources, catalog, project)

    async def append(self, instance_id, operation_id, collection_name, sources):
        return await self._call("append", instance_id, operation_id, collection_name, sources)

    async def status(self, source_instance_id, operation_id):
        return await self._call("status", source_instance_id, operation_id)


class ProjectCalls:
    """Stand in for the injected project services and record what a tool asks for."""

    WRITES = frozenset({"project_create", "project_update", "project_add_folders", "project_add_references",
                        "project_update_node", "project_remove"})

    def __init__(self, results=None, *, failures=None):
        self.results = results or {}
        self.failures = failures or {}
        self.calls = []

    async def _call(self, action, *args):
        self.calls.append((action, *args))
        if action in self.failures:
            raise self.failures[action]
        result = self.results.get(action)
        return deepcopy(result(*args) if callable(result) else result)

    def writes(self):
        return [call for call in self.calls if call[0] in self.WRITES]

    async def project_read(self, instance_id, query, *, project_id=None):
        return await self._call("project_read", instance_id, query, project_id)

    async def project_create(self, instance_id, body):
        return await self._call("project_create", instance_id, body)

    async def project_update(self, instance_id, project_id, body):
        return await self._call("project_update", instance_id, project_id, body)

    async def project_add_folders(self, instance_id, project_id, body):
        return await self._call("project_add_folders", instance_id, project_id, body)

    async def project_add_references(self, instance_id, project_id, body):
        return await self._call("project_add_references", instance_id, project_id, body)

    async def project_update_node(self, instance_id, project_id, node_id, body):
        return await self._call("project_update_node", instance_id, project_id, node_id, body)

    async def project_remove(self, instance_id, project_id, node_id, expected_impact):
        return await self._call("project_remove", instance_id, project_id, node_id, expected_impact)


def canvas_services(session, outcomes):
    """Run an actual canvas edit service against a scripted browser page."""
    from astrophoto.host.canvas_bridge import CanvasBridge
    from astrophoto.host.services.canvas import CanvasCalls
    from astrophoto.workflow.canvas.service import CanvasBroker

    broker = CanvasBroker(CanvasBridge())
    runtime = SimpleNamespace(runtime_instance_id=HOST_INSTANCE, trusted_local=True, routes_registered=True,
                              node_registered=lambda: True, canvas=broker)
    replies = iter(outcomes)

    class Page:
        closed = False

        async def send_json(self, data):
            assert data["action"] == "apply"
            reply = {"target_id": data["target_id"], **next(replies)}
            if reply["state"] == "completed":
                reply["results"] = [{"index": 0, "action": "add_node", "node_id": 1}]
            broker.finish(session, data["command_id"], reply)

    broker.bridge.pages[session] = Page()
    broker.bridge.scoped_node_pages.add(session)
    return HostServicesDouble(canvas=CanvasCalls(runtime))


class HostServicesDouble:
    """Stand in for the host-injected services and record what a tool asks for."""

    def __init__(self, item=None, *, failure=None, failures=None, registered=True, phase="ready",
                 instance_id=HOST_INSTANCE, page=None, impact=None, token="a" * 64, library=None, imports=None,
                 projects=None, canvas=None):
        self.item = item
        self.failures = {action: failure for action in
                         ("binding", "page", "resolve", "create", "impact", "delete")} if failure else {}
        self.failures.update(failures or {})
        self.registered = registered
        self.phase = phase
        self.instance_id = instance_id
        self.token = token
        self.page_result = page if page is not None else {
            "items": [item] if item else [], "total": 1 if item else 0, "next": None}
        self.impact_result = impact
        self.calls = []
        self.equipment = self
        self.library = library if library is not None else LibraryCalls()
        self.imports = imports if imports is not None else ImportCalls()
        self.projects = projects if projects is not None else ProjectCalls()
        self.canvas = canvas

    async def binding(self):
        return {"base_url": HOST_URL, "registered": self.registered, "phase": self.phase,
                "storage_instance_id": self.instance_id if self.phase == "ready" else None}

    def _record(self, action, *args):
        self.calls.append((action, *args))
        if action in self.failures:
            raise self.failures[action]

    async def page(self, instance_id, kind, query):
        self._record("page", instance_id, kind, query)
        return dict(self.page_result)

    async def resolve(self, instance_id, kind, name):
        self._record("resolve", instance_id, kind, name)
        return dict(self.item or {})

    async def create(self, instance_id, kind, body):
        self._record("create", instance_id, kind, body)
        return dict(self.item or {})

    async def impact(self, instance_id, kind, record_id):
        self._record("impact", instance_id, kind, record_id)
        return dict(self.impact_result or {})

    async def delete(self, instance_id, kind, record_id, token):
        self._record("delete", instance_id, kind, record_id, token)
