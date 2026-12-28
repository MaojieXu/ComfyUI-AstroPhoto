"""Bind product-specific controls to a managed, single-frame CLI operation."""

import math
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import numpy

from astrophoto.nodes import HostNodeDefinition
from astrophoto.nodes.exchange import open_exchange_workspace
from astrophoto.nodes.processes import report_process_event

from .discovery import SUPPORTED_PRODUCT_KEYS, build_host_arguments, read_product_catalog, resolve_compute_devices
from .events import run_program_request
from .image_exchange import publish_exchange_output, write_exchange_input


def apply_device_settings(program_setting_values: Mapping[str, int | bool]) -> None:
    """Capture the device preference for subsequent frame requests.

    Args:
        program_setting_values: Settings validated by the software registry.
    """
    RcAstroProgramDriver.configured_device_index = int(program_setting_values["device_index"])


class RcAstroFrameAdapter:
    """Collect exactly one request from an explicitly declared node."""

    def __init__(self) -> None:
        """Start without a selected product."""
        self.product_command_key = ""
        self.product_control_values: dict[str, float | bool] = {}
        self.selected_model_version = 0.0

    def bind_product_request(self, product_command_key: str, selected_model_version: float, **product_control_values: float | bool) -> None:
        """Bind wire identifiers from the node, never raw arguments.

        Args:
            product_command_key: Whitelisted subcommand.
            selected_model_version: Zero selects the licensed default.
            product_control_values: Product-specific scalar controls.
        """
        if product_command_key not in SUPPORTED_PRODUCT_KEYS or self.product_command_key:
            raise ValueError("Invalid RC Astro product request")
        self.product_command_key = product_command_key
        self.selected_model_version = selected_model_version
        self.product_control_values = product_control_values

    def build_product_arguments(self, executable_file_path: Path, device_selection_index: int) -> list[str]:
        """Check current product permissions, model and parameter limits.

        Args:
            executable_file_path: Saved CLI executable.
            device_selection_index: Device selected at frame admission.
        """
        product_discovery_document = read_product_catalog(executable_file_path)
        product_status_record = next(
            (
                catalog_product_record
                for catalog_product_record in product_discovery_document["products"]
                if catalog_product_record["key"] == self.product_command_key
            ),
            None,
        )
        if not product_status_record or product_status_record.get("license", {}).get("valid") is not True:
            raise RuntimeError("RC Astro license required for " + self.product_command_key)
        product_command_arguments = [self.product_command_key, *build_host_arguments(product_discovery_document)]
        if self.selected_model_version:
            if self.selected_model_version not in product_status_record["mlVersions"]:
                raise ValueError("RC Astro model unavailable")
            product_command_arguments.extend(["--ml-version", format(self.selected_model_version, "g")])
        product_parameter_document = run_program_request(executable_file_path, product_command_arguments, executable_file_path.parent)
        control_records_by_name = {
            product_control_record["name"]: product_control_record for product_control_record in product_parameter_document["parameters"]
        }
        selected_device_record = resolve_compute_devices(product_discovery_document).get(device_selection_index)
        if not selected_device_record:
            raise ValueError("Selected RC Astro device unavailable")
        product_command_arguments.extend(["--device", selected_device_record["id"]])
        for product_control_identifier, product_control_value in self.product_control_values.items():
            if product_control_identifier == "correctOnlyMode":
                if not any(
                    product_mode_record.get("flag") == "--correct-only"
                    for product_mode_record in product_parameter_document.get("modes", ())
                ):
                    raise ValueError("Correction mode unavailable")
                product_command_arguments.append("--correct-only")
                continue
            product_control_record = control_records_by_name.get(product_control_identifier)
            command_option_name = "--" + product_control_identifier
            if (
                not product_control_record
                or product_control_record.get("flag") != command_option_name
                or product_control_record.get("guiOnly")
            ):
                raise ValueError(f"Unsupported RC Astro option: {product_control_identifier}")
            if type(product_control_value) is bool:
                if product_control_record["type"] != "bool":
                    raise ValueError(product_control_identifier)
                if product_control_value != product_control_record["default"]:
                    product_command_arguments.append(command_option_name if product_control_value else command_option_name + "=false")
            else:
                if (
                    product_control_record["type"] not in ("int", "float")
                    or not math.isfinite(product_control_value)
                    or not product_control_record["min"] <= product_control_value <= product_control_record["max"]
                ):
                    raise ValueError(product_control_identifier)
                product_command_arguments.extend([command_option_name, format(product_control_value, "g")])
        return product_command_arguments


class RcAstroProgramDriver:
    """Own one independent CLI exchange per SDK frame."""

    configured_device_index = 0

    def __init__(self, executable_filesystem_path: Path) -> None:
        """Retain only the verified path.

        Args:
            executable_filesystem_path: Program selected by software management.
        """
        self.executable_file_path = executable_filesystem_path
        self.device_selection_index = self.configured_device_index
        self._previous_request_signature = None
        self._validated_command_arguments: list[str] = []

    @staticmethod
    def estimate_frame_storage(frame_layout_entries: list[tuple[int, int, int, bool]]) -> tuple[int, int]:
        """Reserve space for one input and one preview FITS file.

        Args:
            frame_layout_entries: Source dimensions and direct access flags.
        """
        ((frame_width_pixels, frame_height_pixels, frame_channel_count, _),) = frame_layout_entries
        return frame_channel_count, 2 * (frame_width_pixels * frame_height_pixels * frame_channel_count * 4 + 65536)

    @classmethod
    def estimate_operation_storage(
        cls,
        frame_layout_entries: list[tuple[int, int, int, bool]],
        registered_node_definition: HostNodeDefinition,
        resolved_parameter_values: dict,
        sequence_input_count: int,
    ) -> tuple[int, int]:
        """Reserve independent files for both star separation outputs.

        Args:
            frame_layout_entries: Input geometry.
            registered_node_definition: Staging port declarations.
            resolved_parameter_values: Controls do not alter frame size.
            sequence_input_count: Whole sequences are not accepted.
        """
        _, exchange_storage_bytes = cls.estimate_frame_storage(frame_layout_entries)
        output_port_count = len(registered_node_definition.declared_output_ports)
        return exchange_storage_bytes // 2 * output_port_count, exchange_storage_bytes // 2 * (output_port_count + 1)

    @contextmanager
    def open_image_frame(
        self,
        frame_paths_by_port: dict[str, Path],
        target_filesystem_path: Path | dict[str, tuple[Path, ...]],
        operation_cancellation_callback: Callable[[], None],
        input_generation_key: object,
        frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
        frame_writer_callback: Callable[[Path, numpy.ndarray], None],
    ) -> Iterator[RcAstroFrameAdapter]:
        """Stage one frame and require all declared output receipts before publication.

        Args:
            frame_paths_by_port: Single image input.
            target_filesystem_path: Private SDK destinations.
            operation_cancellation_callback: Host checkpoint.
            input_generation_key: No process or pixel reuse.
            frame_scope_callback: Borrowed HWC data scope.
            frame_writer_callback: Write one unpublished output.
        """
        frame_operation_adapter = RcAstroFrameAdapter()
        yield frame_operation_adapter
        operation_cancellation_callback()
        # One driver belongs to a single SDK execution. Reuse discovery for identical batch members only.
        product_request_signature = (
            frame_operation_adapter.product_command_key,
            frame_operation_adapter.selected_model_version,
            tuple(frame_operation_adapter.product_control_values.items()),
        )
        if self._previous_request_signature != product_request_signature:
            self._validated_command_arguments = frame_operation_adapter.build_product_arguments(
                self.executable_file_path, self.device_selection_index
            )
            self._previous_request_signature = product_request_signature
        operation_cancellation_callback()
        if isinstance(target_filesystem_path, Path):
            output_paths_by_port = {"image": target_filesystem_path}
        else:
            output_paths_by_port = {
                output_port_identifier: output_image_path for output_port_identifier, (output_image_path,) in target_filesystem_path.items()
            }
        primary_port_identifier = "starless" if frame_operation_adapter.product_command_key == "sxt" else "image"
        with open_exchange_workspace(output_paths_by_port[primary_port_identifier].parent) as workspace_directory_path:
            input_file_path = workspace_directory_path / "input.fits"
            output_file_path = workspace_directory_path / "result.fits"
            with frame_scope_callback(frame_paths_by_port["image"]) as input_image_pixels:
                expected_image_shape = write_exchange_input(input_file_path, input_image_pixels)
            del input_image_pixels
            completed_output_paths: set[Path] = set()

            def collect_output_receipt(process_event_record: dict) -> None:
                """Collect only unique, completed files inside this exchange.

                Args:
                    process_event_record: Parsed official JSON event.
                """
                if process_event_record.get("event") in ("warning", "progress"):
                    report_process_event(process_event_record)
                if process_event_record.get("phase") != "complete" or not process_event_record.get("output"):
                    return
                completed_file_path = workspace_directory_path / process_event_record["output"]
                if (
                    completed_file_path.parent != workspace_directory_path
                    or completed_file_path == input_file_path
                    or completed_file_path in completed_output_paths
                    or completed_file_path.suffix.lower() not in (".fit", ".fits")
                ):
                    raise ValueError("Unexpected RC Astro output")
                completed_output_paths.add(completed_file_path)

            run_program_request(
                self.executable_file_path,
                [*self._validated_command_arguments, str(input_file_path), "-o", str(output_file_path), "--depth", "32F"],
                workspace_directory_path,
                operation_timeout_seconds=1800,
                operation_cancellation_callback=operation_cancellation_callback,
                event_received_callback=collect_output_receipt,
            )
            if output_file_path not in completed_output_paths or len(completed_output_paths) != len(output_paths_by_port):
                raise ValueError("Missing RC Astro output receipt")
            completed_output_paths.remove(output_file_path)
            for output_port_identifier, destination_image_path in output_paths_by_port.items():
                operation_cancellation_callback()
                publish_exchange_output(
                    output_file_path if output_port_identifier == primary_port_identifier else completed_output_paths.pop(),
                    destination_image_path,
                    expected_image_shape,
                    frame_writer_callback,
                )
