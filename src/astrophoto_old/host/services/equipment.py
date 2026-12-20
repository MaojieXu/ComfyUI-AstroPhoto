"""Equipment reads and writes shared by the HTTP routes and the MCP tools."""

from pydantic import ValidationError

from ...equipment.devices.schemas import CreateDevice, DeviceDetail, DevicePage, DeviceQuery, DeviceUpdateResult, UpdateDeviceByName
from ...equipment.http_errors import validation_error
from ...equipment.schemas import DeleteConfirmation, DeletionImpact, NameLookup
from ...equipment.trains.schemas import CreateTrain, TrainDetail, TrainPage, TrainQuery, TrainUpdateResult, UpdateTrainByName


class DeviceImpact(DeletionImpact):
    target: DeviceDetail


class TrainImpact(DeletionImpact):
    target: TrainDetail


DETAIL = {"equipment": DeviceDetail, "train": TrainDetail}
PAGE = {"equipment": DevicePage, "train": TrainPage}


class EquipmentCalls:
    """Read and write equipment records through this host's live services."""

    def __init__(self, services):
        self.services = services

    async def page(self, kind, query):
        """Return one page of devices or groups."""
        return await self.services._invoke(lambda storage: _page(storage, kind, query),
                                           response_model=PAGE[kind])

    async def resolve(self, kind, name):
        """Return one device or group by its unique name."""
        return await self.services._invoke(lambda storage: _resolve(storage, kind, name),
                                           response_model=DETAIL[kind])

    async def create(self, kind, body):
        """Register one device or group."""
        return await self.services._invoke(lambda storage: _create(storage, kind, body),
                                           response_model=DETAIL[kind])

    async def update(self, kind, body):
        """Apply the named patch within this host's active storage lease."""
        if kind == "equipment":
            return await self.services._invoke(
                lambda storage: storage.equipment.update_by_name(_parse(UpdateDeviceByName, body)),
                response_model=DeviceUpdateResult)
        return await self.services._invoke(
            lambda storage: storage.optical_trains.update_by_name(_parse(UpdateTrainByName, body)),
            response_model=TrainUpdateResult)

    async def impact(self, kind, record_id):
        """Describe the current deletion impact of one device or group."""
        return await self.services._invoke(lambda storage: _impact(storage, kind, record_id),
                                           response_model=DeviceImpact if kind == "equipment" else TrainImpact)

    async def delete(self, kind, record_id, token):
        """Delete one device or group with the token its impact issued."""
        return await self.services._invoke(lambda storage: _delete(storage, kind, record_id, token),
                                           response_model=None)


def _parse(model, values):
    try:
        return model(**values)
    except ValidationError as exc:
        raise validation_error(exc, "body") from None


def _page(storage, kind, query):
    values = {"q": query.get("q", ""), "sort": query.get("sort"), "after": query.get("after"),
              "limit": str(query.get("limit", 50))}
    if kind == "equipment":
        call = _parse(DeviceQuery, {**values, "type": query.get("type")})
        return storage.equipment.list_equipment(kind=call.kind, q=call.q, after=call.after,
                                                limit=call.limit, sort=call.sort)
    call = _parse(TrainQuery, values)
    return storage.optical_trains.list_trains(q=call.q, after=call.after, limit=call.limit, sort=call.sort)


def _resolve(storage, kind, name):
    validated = _parse(NameLookup, {"name": name})
    if kind == "equipment":
        return storage.equipment.resolve_name(validated.name)
    return storage.optical_trains.resolve_name(validated.name)


def _create(storage, kind, body):
    if kind == "equipment":
        return storage.equipment.create_equipment(_parse(CreateDevice, body))
    return storage.optical_trains.create_train(_parse(CreateTrain, body))


def _impact(storage, kind, record_id):
    if kind == "equipment":
        return storage.equipment.deletion_impact(record_id)
    return storage.optical_trains.deletion_impact(record_id)


def _delete(storage, kind, record_id, token):
    confirmation = _parse(DeleteConfirmation, {"token": token})
    if kind == "equipment":
        return storage.equipment.delete_equipment(record_id, confirmation.token)
    return storage.optical_trains.delete_train(record_id, confirmation.token)
