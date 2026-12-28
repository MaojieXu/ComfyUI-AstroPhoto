"""Find a local PixInsight installation and bind trusted native processes."""

import math
import os
import shutil
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import numpy

from astrophoto.nodes import HostNodeDefinition
from astrophoto_software.windows_version import read_windows_product_info

from . import image_exchange, session

PIXINSIGHT_EXECUTABLE_FILENAME = "PixInsight.exe"


def validate_pixinsight_executable(candidate_executable_path: Path) -> tuple[str, str | None]:
    """Check a local Windows product without requiring unrelated process modules.

    Args:
        candidate_executable_path: Selected or automatically discovered executable.

    Returns:
        Software status and detected product version when available.
    """
    if os.name != "nt":
        return "unsupported", None
    if not candidate_executable_path.is_absolute() or len(candidate_executable_path.drive) != 2:
        return "invalid", None
    try:
        if candidate_executable_path.name.casefold() != PIXINSIGHT_EXECUTABLE_FILENAME.casefold():
            return "invalid", None
        resolved_executable_path = candidate_executable_path.resolve(strict=True)
        if candidate_executable_path.is_symlink() or len(resolved_executable_path.drive) != 2 or not resolved_executable_path.is_file():
            return "invalid", None
        windows_product_info = read_windows_product_info(resolved_executable_path)
        if not windows_product_info or windows_product_info[0].casefold() != "pixinsight" or not windows_product_info[1]:
            return "invalid", None
        return "ready", windows_product_info[1]
    except FileNotFoundError:
        return "not_found", None
    except (OSError, RuntimeError):
        return "invalid", None


def detect_pixinsight_executable() -> Path | None:
    """Find a validated installation without taking control of an open workspace."""
    if os.name != "nt":
        return None
    pixinsight_installation_candidates = [
        Path(install_directory_path) / "PixInsight" / "bin" / PIXINSIGHT_EXECUTABLE_FILENAME
        for system_directory_key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
        if (install_directory_path := os.environ.get(system_directory_key))
    ]
    executable_search_result = shutil.which(PIXINSIGHT_EXECUTABLE_FILENAME, path=os.environ.get("PATH", ""))
    if executable_search_result:
        pixinsight_installation_candidates.append(Path(executable_search_result))
    for candidate_executable_path in dict.fromkeys(pixinsight_installation_candidates):
        if validate_pixinsight_executable(candidate_executable_path)[0] == "ready":
            return candidate_executable_path
    return None


def inspect_plugin_files(
    executable_file_path: Path, product_action_name: str, activation_code_text: str | None, progress_update_callback: Callable[[dict], None]
) -> dict:
    """Report adjacent module files without inferring activation or launching PixInsight.

    Args:
        executable_file_path: Saved host path.
        product_action_name: Only local inspection is supported.
        activation_code_text: Activation belongs to the native plugin.
        progress_update_callback: File discovery has no long-running work.
    """
    if product_action_name != "inspect" or activation_code_text:
        raise ValueError("Unsupported PixInsight action")
    return {
        "products": [
            {
                "name": plugin_display_name,
                "status": "detected" if (executable_file_path.parent / (plugin_display_name + "-pxm.dll")).is_file() else "missing",
            }
            for plugin_display_name in ("BlurXTerminator", "StarXTerminator", "NoiseXTerminator")
        ]
    }


class PixInsightFrameAdapter:
    """Bind one declared process to the leased views of a frame."""

    def __init__(self, connected_port_identifiers: frozenset[str]) -> None:
        """Capture only input ports supplied by the current node.

        Args:
            connected_port_identifiers: Ports backed by leased source files.
        """
        self.connected_port_identifiers = connected_port_identifiers
        self.native_process_request: dict[str, object] | None = None

    def bind_image_channel(self, channel_port_identifier: str, channel_weight_value: float) -> tuple[bool, str, float]:
        """Encode a connected port or explicitly disable the corresponding row.

        Args:
            channel_port_identifier: Source port named by the node.
            channel_weight_value: Native contribution coefficient.

        Returns:
            Enabled flag, symbolic view reference and weight in PJSR table order.
        """
        is_channel_connected = channel_port_identifier in self.connected_port_identifiers
        return is_channel_connected, channel_port_identifier if is_channel_connected else "", channel_weight_value

    def run_view_process(self, native_process_name: str, *, is_mask_inverted: bool = False, **native_process_parameters: object) -> None:
        """Bind an operation targeting the primary input view.

        Args:
            native_process_name: Native identifier selected by trusted node code.
            is_mask_inverted: Reverse protection of the optional monochrome mask.
            native_process_parameters: Native values resolved from declared controls.
        """
        if "image" not in self.connected_port_identifiers:
            raise ValueError("Missing PixInsight target image")
        self.native_process_request = {
            "process": native_process_name,
            "parameters": native_process_parameters,
            "target": "image",
            "invertMask": is_mask_inverted,
        }

    def run_global_process(self, native_process_name: str, **native_process_parameters: object) -> None:
        """Record one native operation for execution after SDK parameter binding.

        Args:
            native_process_name: Fixed PJSR process selected by node code.
            native_process_parameters: Native fields with symbolic view references.
        """
        self.native_process_request = {"process": native_process_name, "parameters": native_process_parameters}


class PixInsightProgramDriver:
    """Execute file-backed frame requests with the configured program."""

    def __init__(self, executable_filesystem_path: Path) -> None:
        """Select the program validated by software management.

        Args:
            executable_filesystem_path: Local PixInsight program path.
        """
        self.executable_filesystem_path = executable_filesystem_path

    @staticmethod
    def estimate_frame_storage(frame_layout_entries: list[tuple[int, int, int, bool]]) -> tuple[int, int]:
        """Reserve an RGB upper bound and only the necessary input conversions.

        Args:
            frame_layout_entries: Width, height, channels and direct NPY eligibility per input.

        Returns:
            RGB channel count and temporary matrix size including NPY headers.
        """
        matrix_header_bytes = 128
        return image_exchange.RGB_CHANNEL_COUNT, sum(
            frame_width_pixels * frame_height_pixels * frame_channel_count * image_exchange.EXCHANGE_PIXEL_DTYPE.itemsize
            + matrix_header_bytes
            for frame_width_pixels, frame_height_pixels, frame_channel_count, is_direct_matrix in frame_layout_entries
            if not is_direct_matrix
        )

    @classmethod
    def estimate_operation_storage(
        cls,
        frame_layout_entries: list[tuple[int, int, int, bool]],
        registered_node_definition: HostNodeDefinition,
        resolved_parameter_values: dict,
        sequence_input_count: int,
    ) -> tuple[int, int]:
        """Account for all unpublished outputs and source conversions.

        Args:
            frame_layout_entries: Source widths, heights, channels and direct access flags.
            registered_node_definition: SDK declaration including result ports.
            resolved_parameter_values: SDK control values for this operation.
            sequence_input_count: Number of whole sequence inputs.

        Returns:
            Stage and temporary exchange byte reservations.
        """
        output_channel_count, exchange_storage_bytes = cls.estimate_frame_storage(frame_layout_entries)
        largest_frame_pixels = max(
            (frame_width_pixels * frame_height_pixels for frame_width_pixels, frame_height_pixels, *_ in frame_layout_entries), default=0
        )
        node_type_identifier = registered_node_definition.node_type_identifier
        if "Resample" in node_type_identifier and "IntegerResample" not in node_type_identifier:
            control_values_by_identifier = {
                declared_node_parameter.declared_parameter_identifier: resolved_parameter_values[declared_node_parameter]
                for declared_node_parameter in registered_node_definition.declared_parameter_descriptors
            }
            largest_frame_pixels = control_values_by_identifier["x_size"] * control_values_by_identifier["y_size"]
        if "DynamicCrop" in node_type_identifier or ("Rotation" in node_type_identifier and "FastRotation" not in node_type_identifier):
            largest_frame_pixels = (math.ceil(math.hypot(*frame_layout_entries[0][:2])) + 1) ** 2
        if "MergeCFA" in node_type_identifier:
            largest_frame_pixels *= 4
        if any(native_process_name in node_type_identifier for native_process_name in ("ChannelExtraction", "SplitCFA", "MergeCFA")):
            output_channel_count = 1
        if "SplitCFA" in node_type_identifier:
            largest_frame_pixels //= 4
        output_matrix_bytes = 128 + largest_frame_pixels * output_channel_count * image_exchange.EXCHANGE_PIXEL_DTYPE.itemsize
        if "ImageCalibration" in node_type_identifier or "CosmeticCorrection" in node_type_identifier:
            exchange_storage_bytes += (len(frame_layout_entries) + 1) * (output_matrix_bytes + 65536)
        if sequence_input_count:
            # Native file lists require one private XISF per member. Allow for non-direct inputs.
            exchange_storage_bytes = sequence_input_count * (2 * output_matrix_bytes + 65536)
        return output_matrix_bytes * len(registered_node_definition.declared_output_ports), exchange_storage_bytes

    @contextmanager
    def open_image_frame(
        self,
        frame_paths_by_port: dict[str, Path | tuple[Path, ...]],
        target_filesystem_path: Path | dict[str, tuple[Path, ...]],
        operation_cancellation_callback: Callable[[], None],
        input_generation_key: object,
        frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
        frame_writer_callback: Callable[[Path, numpy.ndarray], None],
    ) -> Iterator[PixInsightFrameAdapter]:
        """Hand off leased inputs and unpublished outputs to the worker.

        Args:
            frame_paths_by_port: Connected source files keyed by node port.
            target_filesystem_path: Reserved output path in the SDK staging directory.
            operation_cancellation_callback: Interrupt checkpoint for the current computation.
            input_generation_key: SDK cache identity; no source pixels are retained.
            frame_scope_callback: Borrow Float32 pixels for non-native channel layouts.
            frame_writer_callback: SDK array writer, unused for direct file exchange.

        Yields:
            The operation binding populated by the node callback.
        """
        frame_operation_adapter = PixInsightFrameAdapter(frozenset(frame_paths_by_port))
        yield frame_operation_adapter
        operation_cancellation_callback()
        native_process_request = frame_operation_adapter.native_process_request
        if native_process_request is None:
            raise RuntimeError("Missing PixInsight process")
        if isinstance(target_filesystem_path, Path):
            output_paths_by_port = {"image": target_filesystem_path}
        else:
            if any(len(result_frame_paths) != 1 for result_frame_paths in target_filesystem_path.values()):
                raise ValueError("Expected one destination per image port")
            output_paths_by_port = {
                output_port_identifier: result_frame_paths[0]
                for output_port_identifier, result_frame_paths in target_filesystem_path.items()
            }
        with image_exchange.prepare_frame_exchange(
            frame_paths_by_port,
            output_paths_by_port,
            frame_scope_callback,
            operation_cancellation_callback,
            native_process_request,
        ) as image_exchange_request:
            session.pixinsight_session_manager.run_pixinsight_request(
                self.executable_filesystem_path, native_process_request | image_exchange_request, operation_cancellation_callback
            )
            operation_cancellation_callback()
