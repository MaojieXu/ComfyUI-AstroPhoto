"""A setup role is the type of the physical device occupying it."""

from typing import Literal, get_args

EquipmentType = Literal["camera", "primary_optics", "optical_accessory", "filter", "other"]
ProfileStatus = Literal["active", "inactive"]
EquipmentSort = Literal["original", "alphabetical"]

# Declaration order is the display order for setup members and availability reasons.
EQUIPMENT_TYPES = get_args(EquipmentType)
PROFILE_STATUSES = get_args(ProfileStatus)


def name_key(value: str) -> str:
    """Use the same spelling rules for stored keys and literal searches."""
    return value.strip().casefold()
