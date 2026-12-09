"""Device persistence mutations in the service's active write transaction."""

from uuid import uuid4

from ...database.equipment_models import CameraPreset, Equipment
from ..writes import insert_record, now, revise_record
from .schemas import CreateDevice, PatchDevice


def create(session, body: CreateDevice):
    return insert_record(session, Equipment, body.model_dump())


def patch(session, device, body: PatchDevice):
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", "apply_device_change",
                  **body.model_dump(exclude_unset=True))


def set_archived(session, device, archived):
    archived_at = (device.archived_at_utc or now()) if archived else None
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", "apply_device_change", archived_at_utc=archived_at)


def remove(session, device):
    session.delete(device)


def insert_preset(session, camera_id, fields):
    preset = CameraPreset(id=str(uuid4()), camera_id=camera_id, created_at_utc=now(), **fields)
    session.add(preset)
    session.flush()
    return preset


def remove_preset(session, preset):
    session.delete(preset)
