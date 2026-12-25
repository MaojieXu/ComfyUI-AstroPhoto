"""A setup role is the type of the physical device occupying it."""

from typing import Literal, get_args

type EquipmentTypeKind = Literal["camera", "primary_optics", "optical_accessory", "filter", "other"]
type ProfileStatusKind = Literal["active", "inactive"]
type EquipmentSortField = Literal["created", "name"]

# Declaration order is the display order for setup members and availability reasons.
EQUIPMENT_TYPE_KINDS = get_args(EquipmentTypeKind.__value__)
PROFILE_STATUS_KINDS = get_args(ProfileStatusKind.__value__)


def normalize_search_name_key(declared_name_value: str) -> str:
    """Normalize a name for stored keys and literal searches.

    Args:
        declared_name_value: User-provided equipment or asset name.
    """
    return declared_name_value.strip().casefold()
