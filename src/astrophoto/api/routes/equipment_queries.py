"""HTTP query strings use decimal limits. MCP keeps the strict integer contract."""

from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import EquipmentUsageInput
from ...schemas.equipment_setup import EquipmentSetupListInput, EquipmentSetupUsageInput
from ...schemas.schema_models import HttpPageQueryModel


class EquipmentListQueryModel(HttpPageQueryModel, EquipmentListInput):
    """Parse HTTP query parameters for equipment list requests."""

    pass


class SetupListQueryModel(HttpPageQueryModel, EquipmentSetupListInput):
    """Parse HTTP query parameters for equipment setup list requests."""

    pass


class EquipmentUsageQueryModel(HttpPageQueryModel, EquipmentUsageInput):
    """Parse HTTP query parameters for equipment usage requests."""

    pass


class SetupUsageQueryModel(HttpPageQueryModel, EquipmentSetupUsageInput):
    """Parse HTTP query parameters for equipment setup usage requests."""

    pass
