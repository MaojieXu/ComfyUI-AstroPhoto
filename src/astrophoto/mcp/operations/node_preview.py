"""Observe or refresh an AstroPhoto node in the selected live workflow."""

from functools import partial
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from ...schemas.node_preview import (
    ComparisonPreviewRequest,
    CroppedPreviewRequest,
    FullPreviewRequest,
    ParameterComparisonRequest,
    PreviewRenderResult,
    PublishedResultReference,
    RefreshPreviewRequest,
    TiledPreviewRequest,
)
from ...schemas.schema_models import ProtocolInputModel
from ...schemas.workflow import WorkflowCallResult
from ...services.nodes.preview.observation import render_published_preview
from ...services.nodes.preview.trials import InvalidVariantParameterError, compare_node_parameters
from ...services.nodes.results import PublishedNodeReference
from ..discovery import PublicOperationDefinition, ToolImageResponse

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication
    from ...services import LibraryServiceRegistry

OPERATION_CATEGORY_NAME = "node_preview"
OPERATION_DESCRIPTION_TEXT = "View cached node images or explicitly request a ComfyUI preview. Find node IDs in workflow."
_NODE_RESULT_REFERENCE_ADAPTER = TypeAdapter(list[PublishedResultReference])
COMPARISON_STALE_MESSAGES = frozenset({"Preview changed", "Software changed", "Program or output changed"})


def build_domain_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
) -> list[PublicOperationDefinition[ProtocolInputModel]]:
    """Declare node preview operations bound to the live workflow bridge.

    Args:
        application_runtime_owner: Application runtime owning the workflow bridge.

    Returns:
        Preview operation definitions for the active bridge.
    """
    workflow_router_service = application_runtime_owner.workflow_router_service
    if workflow_router_service is None:
        return []

    def is_operation_available() -> bool:
        """Return whether trusted local preview operations are currently available."""
        return (
            application_runtime_owner.application_runtime_context.is_trusted_local_host
            and not application_runtime_owner.is_stopping_requests
        )

    def dispatch_preview_request(
        public_operation_name: str,
        validated_operation_input: ProtocolInputModel,
    ) -> WorkflowCallResult | PreviewRenderResult | ToolImageResponse:
        """Dispatch a bound preview request and report unavailable cache state.

        Args:
            public_operation_name: Public preview operation name.
            validated_operation_input: Validated preview request model.

        Returns:
            Preview result or a PNG image response with public metadata.
        """
        if not application_runtime_owner.is_cache_available:
            return PreviewRenderResult(is_call_successful=False, failure_message_text="CACHE_UNAVAILABLE")
        public_preview_input = cast(RefreshPreviewRequest | ComparisonPreviewRequest, validated_operation_input)
        lookup_preview_request = validated_operation_input
        if isinstance(validated_operation_input, ParameterComparisonRequest):
            lookup_preview_request = FullPreviewRequest(
                **validated_operation_input.model_dump(
                    by_alias=True,
                    exclude={"parameter_variant_changes", "parameter_search_options"},
                )
            )
            public_operation_name = "get_preview"
        resolved_workflow_result = workflow_router_service.dispatch_workflow_request(
            public_operation_name,
            lookup_preview_request,
        )
        if not resolved_workflow_result.is_call_successful or public_operation_name == "refresh_preview":
            return PreviewRenderResult(
                is_call_successful=resolved_workflow_result.is_call_successful,
                result_payload_mapping=resolved_workflow_result.result_payload_mapping,
                failure_message_text=resolved_workflow_result.failure_message_text,
            )
        resolved_node_sources = _NODE_RESULT_REFERENCE_ADAPTER.validate_python(
            resolved_workflow_result.result_payload_mapping.get("sources")
        )
        expected_preview_targets = (
            (public_preview_input.before_target_selector, public_preview_input.after_target_selector)
            if isinstance(public_preview_input, ComparisonPreviewRequest)
            else (public_preview_input,)
        )
        if (
            len(resolved_node_sources) != len(expected_preview_targets)
            or len({resolved_node_source.target_canvas_identifier for resolved_node_source in resolved_node_sources}) != 1
        ):
            return PreviewRenderResult(is_call_successful=False, failure_message_text="PREVIEW_UNAVAILABLE")
        if any(
            resolved_node_source.canvas_node_identifier != str(expected_preview_target.target_node_identifier)
            or (
                expected_preview_target.target_output_port_name is not None
                and resolved_node_source.target_output_port_name
                not in (
                    expected_preview_target.target_output_port_name,
                    f"{expected_preview_target.target_output_port_name}.{expected_preview_target.target_output_frame_index}",
                )
            )
            or (
                expected_preview_target.expected_result_generation is not None
                and resolved_node_source.result_generation_identifier != expected_preview_target.expected_result_generation
            )
            for resolved_node_source, expected_preview_target in zip(resolved_node_sources, expected_preview_targets, strict=True)
        ):
            return PreviewRenderResult(is_call_successful=False, failure_message_text="PREVIEW_STALE")
        published_node_references = [
            PublishedNodeReference(
                resolved_node_source.target_canvas_identifier,
                resolved_node_source.canvas_node_identifier,
                resolved_node_source.result_generation_identifier,
                resolved_node_source.target_output_port_name,
            )
            for resolved_node_source in resolved_node_sources
        ]
        display_preview_input = cast(FullPreviewRequest | ComparisonPreviewRequest, validated_operation_input)
        try:
            if isinstance(validated_operation_input, ParameterComparisonRequest):
                try:
                    encoded_preview_png, preview_comparison_metadata = compare_node_parameters(
                        application_runtime_owner.canvas_result_cache.node_result_store,
                        application_runtime_owner.software_registry_service,
                        published_node_references[0],
                        validated_operation_input,
                        lambda: application_runtime_owner.is_stopping_requests,
                    )
                except RuntimeError as comparison_runtime_error:
                    if str(comparison_runtime_error) in COMPARISON_STALE_MESSAGES:
                        return PreviewRenderResult(is_call_successful=False, failure_message_text="PREVIEW_STALE")
                    raise
                latest_workflow_result = workflow_router_service.dispatch_workflow_request(
                    public_operation_name,
                    lookup_preview_request,
                )
                if (
                    not latest_workflow_result.is_call_successful
                    or latest_workflow_result.result_payload_mapping.get("sources")
                    != resolved_workflow_result.result_payload_mapping.get("sources")
                ):
                    return PreviewRenderResult(is_call_successful=False, failure_message_text="PREVIEW_STALE")
                return ToolImageResponse(
                    encoded_preview_png,
                    PreviewRenderResult(
                        is_call_successful=True,
                        result_payload_mapping=preview_comparison_metadata,
                        applied_stretch_mode=validated_operation_input.stretch_correction_mode,
                        applied_stretch_scope=validated_operation_input.stretch_pairing_scope,
                    ),
                )
            encoded_preview_png, rendered_preview_images = render_published_preview(
                application_runtime_owner.canvas_result_cache.node_result_store,
                published_node_references,
                display_preview_input,
            )
        except InvalidVariantParameterError as invalid_parameter_error:
            return PreviewRenderResult(
                is_call_successful=False,
                failure_message_text="INVALID_PARAMETER",
                result_payload_mapping={
                    "variant": invalid_parameter_error.variant_ordinal_index,
                    "field": invalid_parameter_error.invalid_parameter_identifier,
                },
            )
        except (KeyError, OSError, RuntimeError):
            return PreviewRenderResult(is_call_successful=False, failure_message_text="PREVIEW_UNAVAILABLE")
        except ValueError as preview_value_error:
            preview_error_code = str(preview_value_error)
            if preview_error_code not in (
                "PREVIEW_GEOMETRY_MISMATCH",
                "PREVIEW_CHANNEL_MISMATCH",
            ):
                preview_error_code = "PREVIEW_UNSUPPORTED"
            return PreviewRenderResult(is_call_successful=False, failure_message_text=preview_error_code)
        return ToolImageResponse(
            encoded_preview_png,
            PreviewRenderResult(
                is_call_successful=True,
                rendered_preview_images=rendered_preview_images,
                applied_stretch_mode=display_preview_input.stretch_correction_mode,
                applied_stretch_scope=display_preview_input.stretch_pairing_scope,
                applied_scale_mode=(
                    display_preview_input.pixel_scale_mode
                    if isinstance(display_preview_input, (ComparisonPreviewRequest, CroppedPreviewRequest))
                    else None
                ),
            ),
        )

    preview_operation_definitions = [
        PublicOperationDefinition(
            public_operation_name=public_operation_name,
            operation_category_name=OPERATION_CATEGORY_NAME,
            operation_input_model=operation_input_model,
            operation_output_model=PreviewRenderResult,
            operation_execution_callback=partial(
                dispatch_preview_request,
                public_operation_name,
            ),
            operation_description_text=operation_description_text,
            is_read_only=public_operation_name != "refresh_preview",
            operation_visibility_predicate=is_operation_available,
            operation_allowed_predicate=is_operation_available,
            raw_protocol_fields=(
                frozenset({"after"}) if operation_input_model is ComparisonPreviewRequest else frozenset()
            ),
        )
        for public_operation_name, operation_input_model, operation_description_text in (
            (
                "get_preview",
                FullPreviewRequest,
                "View a cached output as a full PNG. Use the returned generation to pin subsequent views.",
            ),
            (
                "crop_preview",
                CroppedPreviewRequest,
                "View a rectangular region. Center is normalized from the top left. Native preserves cache pixels.",
            ),
            (
                "inspect_preview",
                TiledPreviewRequest,
                "Inspect center and corners or a 3×3 grid from the same cached output.",
            ),
            (
                "compare_preview",
                ComparisonPreviewRequest,
                "Compare cached outputs side by side. Matched uses the same field and display scale.",
            ),
            (
                "refresh_preview",
                RefreshPreviewRequest,
                "Explicitly request a preview on the active tab. Poll read operations while it runs.",
            ),
        )
    ]
    if application_runtime_owner.is_image_demo_enabled:
        preview_operation_definitions.append(
            PublicOperationDefinition(
                public_operation_name="compare_parameters",
                operation_category_name=OPERATION_CATEGORY_NAME,
                operation_input_model=ParameterComparisonRequest,
                operation_output_model=PreviewRenderResult,
                operation_execution_callback=partial(
                    dispatch_preview_request,
                    "compare_parameters",
                ),
                operation_description_text=(
                    "Compare 1–10 parameter sets on a current native IMAGE preview. Returns one labelled PNG grid "
                    "with original input, current output and trials. Use variants or Auto Stretch search={} "
                    "then pass ranked leaders and finalists with expected_generation. Does not edit the canvas."
                ),
                is_read_only=False,
                operation_visibility_predicate=is_operation_available,
                operation_allowed_predicate=is_operation_available,
            )
        )
    return preview_operation_definitions
