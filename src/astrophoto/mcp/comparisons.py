"""Keep bounded comparison evidence separate from mutable canvas state."""

from collections import OrderedDict
from dataclasses import dataclass
from secrets import randbelow
from threading import Lock
from typing import Any

from ..schemas.node_preview import ParameterComparisonRequest
from ..services.nodes.results import PublishedNodeReference
from .references import mcp_session_scope


@dataclass(frozen=True, slots=True)
class ParameterComparisonRecord:
    """Pin accepted parameters, not arrays or execution contexts."""

    original_comparison_request: ParameterComparisonRequest
    published_image_reference: PublishedNodeReference
    baseline_canvas_version: int
    candidate_patches_by_id: dict[int, dict]
    owner_session_identifier: str | None
    rendered_comparison_metadata: dict
    rendered_comparison_sheet: bytes | None
    result_store_identity: int


_comparison_record_lock = Lock()
_parameter_comparison_records: OrderedDict[int, ParameterComparisonRecord] = OrderedDict()


def register_parameter_comparison(
    original_comparison_request: ParameterComparisonRequest, published_image_reference: PublishedNodeReference,
    baseline_canvas_version: int, rendered_comparison_metadata: dict, rendered_comparison_sheet: bytes,
    baseline_parameter_values: dict, result_store_identity: int,
) -> None:
    """Register successful candidates for a bounded follow-up.

    Args:
        original_comparison_request: Original display and target settings.
        published_image_reference: Exact publication used as baseline.
        baseline_canvas_version: Host revision verified after rendering.
        rendered_comparison_metadata: Ordered panel evidence.
        rendered_comparison_sheet: Compressed display pixels only.
        baseline_parameter_values: Original controls before ranking.
        result_store_identity: Application publication scope.
    """
    candidate_patches_by_id = {}
    comparison_candidate_rows = []
    for candidate_panel_record in rendered_comparison_metadata["panels"][2:]:
        selected_candidate_id = int(candidate_panel_record["label"].removeprefix("#"))
        if "error" in candidate_panel_record:
            comparison_candidate_rows.append({"id": selected_candidate_id, "error": candidate_panel_record["error"]})
            continue
        candidate_patches_by_id[selected_candidate_id] = {
            parameter_field_name: candidate_parameter_value
            for parameter_field_name, candidate_parameter_value in candidate_panel_record["parameters"].items()
            if baseline_parameter_values.get(parameter_field_name) != candidate_parameter_value
        }
        comparison_candidate_rows.append({"id": selected_candidate_id, "parameters": candidate_panel_record["parameters"]})
    with _comparison_record_lock:
        parameter_comparison_id = 1 + randbelow(99_999_999)
        while parameter_comparison_id in _parameter_comparison_records:
            parameter_comparison_id = 1 + randbelow(99_999_999)
        rendered_comparison_metadata.update(
            comparison_id=parameter_comparison_id, candidates=comparison_candidate_rows, version=baseline_canvas_version,
            canvas_id=original_comparison_request.selected_canvas_identifier, node_id=original_comparison_request.target_node_identifier,
            port=original_comparison_request.target_output_port_name, frame=original_comparison_request.target_output_frame_index,
            linked=original_comparison_request.is_display_pair_linked,
        )
        _parameter_comparison_records[parameter_comparison_id] = ParameterComparisonRecord(
            original_comparison_request, published_image_reference, baseline_canvas_version, candidate_patches_by_id,
            mcp_session_scope.get(), rendered_comparison_metadata.copy(),
            rendered_comparison_sheet if len(rendered_comparison_sheet) <= 1024 * 1024 else None, result_store_identity,
        )
        if len(_parameter_comparison_records) > 16:
            _parameter_comparison_records.popitem(last=False)


def resolve_parameter_comparison(application_runtime_owner: Any, candidate_selection_request: Any) -> ParameterComparisonRecord | None:
    """Reject expired, cross-session or retargeted evidence before any write.

    Args:
        application_runtime_owner: Owner of the live publication store.
        candidate_selection_request: Follow-up comparison or conditional update.
    """
    with _comparison_record_lock:
        parameter_comparison_record = _parameter_comparison_records.get(candidate_selection_request.parameter_comparison_identifier)
    if parameter_comparison_record is None or parameter_comparison_record.owner_session_identifier != mcp_session_scope.get():
        return None
    original_comparison_request = parameter_comparison_record.original_comparison_request
    node_result_store = application_runtime_owner.canvas_result_cache.node_result_store
    if (
        parameter_comparison_record.result_store_identity != id(node_result_store)
        or original_comparison_request.selected_page_identifier != candidate_selection_request.selected_page_identifier
        or original_comparison_request.selected_canvas_identifier != candidate_selection_request.selected_canvas_identifier
        or original_comparison_request.target_node_identifier != getattr(
            candidate_selection_request, "workflow_node_identifier", getattr(candidate_selection_request, "target_node_identifier", None)
        )
    ):
        return None
    try:
        parameter_trial_record = node_result_store.resolve_image_trial_record(parameter_comparison_record.published_image_reference)
        software_registry_service = application_runtime_owner.software_registry_service
        registered_software_bundle = parameter_trial_record.node_entry_registration.software_bundle_definition
        if not software_registry_service.is_software_enabled(registered_software_bundle):
            return None
        if parameter_trial_record.source_program_snapshot is not None and (
            parameter_trial_record.source_program_snapshot != software_registry_service.get_software_program(registered_software_bundle)
            or not parameter_trial_record.source_program_snapshot.is_program_current()
        ):
            return None
    except (KeyError, RuntimeError, ValueError, OSError):
        return None
    return parameter_comparison_record
