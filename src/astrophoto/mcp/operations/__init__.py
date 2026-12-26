"""Shared operation construction and selector translation for MCP domains."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

from pydantic import MISSING, BaseModel
from pydantic_core import PydanticCustomError

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ...core.receipts import CommittedWriteReceipt
from ...schemas.schema_models import ProtocolInputModel
from ...services.assets.equipment import resolve_equipment_names
from ..discovery import PublicOperationDefinition

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication
    from ...database.connection.transactions import DatabaseTransactionManager
    from ...services import LibraryServiceRegistry

NAME_RESOLUTION_FAILURES = frozenset({"equipment_name_not_found", "setup_name_not_found"})


def is_live_workflow_available(application_runtime_owner: AstroPhotoApplication[LibraryServiceRegistry]) -> bool:
    """Check current host trust and admission for an already bound workflow bridge.

    Args:
        application_runtime_owner: Application owning the open canvas and preview operations.
    """
    return (
        application_runtime_owner.application_runtime_context.is_trusted_local_host and not application_runtime_owner.is_stopping_requests
    )


def validate_read_selector(
    target_resource_identifier: int | MISSING,
    target_resource_name: str | MISSING,
    *,
    identifier_field_name: Literal["asset_id", "id"],
) -> None:
    """Require one read selector and report the caller's public field names.

    Args:
        target_resource_identifier: Submitted resource ID, if present.
        target_resource_name: Submitted exact resource name, if present.
        identifier_field_name: Public ID field declared by the operation.

    Raises:
        PydanticCustomError: If both selectors or neither selector were supplied.
    """
    if (target_resource_identifier is MISSING) == (target_resource_name is MISSING):
        validation_reason_code = "target_required" if target_resource_identifier is MISSING else "target_exclusive"
        raise PydanticCustomError(
            validation_reason_code,
            f"Provide exactly one of {identifier_field_name} or name",
            {"related_fields": (identifier_field_name, "name")},
        )


def construct_storage_operation[T: ProtocolInputModel](
    application_runtime_owner: AstroPhotoApplication[LibraryServiceRegistry],
    *,
    storage_operation_name: str,
    storage_operation_category: str,
    storage_operation_description: str,
    storage_operation_model: type[T],
    operation_output_model: type[BaseModel],
    storage_domain_action: Callable[[LibraryServiceRegistry, T], BaseModel | CommittedWriteReceipt],
    is_read_only: bool,
    operation_visibility_predicate: Callable[[], bool],
    can_read_operation: Callable[[], bool],
    can_write_operation: Callable[[], bool],
) -> PublicOperationDefinition[T]:
    """Construct a trusted-local operation that binds storage only while executing.

    Args:
        application_runtime_owner: Runtime and storage owner for the operation.
        storage_operation_name: Public operation name.
        storage_operation_category: Public operation category.
        storage_operation_description: Public operation description.
        storage_operation_model: Validated input model for the operation.
        operation_output_model: Public output model for the operation.
        storage_domain_action: Domain action executed with active library services.
        is_read_only: Whether the operation only reads library state.
        operation_visibility_predicate: Dynamic category visibility check.
        can_read_operation: Dynamic read permission check.
        can_write_operation: Dynamic write permission check.

    Returns:
        Declared operation with shared storage and permission handling.
    """

    def run_storage_operation(operation_request_input: T) -> BaseModel | CommittedWriteReceipt:
        """Bind library services and invoke the declared domain action.

        Args:
            operation_request_input: Validated input for the declared operation.
        """
        with application_runtime_owner.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            return storage_domain_action(library_service_binding.active_library_services, operation_request_input)

    operation_permission_predicate = can_read_operation if is_read_only else can_write_operation
    return PublicOperationDefinition(
        public_operation_name=storage_operation_name,
        operation_category_name=storage_operation_category,
        operation_input_model=storage_operation_model,
        operation_description_text=storage_operation_description,
        operation_output_model=operation_output_model,
        operation_execution_callback=run_storage_operation,
        is_read_only=is_read_only,
        operation_visibility_predicate=operation_visibility_predicate,
        operation_allowed_predicate=lambda: (
            application_runtime_owner.application_runtime_context.is_trusted_local_host and operation_permission_predicate()
        ),
    )


def resolve_equipment_selector_names(
    database_transaction_manager: DatabaseTransactionManager,
    *,
    camera_profile_name: str | MISSING,
    primary_optics_name: str | None | MISSING,
    equipment_setup_name: str | MISSING,
    filter_profile_names: str | list[str] | MISSING,
    filter_public_field_name: str,
) -> dict[str, int | list[int]]:
    """Resolve MCP equipment selectors and translate missing-name failures.

    Args:
        database_transaction_manager: Transaction manager for the name lookup.
        camera_profile_name: Optional normalized camera profile name.
        primary_optics_name: Optional normalized optics profile name or None.
        equipment_setup_name: Optional normalized setup name.
        filter_profile_names: Optional filter name or list of names.
        filter_public_field_name: Public operation field used for filter selectors.

    Returns:
        Mapping from public identifier fields to resolved equipment identifiers.

    Raises:
        AstroPhotoError: If a submitted name does not match the expected role or record.
    """
    try:
        return resolve_equipment_names(
            database_transaction_manager,
            camera_profile_name=camera_profile_name,
            primary_optics_name=primary_optics_name,
            equipment_setup_name=equipment_setup_name,
            filter_profile_names=filter_profile_names,
        )
    except AstroPhotoError as equipment_resolution_error:
        equipment_error_details = equipment_resolution_error.public_error_details or {}
        equipment_error_reason = equipment_error_details.get("reason")
        failed_role_name = equipment_error_details.get("field")
        if (
            equipment_resolution_error.application_error_code is not ApplicationErrorCode.INVALID_REQUEST
            or equipment_error_reason not in NAME_RESOLUTION_FAILURES
            or failed_role_name not in {"camera", "primary_optics", "equipment_setup", "filter"}
        ):
            raise
        public_field_name = filter_public_field_name if failed_role_name == "filter" else failed_role_name
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST,
            public_error_details={"field": public_field_name, "validation_type": equipment_error_reason},
            failure_diagnostic_evidence=OperationFailureEvidence("resolve_equipment_names", equipment_error_reason),
        ) from equipment_resolution_error
