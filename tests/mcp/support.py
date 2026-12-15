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

    async def _call(self, action, *args):
        self.calls.append((action, *args))
        if action in self.failures:
            raise self.failures[action]
        result = self.results.get(action)
        return deepcopy(result(*args) if callable(result) else result)

    async def list_assets(self, filters):
        return await self._call("list_assets", filters)

    async def resolve(self, request):
        return await self._call("resolve", request)

    async def update_asset(self, request):
        return await self._call("update_asset", request)

    async def list_subframes(self, request):
        return await self._call("list_subframes", request)

    async def inspect_folder(self, request, query):
        return await self._call("inspect_folder", request, query)

    async def calibration_candidates(self, filters):
        return await self._call("calibration_candidates", filters)

    async def import_candidates(self, body, query):
        return await self._call("import_candidates", body, query)

    async def bind_calibration_by_name(self, body):
        return await self._call("bind_calibration_by_name", body)

    async def batch_calibration(self, body):
        return await self._call("batch_calibration", body)

    async def deletion_impact(self, request):
        return await self._call("deletion_impact", request)

    async def delete_named(self, request):
        return await self._call("delete_named", request)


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

    async def submit(self, operation_id, sources, catalog, project):
        return await self._call("submit", operation_id, sources, catalog, project)

    async def append(self, operation_id, collection_name, sources):
        return await self._call("append", operation_id, collection_name, sources)

    async def status(self, operation_id):
        return await self._call("status", operation_id)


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

    async def project_read(self, query, *, project_id=None):
        return await self._call("project_read", query, project_id)

    async def project_create(self, body):
        return await self._call("project_create", body)

    async def project_update(self, project_id, body):
        return await self._call("project_update", project_id, body)

    async def project_add_folders(self, project_id, body):
        return await self._call("project_add_folders", project_id, body)

    async def project_add_references(self, project_id, body):
        return await self._call("project_add_references", project_id, body)

    async def project_update_node(self, project_id, node_id, body):
        return await self._call("project_update_node", project_id, node_id, body)

    async def project_remove(self, project_id, node_id, expected_impact):
        return await self._call("project_remove", project_id, node_id, expected_impact)


def canvas_services(session, outcomes, target=None):
    """Run an actual canvas edit service against a scripted browser page."""
    from astrophoto.host.canvas_bridge import CanvasBridge
    from astrophoto.host.services.canvas import CanvasCalls
    from astrophoto.workflow.canvas.service import CanvasBroker

    broker = CanvasBroker(CanvasBridge())
    runtime = SimpleNamespace(trusted_local=True, routes_registered=True,
                              node_registered=lambda: True, canvas=broker)
    replies = iter(outcomes)

    class Page:
        closed = False

        async def send_json(self, data):
            if data["action"] == "draft_list":
                reply = dict(state="completed", canvases=[dict(canvas_id=target, active=True, name="A", modified=True)])
            else:
                assert data["action"] == "draft_update"
                reply = dict(canvas_id=target, node_id=data["node_id"], parameters=data["parameters"],
                             render="local")
                reply.update(next(replies))
            broker.finish(session, data["command_id"], reply)

    broker.bridge.pages[session] = Page()
    broker.bridge.scoped_node_pages.add(session)
    return HostServicesDouble(canvas=CanvasCalls(runtime))


class HostServicesDouble:
    """Stand in for the host-injected services and record what a tool asks for."""

    def __init__(self, item=None, *, failure=None, failures=None, registered=True, phase="ready",
                 page=None, impact=None, token="a" * 64, library=None, imports=None,
                 projects=None, canvas=None):
        self.item = item
        self.failures = {action: failure for action in
                         ("binding", "page", "resolve", "create", "impact", "delete")} if failure else {}
        self.failures.update(failures or {})
        self.registered = registered
        self.phase = phase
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

    def readiness(self):
        return self.registered, self.phase

    def _record(self, action, *args):
        self.calls.append((action, *args))
        if action in self.failures:
            raise self.failures[action]

    async def page(self, kind, query):
        self._record("page", kind, query)
        return dict(self.page_result)

    async def resolve(self, kind, name):
        self._record("resolve", kind, name)
        return dict(self.item or {})

    async def create(self, kind, body):
        self._record("create", kind, body)
        return dict(self.item or {})

    async def impact(self, kind, record_id):
        self._record("impact", kind, record_id)
        return dict(self.impact_result or {})

    async def delete(self, kind, record_id, token):
        self._record("delete", kind, record_id, token)
