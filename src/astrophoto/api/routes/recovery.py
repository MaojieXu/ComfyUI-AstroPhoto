"""Runtime-bound recovery routes for a failed library only."""

from functools import partial

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...schemas.backups import (
    BackupHistoryResponse,
    BackupImpactResponse,
    RecoveryLookupRequest,
    RecoverySubmissionRequest,
    RecoveryVersionRequest,
)
from ...schemas.media import AcceptedMediaOperation, MediaOperationDetailRecord
from ...schemas.schema_models import EmptyInputModel, IdentifierPathInput
from ...schemas.storage_management import StorageDirectoryRequest, StorageDirectoryResponse, StorageDirectorySelectionInput
from ...services.storage.offline import OfflineRecoveryService
from ..dependencies import RequestStorageScope
from ..middleware.security import BrowserTargetKind, CallerAccessKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition
from .storage_management import _select_storage_directory


def build_recovery_routes(offline_recovery_service: OfflineRecoveryService) -> list[JsonHttpRouteDefinition]:
    """Keep ordinary storage mutations out of the database-free recovery context.

    Args:
        offline_recovery_service: Application-owned local recovery grants and receipts.
    """
    recovery_route_factory = partial(
        JsonHttpRouteDefinition,
        request_access_policy=RequestAccessPolicy.LIBRARY,
        browser_target_kind=BrowserTargetKind.RUNTIME,
        caller_access_kind=CallerAccessKind.BROWSER,
        storage_request_scope=RequestStorageScope.RUNTIME,
        http_method_name="POST",
        is_body_required=True,
    )

    def dispatch_recovery_action(recovery_action_callback):
        """Require offline scope before any native folder picker.

        Args:
            recovery_action_callback: Operation accepting validated inputs only.
        """

        def run_recovery_action(_http_request_context, validated_http_input):
            """Translate a changed external drive to a visible conflict.

            Args:
                _http_request_context: Already authorized host.
                validated_http_input: Validated body and operation path.
            """
            offline_recovery_service.check_recovery_scope()
            try:
                return recovery_action_callback(validated_http_input)
            except (ValueError, OSError, KeyError) as recovery_access_error:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE) from recovery_access_error

        return run_recovery_action

    return [
        recovery_route_factory(
            route_path_template="/storage/recovery/select",
            body_input_model=StorageDirectoryRequest,
            response_output_model=StorageDirectoryResponse,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: _select_storage_directory(
                    offline_recovery_service, recovery_request_data.validated_body_input
                )
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/history",
            body_input_model=StorageDirectorySelectionInput,
            response_output_model=BackupHistoryResponse,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.read_recovery_history(recovery_request_data.validated_body_input)
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/impact",
            body_input_model=RecoveryVersionRequest,
            response_output_model=BackupImpactResponse,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.build_offline_restore_impact(recovery_request_data.validated_body_input)[
                    1
                ]
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/restore",
            body_input_model=RecoverySubmissionRequest,
            response_output_model=AcceptedMediaOperation,
            success_status_code=202,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.submit_recovery_request(recovery_request_data.validated_body_input)
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/lookup",
            body_input_model=RecoveryLookupRequest,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.read_recovery_status(
                    operation_idempotency_key=recovery_request_data.validated_body_input.operation_idempotency_key
                )
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/{id}",
            http_method_name="GET",
            is_body_required=False,
            path_input_model=IdentifierPathInput,
            maximum_body_byte_count=0,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.read_recovery_status(
                    media_operation_id=recovery_request_data.validated_path_input.path_resource_identifier
                )
            ),
        ),
        recovery_route_factory(
            route_path_template="/storage/recovery/{id}/cancel",
            path_input_model=IdentifierPathInput,
            body_input_model=EmptyInputModel,
            response_output_model=MediaOperationDetailRecord,
            route_action_callback=dispatch_recovery_action(
                lambda recovery_request_data: offline_recovery_service.read_recovery_status(
                    media_operation_id=recovery_request_data.validated_path_input.path_resource_identifier, should_cancel_operation=True
                )
            ),
        ),
    ]
