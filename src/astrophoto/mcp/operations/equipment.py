"""Progressive equipment discovery. Acquire storage only for a real operation."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from ...schemas.equipment import (
    EquipmentListInput,
    EquipmentPageResponse,
    EquipmentProfileCreateInput,
    EquipmentProfileDetailRecord,
)
from ...schemas.equipment_common import (
    DeletedEquipmentResource,
    EquipmentDeletionImpactRecord,
    EquipmentUsagePage,
)
from ...schemas.equipment_setup import (
    EquipmentSetupCreateSelectionInput,
    EquipmentSetupDetailRecord,
    EquipmentSetupListInput,
    EquipmentSetupPageResponse,
)
from ...services import LibraryServiceRegistry
from ..discovery import PublicOperationDefinition
from . import construct_storage_operation
from .equipment_inputs import (
    EquipmentReadTarget,
    EquipmentUpdateInput,
    EquipmentUsageQueryInput,
    ResourceDeleteInput,
    SetupUpdateInput,
    SetupUsageQueryInput,
)

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication

OPERATION_CATEGORY_NAME = "equipment"
OPERATION_DESCRIPTION_TEXT = "Manage physical equipment and named imaging setups."


def build_domain_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
    *,
    operation_visibility_predicate: Callable[[], bool] = lambda: True,
    can_read_operation: Callable[[], bool] = lambda: True,
    can_write_operation: Callable[[], bool] = lambda: True,
) -> list[PublicOperationDefinition]:
    """Declare equipment operations and their shared storage-backed handlers.

    Args:
        application_runtime_owner: Application runtime owning library storage.
        operation_visibility_predicate: Dynamic category visibility check.
        can_read_operation: Dynamic read permission check.
        can_write_operation: Dynamic write permission check.

    Returns:
        Declared equipment and setup operations for the catalog.
    """
    construct_domain_operation = partial(
        construct_storage_operation,
        application_runtime_owner,
        storage_operation_category=OPERATION_CATEGORY_NAME,
        operation_visibility_predicate=operation_visibility_predicate,
        can_read_operation=can_read_operation,
        can_write_operation=can_write_operation,
    )

    return [
        construct_domain_operation(
            storage_operation_name="equipment_list",
            storage_operation_description=(
                "Use q for device name or product, or exact_name for a full device name. Use status=all to include inactive devices."
            ),
            storage_operation_model=EquipmentListInput,
            operation_output_model=EquipmentPageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.list_equipment_profiles(validated_operation_input)
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_get",
            storage_operation_description="Use either id or name (exact). Read the device including current row_version and capture history.",
            storage_operation_model=EquipmentReadTarget,
            operation_output_model=EquipmentProfileDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.get_equipment_profile(validated_operation_input.equipment_target_value)
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_create",
            storage_operation_description="Create a physical device. Only cameras accept specifications. Same model devices need distinct names.",
            storage_operation_model=EquipmentProfileCreateInput,
            operation_output_model=EquipmentProfileDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.create_equipment_profile(validated_operation_input)
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_update",
            storage_operation_description=(
                "Patch by integer id and expected_version. name renames the device. Changing type requires no references or history. Leaving camera clears CFA."
            ),
            storage_operation_model=EquipmentUpdateInput,
            operation_output_model=EquipmentProfileDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.update_equipment_profile(
                    validated_operation_input.target_resource_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_usage",
            storage_operation_description=(
                "Use either id or name (exact). List referencing setups (including inactive ones) and assets. Use relation=equipment_setup for setups only. Pass next_cursor as after."
            ),
            storage_operation_model=EquipmentUsageQueryInput,
            operation_output_model=EquipmentUsagePage,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.list_equipment_usage(
                    validated_operation_input.equipment_target_value,
                    validated_operation_input,
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_deletion_impact",
            storage_operation_description=(
                "Use either id or name (exact). Check device deletion blockers. Present the scope to the user before using any confirmation."
            ),
            storage_operation_model=EquipmentReadTarget,
            operation_output_model=EquipmentDeletionImpactRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.read_equipment_deletion_impact(
                    validated_operation_input.equipment_target_value
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_delete",
            storage_operation_description="Delete the device only after explicit confirmation of the previewed scope. References block deletion.",
            storage_operation_model=ResourceDeleteInput,
            operation_output_model=DeletedEquipmentResource,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_device_service.delete_equipment_profile(
                    validated_operation_input.target_resource_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_list",
            storage_operation_description=(
                "Use q for setup or member name or product, or exact_name for a full setup name only. Keep filters when paging."
            ),
            storage_operation_model=EquipmentSetupListInput,
            operation_output_model=EquipmentSetupPageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.list_setup_profiles(validated_operation_input)
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_get",
            storage_operation_description="Use either id or name (exact). Read the setup including current row_version and capture history.",
            storage_operation_model=EquipmentReadTarget,
            operation_output_model=EquipmentSetupDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.get_setup_profile(validated_operation_input.equipment_target_value)
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_create",
            storage_operation_description=(
                "Create or save as a new setup. Require camera or camera_id. Choose exact active device names or IDs per role, "
                "never both. No model matching. Order optical accessories from optics to camera."
            ),
            storage_operation_model=EquipmentSetupCreateSelectionInput,
            operation_output_model=EquipmentSetupDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.create_setup_profile(validated_operation_input)
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_update",
            storage_operation_description=(
                "Patch by setup id and expected_version. Choose exact device names or IDs per role, never both. "
                "Replace supplied lists in full. Use null to clear primary optics. Save used optical changes as a new setup."
            ),
            storage_operation_model=SetupUpdateInput,
            operation_output_model=EquipmentSetupDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.update_setup_profile(
                    validated_operation_input.target_resource_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_usage",
            storage_operation_description=(
                "Use either id or name (exact). List referencing assets. Omit relation. Pass next_cursor as after for the next page."
            ),
            storage_operation_model=SetupUsageQueryInput,
            operation_output_model=EquipmentUsagePage,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.list_setup_usage_assets(
                    validated_operation_input.equipment_target_value,
                    validated_operation_input,
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_deletion_impact",
            storage_operation_description=(
                "Use either id or name (exact). Check setup deletion blockers. Present the scope to the user before using any confirmation."
            ),
            storage_operation_model=EquipmentReadTarget,
            operation_output_model=EquipmentDeletionImpactRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.read_setup_deletion_impact(
                    validated_operation_input.equipment_target_value
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="equipment_setup_delete",
            storage_operation_description=(
                "Delete the setup only after explicit confirmation of the previewed scope. Member devices are preserved."
            ),
            storage_operation_model=ResourceDeleteInput,
            operation_output_model=DeletedEquipmentResource,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.equipment_setup_service.delete_setup_profile(
                    validated_operation_input.target_resource_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
    ]
