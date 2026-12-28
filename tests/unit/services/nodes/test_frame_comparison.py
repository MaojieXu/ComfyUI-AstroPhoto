"""Observe independent parameter candidates on one file-backed frame."""

from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import numpy

from astrophoto.nodes import NodeInputPort, NodeParameterDescriptor
from astrophoto.nodes.declarations.locales import LocalizedTextValue
from astrophoto.schemas.node_preview import ParameterComparisonRequest
from astrophoto.services.nodes.preview.trials import compare_node_parameters
from astrophoto.services.nodes.results import ImageParameterTrialRecord, PublishedNodeReference, PublishedResultMetadata
from astrophoto.storage.nodes.matrices import write_node_image_matrix


def test_frame_candidates_reuse_original_pixels_without_publishing(tmp_path):
    source_image_path = tmp_path / "input.npy"
    baseline_image_path = tmp_path / "current.npy"
    source_image_pixels = numpy.full((12, 16, 1), 0.125, dtype=numpy.float32)
    write_node_image_matrix(source_image_path, source_image_pixels)
    write_node_image_matrix(baseline_image_path, source_image_pixels * 2)
    source_frame_reference = PublishedNodeReference(1, "1", 7, "image")
    current_frame_reference = PublishedNodeReference(1, "1", 8, "result")
    parameter_display_label = LocalizedTextValue("Gain", "Gain")
    trial_gain_parameter = NodeParameterDescriptor("gain", parameter_display_label, 2.0)
    input_frame_port = NodeInputPort("image", "image", parameter_display_label)
    observed_trial_pixels = []

    @contextmanager
    def open_trial_frame(
        input_frame_paths, output_frame_path, check_trial_state, input_generation_key, frame_scope_callback, write_output_pixels
    ):
        """Emulate the adapter boundary for one calculation.

        Args:
            input_frame_paths: Pinned source locations.
            output_frame_path: Disposable candidate output.
            check_trial_state: Cancellation checkpoint.
            input_generation_key: Selected source identity.
            frame_scope_callback: Borrow the original input.
            write_output_pixels: Collect the candidate panel.

        Yields:
            Adapter receiving the chosen gain.
        """
        trial_frame_adapter = SimpleNamespace()
        yield trial_frame_adapter
        check_trial_state()
        with frame_scope_callback(input_frame_paths["image"]) as input_image_pixels:
            trial_pixel_values = input_image_pixels * trial_frame_adapter.gain
        observed_trial_pixels.append(float(trial_pixel_values[0, 0, 0]))
        write_output_pixels(output_frame_path, trial_pixel_values)

    trial_program_snapshot = Mock()
    trial_program_snapshot.is_program_current.return_value = True
    software_registry_service = Mock()
    software_registry_service.get_software_program.return_value = trial_program_snapshot
    frame_registration_entry = Mock()
    frame_registration_entry.software_bundle_definition.external_program_definition.program_creation_callback.return_value = (
        SimpleNamespace(open_image_frame=open_trial_frame, estimate_frame_storage=Mock(return_value=(0, 0)))
    )
    frame_registration_entry.declared_node_definition = SimpleNamespace(
        declared_input_ports=(input_frame_port,),
        declared_output_ports=(object(),),
        declared_parameter_descriptors=(trial_gain_parameter,),
        image_backend_callback=None,
        execution_backend_callback=lambda node_execution_context: setattr(
            node_execution_context.software_environment_context, "gain", node_execution_context[trial_gain_parameter]
        ),
    )
    frame_trial_record = ImageParameterTrialRecord(frame_registration_entry, source_frame_reference, {"gain": 2.0}, trial_program_snapshot)
    node_result_store = Mock()
    node_result_store.estimate_execution_peak_bytes.return_value = 1024
    node_result_store.open_node_computation.return_value = nullcontext()
    node_result_store.open_trial_workspace.side_effect = lambda *_: nullcontext(tmp_path)
    node_result_store.resolve_image_trial_record.return_value = frame_trial_record
    node_result_store.acquire_published_image.side_effect = [
        nullcontext((image_file_path, "preview", PublishedResultMetadata(display_value_bounds=(0, 1))))
        for image_file_path in (source_image_path, baseline_image_path)
    ]
    comparison_image_bytes, comparison_panel_metadata = compare_node_parameters(
        node_result_store,
        software_registry_service,
        current_frame_reference,
        ParameterComparisonRequest(canvas_id=1, node_id=1, variants=[{"gain": 3.0}, {"gain": 4.0}]),
        lambda: False,
    )
    assert comparison_image_bytes.startswith(b"\x89PNG")
    assert observed_trial_pixels == [0.375, 0.5]
    assert comparison_panel_metadata["generation"] == 8
    assert frame_trial_record.selected_parameter_values == {"gain": 2.0}
    node_result_store.begin_result_stage.assert_not_called()
