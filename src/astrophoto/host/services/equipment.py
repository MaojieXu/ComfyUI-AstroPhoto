"""Equipment reads shared by the HTTP route and the MCP tool."""

from pydantic import ValidationError

from ...equipment.devices.schemas import DeviceDetail
from ...equipment.http_errors import validation_error
from ...equipment.schemas import NameLookup


class EquipmentCalls:
    """Resolve equipment records through this host's live service."""

    def __init__(self, services):
        self.services = services

    async def resolve(self, instance_id, name):
        """Return one device detail from the storage instance the caller is bound to."""
        return await self.services._invoke(instance_id, lambda storage: _resolve_name(storage, name),
                                           response_model=DeviceDetail)


def _resolve_name(storage, name):
    try:
        validated = NameLookup(name=name)
    except ValidationError as exc:
        raise validation_error(exc, "body") from None
    return storage.equipment.resolve_name(validated.name)
