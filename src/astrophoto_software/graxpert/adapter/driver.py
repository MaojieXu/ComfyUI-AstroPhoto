"""Run a single managed GraXpert process per SDK frame."""

import json
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import numpy

from astrophoto.nodes import HostNodeDefinition
from astrophoto.nodes.exchange import open_exchange_workspace, record_exchange_file

from .discovery import run_graxpert_command
from .image_exchange import publish_exchange_output, write_exchange_input
from .models import select_installed_model

_GRAXPERT_PROCESS_LOCK = threading.Lock()


def apply_graxpert_runtime_settings(program_setting_values: Mapping[str, int | bool]) -> None:
    """Apply a consistent settings snapshot to subsequent tasks.

    Args:
        program_setting_values: Validated software preferences.
    """
    GraXpertProgramDriver.runtime_setting_values = dict(program_setting_values)


class GraXpertFrameAdapter:
    """Collect the operation and named scalar options from one node."""

    def __init__(self) -> None:
        """Initialize a fresh request without image or process state."""
        self.frame_operation_name = ""
        self.program_command_arguments: list[str] = []
        self.background_sample_preferences: dict = {}
        self.is_model_required = False

    def run_frame_command(
        self, frame_operation_name: str, *, background_sample_preferences: dict | None = None, **frame_command_options: object
    ) -> None:
        """Bind only node-defined options; runtime paths cannot be supplied by widgets.

        Args:
            frame_operation_name: Official GraXpert operation.
            background_sample_preferences: Native sampling controls and original pixel coordinates.
            frame_command_options: Validated scalar values keyed by official option.
        """
        if self.frame_operation_name or frame_operation_name not in ("denoising", "background-extraction"):
            raise ValueError("Invalid GraXpert operation")
        self.frame_operation_name = frame_operation_name
        self.is_model_required = frame_operation_name == "denoising" or frame_command_options.get("interpolation") == "AI"
        self.background_sample_preferences = background_sample_preferences or {}
        self.program_command_arguments = ["--command", frame_operation_name, "--output", "result"]
        for command_option_name, command_option_value in frame_command_options.items():
            if command_option_name not in {
                "interpolation",
                "denoise_strength",
                "correction",
                "smoothing",
                "sample_free_scale",
                "sample_free_smoothness",
                "sample_free_protect",
                "sample_free_protect_threshold",
                "sample_free_protect_amount",
                "sample_free_simplified",
                "sample_free_degree",
                "sample_free_downsample",
            }:
                raise ValueError("Unsupported GraXpert option")
            self.program_command_arguments.extend(
                [
                    "--" + command_option_name,
                    str(command_option_value).lower() if isinstance(command_option_value, bool) else str(command_option_value),
                ]
            )
        if frame_operation_name == "background-extraction":
            self.program_command_arguments.append("--bg")


class GraXpertProgramDriver:
    """Pin the device, model and sampling geometry for one SDK execution."""

    runtime_setting_values = {"gpu_acceleration": True, "ai_batch_size": 4, "operation_timeout_seconds": 600}

    def __init__(self, executable_file_path: Path) -> None:
        """Capture the selected executable and settings.

        Args:
            executable_file_path: Validated GraXpert program.
        """
        self.executable_file_path = executable_file_path
        self.program_setting_values = self.runtime_setting_values
        self.selected_model_path: Path | None = None
        self.sampling_frame_dimensions: tuple[int, int] | None = None

    @staticmethod
    def estimate_frame_storage(frame_layout_entries: list[tuple[int, int, int, bool]]) -> tuple[int, int]:
        """Reserve preview exchange space including the background output.

        Args:
            frame_layout_entries: Single input layout.
        """
        ((frame_width_pixels, frame_height_pixels, frame_channel_count, _),) = frame_layout_entries
        return frame_channel_count, 3 * (frame_width_pixels * frame_height_pixels * frame_channel_count * 4 + 65536)

    def estimate_operation_storage(
        self,
        frame_layout_entries: list[tuple[int, int, int, bool]],
        registered_node_definition: HostNodeDefinition,
        resolved_parameter_values: dict,
        sequence_input_count: int,
    ) -> tuple[int, int]:
        """Reject mismatched sampled batches before the first process starts.

        Args:
            frame_layout_entries: Dimensions for the current member.
            registered_node_definition: Declared outputs and sampling controls.
            resolved_parameter_values: Validated controls.
            sequence_input_count: No whole-sequence processing.
        """
        if any(
            node_parameter_descriptor.geometry_selection_kind == "points"
            for node_parameter_descriptor in registered_node_definition.declared_parameter_descriptors
        ):
            input_frame_dimensions = frame_layout_entries[0][:2]
            if self.sampling_frame_dimensions and self.sampling_frame_dimensions != input_frame_dimensions:
                raise ValueError("Background sample points require matching image dimensions")
            self.sampling_frame_dimensions = input_frame_dimensions
        frame_storage_bytes = self.estimate_frame_storage(frame_layout_entries)[1] // 3
        output_storage_bytes = len(registered_node_definition.declared_output_ports) * frame_storage_bytes
        return output_storage_bytes, frame_storage_bytes + output_storage_bytes

    def _prepare_program_arguments(self, frame_operation_adapter: GraXpertFrameAdapter) -> list[str]:
        """Pin the newest installed model and never request a missing version.

        Args:
            frame_operation_adapter: Node-supplied operation.
        """
        program_command_arguments = [
            *frame_operation_adapter.program_command_arguments,
            "--gpu_acceleration",
            str(self.program_setting_values["gpu_acceleration"]).lower(),
        ]
        if frame_operation_adapter.is_model_required:
            if self.selected_model_path is None:
                self.selected_model_path, _ = select_installed_model(frame_operation_adapter.frame_operation_name)
            if not self.selected_model_path or not self.selected_model_path.is_file() or not self.selected_model_path.stat().st_size:
                raise ValueError("Install the required ONNX model in GraXpert and refresh Software settings")
            program_command_arguments.extend(["--ai_version", self.selected_model_path.parent.name])
        if frame_operation_adapter.frame_operation_name == "denoising":
            program_command_arguments.extend(["--ai_batch_size", str(self.program_setting_values["ai_batch_size"])])
        return program_command_arguments

    @contextmanager
    def open_image_frame(
        self,
        frame_paths_by_port: dict[str, Path],
        target_filesystem_path: Path | dict[str, tuple[Path, ...]],
        operation_cancellation_callback: Callable[[], None],
        input_generation_key: object,
        frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
        frame_writer_callback: Callable[[Path, numpy.ndarray], None],
    ) -> Iterator[GraXpertFrameAdapter]:
        """Exchange FITS files only in the SDK-owned staging area.

        Args:
            frame_paths_by_port: Single input frame.
            target_filesystem_path: Unpublished SDK output targets.
            operation_cancellation_callback: Host checkpoint.
            input_generation_key: No cached pixels across calls.
            frame_scope_callback: Borrowed HWC pixel reader.
            frame_writer_callback: SDK frame writer.
        """
        frame_operation_adapter = GraXpertFrameAdapter()
        yield frame_operation_adapter
        operation_cancellation_callback()
        output_paths_by_port = (
            {"image": target_filesystem_path}
            if isinstance(target_filesystem_path, Path)
            else {
                output_port_identifier: output_image_path for output_port_identifier, (output_image_path,) in target_filesystem_path.items()
            }
        )
        output_filenames_by_port = {"image": "result.fits"}
        if frame_operation_adapter.frame_operation_name == "background-extraction":
            output_filenames_by_port["background"] = "result_background.fits"
        if not frame_operation_adapter.frame_operation_name or output_paths_by_port.keys() != output_filenames_by_port.keys():
            raise ValueError("Unexpected GraXpert output ports")
        while not _GRAXPERT_PROCESS_LOCK.acquire(timeout=0.1):
            operation_cancellation_callback()
        try:
            program_command_arguments = self._prepare_program_arguments(frame_operation_adapter)
            with open_exchange_workspace(output_paths_by_port["image"].parent) as workspace_directory_path:
                input_file_path = workspace_directory_path / "input.fits"
                with frame_scope_callback(frame_paths_by_port["image"]) as input_image_pixels:
                    if frame_operation_adapter.background_sample_preferences:
                        preferences_file_path = workspace_directory_path / "preferences.json"
                        preferences_file_path.write_text(
                            json.dumps(frame_operation_adapter.background_sample_preferences), encoding="utf-8"
                        )
                        record_exchange_file(preferences_file_path, preferences_file_path.stat().st_size)
                        program_command_arguments.extend(["--preferences_file", str(preferences_file_path)])
                    expected_image_shape = write_exchange_input(input_file_path, input_image_pixels)
                del input_image_pixels
                operation_cancellation_callback()
                run_graxpert_command(
                    self.executable_file_path,
                    [*program_command_arguments, str(input_file_path)],
                    workspace_directory_path,
                    int(self.program_setting_values["operation_timeout_seconds"]),
                    operation_cancellation_callback,
                )
                for output_port_identifier, output_image_filename in output_filenames_by_port.items():
                    operation_cancellation_callback()
                    publish_exchange_output(
                        workspace_directory_path / output_image_filename,
                        output_paths_by_port[output_port_identifier],
                        expected_image_shape,
                        frame_writer_callback,
                    )
        finally:
            _GRAXPERT_PROCESS_LOCK.release()
