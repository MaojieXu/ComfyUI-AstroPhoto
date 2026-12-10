"""Device persistence mutations in the service's active write transaction."""

from uuid import uuid4

from sqlalchemy import delete

from ...database.equipment_models import CameraPreset, Equipment
from .. import change_log
from ..queries import columns
from ..writes import insert_record, now, revise_record
from .schemas import CreateDevice, PatchDevice


def create(session, body: CreateDevice):
    device = insert_record(session, Equipment, body.model_dump())
    change_log.stage(session, "device", "create", after=columns(device))
    return device


def patch(session, device, body: PatchDevice):
    before = columns(device)
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", "apply_device_change",
                  **body.model_dump(exclude_unset=True))
    change_log.stage(session, "device", "update", before=before, after=columns(device))


def remove(session, device):
    change_log.stage(session, "device", "delete", before=columns(device))
    session.execute(delete(CameraPreset).where(CameraPreset.camera_id == device.id))
    revise_record(session, device, "EQUIPMENT_VERSION_CONFLICT", "delete_equipment", deleted_at_utc=now())


def insert_preset(session, camera_id, fields):
    preset = CameraPreset(id=str(uuid4()), camera_id=camera_id, created_at_utc=now(), **fields)
    session.add(preset)
    session.flush()
    change_log.stage(session, "preset", "create", after=columns(preset))
    return preset


def remove_preset(session, preset):
    change_log.stage(session, "preset", "delete", before=columns(preset))
    session.delete(preset)
