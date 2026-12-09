"""Camera presets, matched and inserted within the caller's write transaction."""

from sqlalchemy import select

from ...assets.catalog.rules import CAPTURE_PROPERTY_NAMES
from ...core.errors import FailureEvidence
from ...database.equipment_models import CameraPreset
from ..rules import invalid
from . import queries, writes


def require_camera(session, camera_id):
    camera = queries.require(session, camera_id)
    if camera.equipment_type != "camera":
        invalid("camera_id", "type_mismatch", "EQUIPMENT_TYPE_MISMATCH")
    return camera


def list_presets(session, camera_id):
    require_camera(session, camera_id)
    return list(session.scalars(select(CameraPreset).where(CameraPreset.camera_id == camera_id)
                                .order_by(CameraPreset.created_at_utc, CameraPreset.id)))


def collect(session, camera_id, values, *, automatic=False, binning_confirmed=False):
    """Return (matching or new preset, created); an ineligible automatic capture returns (None, False)."""
    require_camera(session, camera_id)
    fields = {name: values.get(name) for name in CAPTURE_PROPERTY_NAMES}
    if not any(value is not None for value in fields.values()):
        if automatic:
            return None, False
        invalid("preset", "empty")
    if (automatic and not binning_confirmed and fields["binning"] in ("1", "1x1", "1\u00d71")
            and all(value is None for key, value in fields.items() if key != "binning")):
        return None, False
    for preset in list_presets(session, camera_id):
        if all(getattr(preset, key) == value for key, value in fields.items() if key != "temperature_c"):
            temperature = fields["temperature_c"]
            existing = preset.temperature_c
            if (temperature is None and existing is None or temperature is not None and existing is not None
                    and abs(temperature - existing) <= 1):
                return preset, False
    return writes.insert_preset(session, camera_id, fields), True


def remove(session, camera_id, preset_id):
    require_camera(session, camera_id)
    preset = session.get(CameraPreset, preset_id)
    if preset is None or preset.camera_id != camera_id:
        invalid("preset_id", "missing_preset", diagnostic=FailureEvidence("delete_preset", "lookup_missing"))
    writes.remove_preset(session, preset)
