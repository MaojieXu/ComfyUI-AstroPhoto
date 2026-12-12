"""Shared constants and doubles for the MCP tool tests."""

HOST_URL = "http://127.0.0.1:8188"
HOST_INSTANCE = "11111111-1111-4111-8111-111111111111"


class HostServicesDouble:
    """Stand in for the host-injected services and record what a tool asks for."""

    def __init__(self, item=None, *, failure=None, registered=True, phase="ready", instance_id=HOST_INSTANCE):
        self.item = item
        self.failure = failure
        self.registered = registered
        self.phase = phase
        self.instance_id = instance_id
        self.calls = []
        self.equipment = self

    async def binding(self):
        return {"base_url": HOST_URL, "registered": self.registered, "phase": self.phase,
                "storage_instance_id": self.instance_id if self.phase == "ready" else None}

    async def resolve(self, instance_id, name):
        self.calls.append((instance_id, name))
        if self.failure is not None:
            raise self.failure
        return dict(self.item or {})
