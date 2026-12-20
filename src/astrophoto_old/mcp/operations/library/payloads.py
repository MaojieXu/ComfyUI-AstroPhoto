"""Wire payloads built from library tool inputs."""

from ...protocol.annotations import UNSET


def equipment_fields(equipment):
    if equipment is UNSET:
        return {}
    if equipment is None:
        return {"equipment_group": None, "filter_name": None, "filter_state": "unknown"}
    return equipment.model_dump(exclude_unset=True)
