"""Device persistence mutations in the service's active write transaction."""

from ...database.equipment_models import Equipment
from ..writes import insert_record, now, revise_record
from .schemas import CreateDevice, PatchDevice


def create(session, body: CreateDevice):
    return insert_record(session, Equipment, body.model_dump())


def patch(session, device, body: PatchDevice):
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", **body.model_dump(exclude_unset=True))


def set_archived(session, device, archived):
    archived_at = (device.archived_at_utc or now()) if archived else None
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", archived_at_utc=archived_at)


def remove(session, device):
    session.delete(device)
