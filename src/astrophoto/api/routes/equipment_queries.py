"""HTTP query strings use decimal limits. MCP keeps the strict integer contract."""

from pydantic import field_validator

from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import EquipmentUsageInput
from ...schemas.equipment_setup import EquipmentSetupListInput, EquipmentSetupUsageInput
from ...schemas.schema_models import ProtocolQueryModel
from .asset_queries import parse_decimal_query_value


class HttpPageQueryModel(ProtocolQueryModel):
    """Parse strict HTTP page-size query values for equipment resources."""

    @field_validator("maximum_item_count", mode="before", check_fields=False)
    @classmethod
    def parse_page_limit(cls, encoded_limit_value: object) -> int:
        """Parse one canonical decimal page-size query value."""
        return parse_decimal_query_value(encoded_limit_value, "page size")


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
