"""Verify preview trial rendering, resource lifetime and invalidation."""

from unittest.mock import patch

import imagecodecs
import numpy
import pytest
from tests.support.nodes.service_parameter_trials import (
    open_native_trial_environment,
    publish_native_record,
)

from astrophoto.schemas.node_preview import ParameterComparisonRequest
from astrophoto.services.nodes.preview import trials
from astrophoto.services.nodes.preview.trials import compare_node_parameters


@pytest.mark.parametrize(("stretch_pairing_scope", "expected_statistics_call_count"), [("independent", 4), ("shared", 1)])
def test_comparison_reuses_output_scale_without_reusing_transient_pixels(
    tmp_path, stretch_pairing_scope, expected_statistics_call_count
):
    """Use separate input and output bounds, rendering each distinct gain once."""
    computed_variant_gains = []

    def calculate_variant_pixels(program_file_path, source_pixel_values, **variant_keyword_values):
        """Record the requested gain and return a new BHWC array.

        Args:
            program_file_path: Placeholder executable supplied by the software fixture.
            source_pixel_values: Original batch of channel-last pixels.
            variant_keyword_values: Source reference, cancellation callback and chosen parameters.
        """
        computed_variant_gains.append(variant_keyword_values["gain"])
        return source_pixel_values * variant_keyword_values["gain"]

    with open_native_trial_environment(tmp_path, calculate_variant_pixels) as native_trial_environment:
        node_result_store = native_trial_environment.node_result_store
        current_image_trial = node_result_store.resolve_image_trial_record(native_trial_environment.current_image_reference)
        published_image_reference = publish_native_record(
            node_result_store,
            1,
            "2",
            native_trial_environment.source_pixel_values * 2,
            image_trial_record=current_image_trial,
            display_value_bounds=(0.0, 2.0),
        )
        with (
            patch.object(trials, "_resolve_display_sample_scale", wraps=trials._resolve_display_sample_scale) as display_scale_spy,
            patch.object(trials, "calculate_channel_statistics", wraps=trials.calculate_channel_statistics) as channel_statistics_spy,
        ):
            encoded_grid_bytes, comparison_grid_metadata = compare_node_parameters(
                node_result_store,
                native_trial_environment.software_control_service,
                published_image_reference,
                ParameterComparisonRequest(
                    canvas_id=1,
                    node_id=2,
                    variants=[{"gain": 3}, {"gain": 4}, {"gain": 3}],
                    stretch="normal",
                    stretch_scope=stretch_pairing_scope,
                ),
                lambda: False,
            )
        assert computed_variant_gains == [3, 4]
        decoded_grid_pixels = imagecodecs.png_decode(encoded_grid_bytes)
        for rendered_panel_record, expected_display_code in zip(comparison_grid_metadata["panels"], [26, 26, 38, 51, 38], strict=True):
            panel_left_pixels, panel_top_pixels = rendered_panel_record["position"]
            assert numpy.all(decoded_grid_pixels[panel_top_pixels, panel_left_pixels] == expected_display_code)
        assert display_scale_spy.call_count == 2
        assert channel_statistics_spy.call_count == expected_statistics_call_count


def assert_second_variant_aborted(native_trial_environment, expected_failure_pattern):
    """Run two distinct gains and require the comparison to fail after the first change.

    Args:
        native_trial_environment: Published trial and services whose state changes during computation.
        expected_failure_pattern: Error text identifying the invalidated resource.
    """
    parameter_comparison_request = ParameterComparisonRequest(
        canvas_id=1,
        node_id=2,
        variants=[{"gain": 3}, {"gain": 4}],
        max_edge=128,
    )
    with pytest.raises(RuntimeError, match=expected_failure_pattern):
        compare_node_parameters(
            native_trial_environment.node_result_store,
            native_trial_environment.software_control_service,
            native_trial_environment.current_image_reference,
            parameter_comparison_request,
            lambda: False,
        )


def test_parameter_comparison_disabled_software_aborts_cleanly(tmp_path):
    """Reject the next variant after software is disabled during computation."""
    backend_call_gains: list[int | float] = []

    def calculate_variant_pixels(program_file_path, source_batch_pixels, **variant_keyword_values):
        """Disable software after recording one variant computation began.

        Args:
            program_file_path: Configured external program path passed by the host.
            source_batch_pixels: Upstream BHWC array used as the variant input.
            variant_keyword_values: Source key, cancellation callback, and node parameters.
        """
        variant_keyword_values["cancel"]()
        backend_call_gains.append(variant_keyword_values["gain"])
        native_trial_environment.software_enabled_state["enabled"] = False
        return source_batch_pixels * variant_keyword_values["gain"]

    with open_native_trial_environment(tmp_path, calculate_variant_pixels) as native_trial_environment:
        assert_second_variant_aborted(native_trial_environment, "Software changed")
        assert backend_call_gains == [3]
        assert native_trial_environment.software_enabled_state["enabled"] is False
        selected_parameter_values = native_trial_environment.node_result_store.resolve_image_trial_record(
            native_trial_environment.current_image_reference
        ).selected_parameter_values
        assert selected_parameter_values == {"gain": 2.0, "linked": True}


def test_parameter_comparison_replaced_generation_aborts_cleanly(tmp_path):
    """Reject the next variant after the preview generation is replaced."""
    backend_call_gains: list[int | float] = []
    published_replacement_references = []

    def calculate_variant_pixels(program_file_path, source_batch_pixels, **variant_keyword_values):
        """Publish a replacement preview after the first variant starts.

        Args:
            program_file_path: Configured external program path passed by the host.
            source_batch_pixels: Upstream BHWC array used as the variant input.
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
        return source_batch_pixels * variant_keyword_values["gain"]

    with open_native_trial_environment(tmp_path, calculate_variant_pixels) as native_trial_environment:
        assert_second_variant_aborted(native_trial_environment, "Stale|Preview changed")
        published_replacement_reference = published_replacement_references[0]
        assert backend_call_gains == [3]
        assert (
            published_replacement_reference.result_publication_generation
            > native_trial_environment.current_image_reference.result_publication_generation
        )
