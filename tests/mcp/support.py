"""Shared constants and doubles for the MCP tool tests."""

HOST_URL = "http://127.0.0.1:8188"
HOST_INSTANCE = "11111111-1111-4111-8111-111111111111"


class HostServicesDouble:
    """Stand in for the host-injected services and record what a tool asks for."""

    def __init__(self, item=None, *, failure=None, failures=None, registered=True, phase="ready",
                 instance_id=HOST_INSTANCE, page=None, impact=None, token="a" * 64):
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
