"""Progressive equipment discovery. Acquire storage only for a real operation."""

from collections.abc import Callable
from typing import TYPE_CHECKING

from ...core.receipts import CommittedWriteReceipt
from ...schemas.common import InputModel, OutputModel
from ...schemas.equipment import EquipmentCreate, EquipmentDetail, EquipmentListInput, EquipmentPage
from ...schemas.equipment_common import DeletedResource, DeletionImpact, UsagePage
from ...schemas.equipment_setup import SetupCreateSelection, SetupDetail, SetupListInput, SetupPage
from ...services import LibraryServiceRegistry
from ..discovery import Operation
from .equipment_inputs import (
    DeleteArguments,
    EquipmentUpdateArguments,
    EquipmentUsageArguments,
    ReadTarget,
    SetupUpdateArguments,
    SetupUsageArguments,
)

if TYPE_CHECKING:
    from ...app import Application

CATEGORY = "equipment"
DESCRIPTION = "Manage physical equipment and named imaging setups."


def operations(
    app: "Application[LibraryServiceRegistry]",
    *,
    visible: Callable[[], bool] = lambda: True,
    can_read: Callable[[], bool] = lambda: True,
    can_write: Callable[[], bool] = lambda: True,
) -> list[Operation]:
    def op[T: InputModel](
        name: str,
        description: str,
        parameters: type[T],
        output: type[OutputModel],
        action: Callable[[LibraryServiceRegistry, T], OutputModel | CommittedWriteReceipt],
        *,
        read_only: bool,
    ) -> Operation[T]:
        def execute(data: T) -> OutputModel | CommittedWriteReceipt:
            with app.storage.acquire_library_service_binding() as binding:
                return action(binding.active_library_services, data)

        permit = can_read if read_only else can_write
        return Operation(
            name=name,
            category=CATEGORY,
            description=description,
            parameters=parameters,
            output=output,
            execute=execute,
            read_only=read_only,
            visible=visible,
            allowed=lambda: app.runtime.trusted_local and permit(),
        )

    return [
        op(
            "equipment_list",
            "Use q for device name or product, or exact_name for a full device name. Use status=all to include inactive devices.",
            EquipmentListInput,
            EquipmentPage,
            lambda services, data: services.equipment_device_service.list_equipment_profiles(data),
            read_only=True,
        ),
        op(
            "equipment_get",
            "Use either id or name (exact). Read the device including current row_version and capture history.",
            ReadTarget,
            EquipmentDetail,
            lambda services, data: services.equipment_device_service.get_equipment_profile(data.target),
            read_only=True,
        ),
        op(
            "equipment_create",
            "Create a physical device. Only cameras accept specifications. Same model devices need distinct names.",
            EquipmentCreate,
            EquipmentDetail,
            lambda services, data: services.equipment_device_service.create_equipment_profile(data),
            read_only=False,
        ),
        op(
            "equipment_update",
            "Patch by integer id and expected_version. name renames the device. Changing type requires no references or history. Leaving camera clears CFA.",
            EquipmentUpdateArguments,
            EquipmentDetail,
            lambda services, data: services.equipment_device_service.update_equipment_profile(data.id, data),
            read_only=False,
        ),
        op(
            "equipment_usage",
            "Use either id or name (exact). List referencing setups (including inactive ones) and assets. Use relation=equipment_setup for setups only. Pass next_cursor as after.",
            EquipmentUsageArguments,
            UsagePage,
            lambda services, data: services.equipment_device_service.list_equipment_usage(data.target, data),
            read_only=True,
        ),
        op(
            "equipment_deletion_impact",
            "Use either id or name (exact). Check device deletion blockers. Present the scope to the user before using any confirmation.",
            ReadTarget,
            DeletionImpact,
            lambda services, data: services.equipment_device_service.read_equipment_deletion_impact(data.target),
            read_only=True,
        ),
        op(
            "equipment_delete",
            "Delete the device only after explicit confirmation of the previewed scope. References block deletion.",
            DeleteArguments,
            DeletedResource,
            lambda services, data: services.equipment_device_service.delete_equipment_profile(data.id, data),
            read_only=False,
        ),
        op(
            "equipment_setup_list",
            "Use q for setup or member name or product, or exact_name for a full setup name only. Keep filters when paging.",
            SetupListInput,
            SetupPage,
            lambda services, data: services.equipment_setup_service.list_setup_profiles(data),
            read_only=True,
        ),
        op(
            "equipment_setup_get",
            "Use either id or name (exact). Read the setup including current row_version and capture history.",
            ReadTarget,
            SetupDetail,
            lambda services, data: services.equipment_setup_service.get_setup_profile(data.target),
            read_only=True,
        ),
        op(
            "equipment_setup_create",
            "Create or save as a new setup. Require camera or camera_id. Choose exact active device names or IDs per role, "
            "never both. No model matching. Order optical accessories from optics to camera.",
            SetupCreateSelection,
            SetupDetail,
            lambda services, data: services.equipment_setup_service.create_setup_profile(data),
            read_only=False,
        ),
        op(
            "equipment_setup_update",
            "Patch by setup id and expected_version. Choose exact device names or IDs per role, never both. "
            "Replace supplied lists in full. Use null to clear primary optics. Save used optical changes as a new setup.",
            SetupUpdateArguments,
            SetupDetail,
            lambda services, data: services.equipment_setup_service.update_setup_profile(data.id, data),
            read_only=False,
        ),
        op(
            "equipment_setup_usage",
            "Use either id or name (exact). List referencing assets. Omit relation. Pass next_cursor as after for the next page.",
            SetupUsageArguments,
            UsagePage,
            lambda services, data: services.equipment_setup_service.list_setup_usage_assets(data.target, data),
            read_only=True,
        ),
        op(
            "equipment_setup_deletion_impact",
            "Use either id or name (exact). Check setup deletion blockers. Present the scope to the user before using any confirmation.",
            ReadTarget,
            DeletionImpact,
            lambda services, data: services.equipment_setup_service.read_setup_deletion_impact(data.target),
            read_only=True,
        ),
        op(
            "equipment_setup_delete",
            "Delete the setup only after explicit confirmation of the previewed scope. Member devices are preserved.",
            DeleteArguments,
            DeletedResource,
            lambda services, data: services.equipment_setup_service.delete_setup_profile(data.id, data),
            read_only=False,
        ),
    ]
