"""Observe or refresh an AstroPhoto node in the selected live workflow."""

from functools import partial
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from ...schemas.schema_models import InputModel
from ...schemas.node_preview import (
    CompareParameters,
    ComparePreview,
    CropPreview,
    FullPreview,
    InspectPreview,
    NodeResultReference,
    PreviewResult,
    RefreshPreview,
)
from ...schemas.workflow import Result
from ...services.nodes.preview.observation import render_published_preview
from ...services.nodes.preview.trials import InvalidVariantParameterError, compare_node_parameters
from ...services.nodes.results import PublishedNodeReference
from ..discovery import PublicOperationDefinition, ToolImageResponse

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication
    from ...services import LibraryServiceRegistry

OPERATION_CATEGORY_NAME = "node_preview"
OPERATION_DESCRIPTION_TEXT = "View cached node images or explicitly request a ComfyUI preview. Find node IDs in workflow."
_NODE_RESULT_REFERENCE_ADAPTER = TypeAdapter(list[NodeResultReference])
COMPARISON_STALE_MESSAGES = frozenset({"Preview changed", "Software changed", "Program or output changed"})


def build_domain_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
) -> list[PublicOperationDefinition[InputModel]]:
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
        validated_operation_input: InputModel,
    ) -> Result | PreviewResult | ToolImageResponse:
        """Dispatch a bound preview request and report unavailable cache state.

        Args:
            public_operation_name: Public preview operation name.
            validated_operation_input: Validated preview request model.

        Returns:
            Preview result or a PNG image response with public metadata.
        """
        if not application_runtime_owner.is_cache_available:
            return PreviewResult(ok=False, error="CACHE_UNAVAILABLE")
        public_preview_input = cast(RefreshPreview | ComparePreview, validated_operation_input)
        lookup_preview_request = validated_operation_input
        if isinstance(validated_operation_input, CompareParameters):
            lookup_preview_request = FullPreview(**validated_operation_input.model_dump(exclude={"variants", "search"}))
            public_operation_name = "get_preview"
        resolved_workflow_result = workflow_router_service.dispatch_workflow_request(
            public_operation_name,
            lookup_preview_request,
        )
        if not resolved_workflow_result.ok or public_operation_name == "refresh_preview":
            return PreviewResult(
                ok=resolved_workflow_result.ok,
                data=resolved_workflow_result.data,
                error=resolved_workflow_result.error,
            )
        resolved_node_sources = _NODE_RESULT_REFERENCE_ADAPTER.validate_python(resolved_workflow_result.data.get("sources"))
        expected_preview_targets = (
            (public_preview_input.before, public_preview_input.after)
            if isinstance(public_preview_input, ComparePreview)
            else (public_preview_input,)
        )
        if (
            len(resolved_node_sources) != len(expected_preview_targets)
            or len({resolved_node_source.canvas_id for resolved_node_source in resolved_node_sources}) != 1
        ):
            return PreviewResult(ok=False, error="PREVIEW_UNAVAILABLE")
        if any(
            resolved_node_source.node_id != str(expected_preview_target.node_id)
            or (
                expected_preview_target.port is not None
                and resolved_node_source.port
                not in (
                    expected_preview_target.port,
                    f"{expected_preview_target.port}.{expected_preview_target.frame}",
                )
            )
            or (
                expected_preview_target.expected_generation is not None
                and resolved_node_source.generation != expected_preview_target.expected_generation
            )
            for resolved_node_source, expected_preview_target in zip(resolved_node_sources, expected_preview_targets, strict=True)
        ):
            return PreviewResult(ok=False, error="PREVIEW_STALE")
        published_node_references = [
            PublishedNodeReference(
                resolved_node_source.canvas_id,
                resolved_node_source.node_id,
                resolved_node_source.generation,
                resolved_node_source.port,
            )
            for resolved_node_source in resolved_node_sources
        ]
        display_preview_input = cast(FullPreview | ComparePreview, validated_operation_input)
        try:
            if isinstance(validated_operation_input, CompareParameters):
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
                        return PreviewResult(ok=False, error="PREVIEW_STALE")
                    raise
                latest_workflow_result = workflow_router_service.dispatch_workflow_request(
                    public_operation_name,
                    lookup_preview_request,
                )
                if not latest_workflow_result.ok or latest_workflow_result.data.get("sources") != resolved_workflow_result.data.get(
                    "sources"
                ):
                    return PreviewResult(ok=False, error="PREVIEW_STALE")
                return ToolImageResponse(
                    encoded_preview_png,
                    PreviewResult(
                        ok=True,
                        data=preview_comparison_metadata,
                        stretch=validated_operation_input.stretch,
                        stretch_scope=validated_operation_input.stretch_scope,
                    ),
                )
            encoded_preview_png, rendered_preview_images = render_published_preview(
                application_runtime_owner.canvas_result_cache.node_result_store,
                published_node_references,
                display_preview_input,
            )
        except InvalidVariantParameterError as invalid_parameter_error:
            return PreviewResult(
                ok=False,
                error="INVALID_PARAMETER",
                data={
                    "variant": invalid_parameter_error.variant_ordinal_index,
                    "field": invalid_parameter_error.invalid_parameter_identifier,
                },
            )
        except (KeyError, OSError, RuntimeError):
            return PreviewResult(ok=False, error="PREVIEW_UNAVAILABLE")
        except ValueError as preview_value_error:
            preview_error_code = str(preview_value_error)
            if preview_error_code not in (
                "PREVIEW_GEOMETRY_MISMATCH",
                "PREVIEW_CHANNEL_MISMATCH",
            ):
                preview_error_code = "PREVIEW_UNSUPPORTED"
            return PreviewResult(ok=False, error=preview_error_code)
        return ToolImageResponse(
            encoded_preview_png,
            PreviewResult(
                ok=True,
                images=rendered_preview_images,
                stretch=display_preview_input.stretch,
                stretch_scope=display_preview_input.stretch_scope,
                scale=(display_preview_input.scale if isinstance(display_preview_input, (ComparePreview, CropPreview)) else None),
            ),
        )

    preview_operation_definitions = [
        PublicOperationDefinition(
            public_operation_name=public_operation_name,
            operation_category_name=OPERATION_CATEGORY_NAME,
            operation_input_model=operation_input_model,
            operation_output_model=PreviewResult,
            operation_execution_callback=partial(
                dispatch_preview_request,
                public_operation_name,
            ),
            operation_description_text=operation_description_text,
            is_read_only=public_operation_name != "refresh_preview",
            operation_visibility_predicate=is_operation_available,
            operation_allowed_predicate=is_operation_available,
            raw_protocol_fields=(frozenset({"after"}) if operation_input_model is ComparePreview else frozenset()),
        )
        for public_operation_name, operation_input_model, operation_description_text in (
            (
                "get_preview",
                FullPreview,
                "View a cached output as a full PNG. Use the returned generation to pin subsequent views.",
            ),
            (
                "crop_preview",
                CropPreview,
                "View a rectangular region. Center is normalized from the top left. Native preserves cache pixels.",
            ),
            (
                "inspect_preview",
                InspectPreview,
                "Inspect center and corners or a 3×3 grid from the same cached output.",
            ),
            (
                "compare_preview",
                ComparePreview,
                "Compare cached outputs side by side. Matched uses the same field and display scale.",
            ),
            (
                "refresh_preview",
                RefreshPreview,
                "Explicitly request a preview on the active tab. Poll read operations while it runs.",
            ),
        )
    ]
    if application_runtime_owner.is_image_demo_enabled:
        preview_operation_definitions.append(
            PublicOperationDefinition(
                public_operation_name="compare_parameters",
                operation_category_name=OPERATION_CATEGORY_NAME,
                operation_input_model=CompareParameters,
                operation_output_model=PreviewResult,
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
