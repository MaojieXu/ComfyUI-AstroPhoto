"""Verify parameter comparison aborts when software or preview generation changes."""

import pytest
from tests.support.nodes.service_parameter_trials import (
    build_native_trial_environment,
    publish_native_record,
)

from astrophoto.schemas.node_preview import ParameterComparisonRequest
from astrophoto.services.nodes.preview.trials import compare_node_parameters


def test_parameter_comparison_disabled_software_aborts_cleanly(tmp_path):
    """Reject the next variant after software is disabled during computation."""
    backend_call_gains: list[object] = []

    def calculate_variant_pixels(program_file_path, source_pixel_tensor, **variant_keyword_values):
        """Disable software after recording one variant computation began.

        Args:
            program_file_path: Configured external program path passed by the host.
            source_pixel_tensor: Upstream pixels used as the variant input.
            variant_keyword_values: Source key, cancellation callback, and node parameters.
        """
        variant_keyword_values["cancel"]()
        backend_call_gains.append(variant_keyword_values["gain"])
        native_trial_environment.software_enabled_state["enabled"] = False
        return source_pixel_tensor * variant_keyword_values["gain"]

    native_trial_environment = build_native_trial_environment(tmp_path, calculate_variant_pixels)
    try:
        parameter_comparison_request = ParameterComparisonRequest(
            canvas_id=1,
            node_id=2,
            variants=[{"gain": 3}, {"gain": 4}],
            max_edge=128,
        )
        with pytest.raises(RuntimeError, match="Software changed"):
            compare_node_parameters(
                native_trial_environment.node_result_store,
                native_trial_environment.software_control_service,
                native_trial_environment.current_image_reference,
                parameter_comparison_request,
                lambda: False,
            )

        assert backend_call_gains == [3]
        assert native_trial_environment.software_enabled_state["enabled"] is False
        selected_parameter_values = native_trial_environment.node_result_store.resolve_image_trial_record(
            native_trial_environment.current_image_reference
        ).selected_parameter_values
        assert selected_parameter_values == {"gain": 2.0, "linked": True}
    finally:
        native_trial_environment.canvas_cache_service.close_canvas_cache()


def test_parameter_comparison_replaced_generation_aborts_cleanly(tmp_path):
    """Reject the next variant after the preview generation is replaced."""
    backend_call_gains: list[object] = []
    published_replacement_references = []

    def calculate_variant_pixels(program_file_path, source_pixel_tensor, **variant_keyword_values):
        """Publish a replacement preview after the first variant starts.

        Args:
            program_file_path: Configured external program path passed by the host.
            source_pixel_tensor: Upstream pixels used as the variant input.
            variant_keyword_values: Source key, cancellation callback, and node parameters.
        """
        variant_keyword_values["cancel"]()
        backend_call_gains.append(variant_keyword_values["gain"])
        if not published_replacement_references:
            current_image_trial_record = native_trial_environment.node_result_store.resolve_image_trial_record(
                native_trial_environment.current_image_reference
            )
            published_replacement_references.append(
                publish_native_record(
                    native_trial_environment.node_result_store,
                    1,
                    "2",
                    native_trial_environment.source_pixel_values * 3,
                    image_trial_record=current_image_trial_record,
                )
            )
        return source_pixel_tensor * variant_keyword_values["gain"]

    native_trial_environment = build_native_trial_environment(tmp_path, calculate_variant_pixels)
    try:
        parameter_comparison_request = ParameterComparisonRequest(
            canvas_id=1,
            node_id=2,
            variants=[{"gain": 3}, {"gain": 4}],
            max_edge=128,
        )
        with pytest.raises(RuntimeError, match="Stale|Preview changed"):
            compare_node_parameters(
                native_trial_environment.node_result_store,
                native_trial_environment.software_control_service,
                native_trial_environment.current_image_reference,
                parameter_comparison_request,
                lambda: False,
            )

        published_replacement_reference = published_replacement_references[0]
        assert backend_call_gains == [3]
        assert (
            published_replacement_reference.result_publication_generation
            > native_trial_environment.current_image_reference.result_publication_generation
        )
    finally:
        native_trial_environment.canvas_cache_service.close_canvas_cache()
