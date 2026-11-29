"""Validate train components and optical snapshots."""

from ..core.errors import StorageError
from ..database.equipment_models import Equipment
from sqlalchemy import select
from .schemas import invalid

ROLES = {
    "camera_id": "camera", "primary_optics_id": "primary_optics",
    "accessory_id": "optical_accessory", "filter_ids": "filter", "other_ids": "other",
}


def component_ids(draft, field):
    value = draft[field]
    return value if field.endswith("_ids") else [value] if value else []


def train_members(session, train):
    if (any(item is not None and not isinstance(item, str)
            for item in (train.camera_id, train.primary_optics_id, train.accessory_id))
            or not isinstance(train.filter_ids, list) or not isinstance(train.other_ids, list)
            or any(not isinstance(item, str) for item in (*train.filter_ids, *train.other_ids))
            or any(len(items) > 50 or len(set(items)) != len(items) for items in (train.filter_ids, train.other_ids))):
        raise StorageError("RECOVERY_REQUIRED", "Equipment group contains invalid member references")
    ids = [train.camera_id, train.primary_optics_id, train.accessory_id, *train.filter_ids, *train.other_ids]
    devices = list(session.scalars(select(Equipment).where(Equipment.id.in_(ids))))
    kinds = {device.id: device.equipment_type for device in devices}
    if any(item is not None and item not in kinds for item in ids):
        raise StorageError("RECOVERY_REQUIRED", "Equipment group references missing equipment")
    for field, kind in ROLES.items():
        for member_id in component_ids({field: getattr(train, field)}, field):
            if kinds[member_id] != kind:
                raise StorageError("RECOVERY_REQUIRED", "Equipment group references an incorrect equipment type")
    return devices


def validate_train_components(session, draft, previous=None):
    for field, kind in ROLES.items():
        retained = set(component_ids(previous, field)) if previous else set()
        for equipment_id in component_ids(draft, field):
            entity = session.get(Equipment, equipment_id)
            if entity is None:
                invalid(field, "missing_equipment")
            if entity.equipment_type != kind:
                invalid(field, "type_mismatch", "EQUIPMENT_TYPE_MISMATCH")
            if entity.archived_at_utc and equipment_id not in retained:
                invalid(field, "archived_equipment")
