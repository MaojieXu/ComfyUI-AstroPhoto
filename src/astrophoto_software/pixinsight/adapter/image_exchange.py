"""Exchange monochrome and RGB images in bounded Float32 row blocks."""

import json
import math
import os
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from pathlib import Path

import numpy

from astrophoto.nodes.exchange import open_exchange_workspace, record_exchange_file

RGB_CHANNEL_COUNT = 3
PIXEL_BLOCK_ROWS = 128
EXCHANGE_PIXEL_DTYPE = numpy.dtype("<f4")


def _describe_image_source(
    channel_input_path: Path,
    channel_port_identifier: str,
    frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
    input_resource_stack: ExitStack,
    exchange_directory_path: Path,
) -> tuple[int, int, int, dict[str, object]]:
    """Borrow compatible matrices directly and normalize other SDK formats one at a time.

    Args:
        channel_input_path: Leased source file or library view.
        channel_port_identifier: Port shown in a geometry error.
        frame_scope_callback: Borrow converted pixels for one temporary write.
        input_resource_stack: Owner of any temporary converted sources.
        exchange_directory_path: Node-owned stage containing temporary normalized channels.

    Returns:
        Height, width, channels and pixel location consumed by PJSR.
    """
    if channel_input_path.suffix.lower() == ".npy":
        with channel_input_path.open("rb") as source_header_stream:
            if numpy.lib.format.read_magic(source_header_stream) == (1, 0):
                source_pixel_shape, is_fortran_ordered, source_pixel_dtype = numpy.lib.format.read_array_header_1_0(source_header_stream)
                if len(source_pixel_shape) != 3 or source_pixel_shape[2] not in (1, 3) or min(source_pixel_shape) < 1:
                    raise ValueError(f"Invalid HWC dimensions for {channel_port_identifier}")
                if source_pixel_dtype == EXCHANGE_PIXEL_DTYPE and not is_fortran_ordered:
                    expected_pixel_bytes = (
                        source_pixel_shape[0] * source_pixel_shape[1] * source_pixel_shape[2] * source_pixel_dtype.itemsize
                    )
                    if os.fstat(source_header_stream.fileno()).st_size != source_header_stream.tell() + expected_pixel_bytes:
                        raise ValueError(f"Invalid pixel length for {channel_port_identifier}")
                    return (
                        source_pixel_shape[0],
                        source_pixel_shape[1],
                        source_pixel_shape[2],
                        {"path": channel_input_path.as_posix(), "offset": source_header_stream.tell()},
                    )

    with frame_scope_callback(channel_input_path) as converted_image_pixels:
        if converted_image_pixels.ndim != 3 or converted_image_pixels.shape[2] not in (1, 3) or min(converted_image_pixels.shape) < 1:
            raise ValueError(f"Invalid HWC dimensions for {channel_port_identifier}")
        image_height_pixels, image_width_pixels, image_channel_count = converted_image_pixels.shape
        converted_input_path = input_resource_stack.enter_context(open_exchange_workspace(exchange_directory_path)) / "input.npy"
        with converted_input_path.open("xb") as converted_image_stream:
            numpy.lib.format.write_array_header_1_0(
                converted_image_stream, {"descr": EXCHANGE_PIXEL_DTYPE.str, "fortran_order": False, "shape": converted_image_pixels.shape}
            )
            input_offset_bytes = converted_image_stream.tell()
            for first_row_index in range(0, image_height_pixels, PIXEL_BLOCK_ROWS):
                numpy.ascontiguousarray(
                    converted_image_pixels[first_row_index : first_row_index + PIXEL_BLOCK_ROWS], dtype=EXCHANGE_PIXEL_DTYPE
                ).tofile(converted_image_stream)
        record_exchange_file(converted_input_path, converted_input_path.stat().st_size)
    return (
        image_height_pixels,
        image_width_pixels,
        image_channel_count,
        {
            "path": converted_input_path.as_posix(),
            "offset": input_offset_bytes,
        },
    )


def resolve_output_shape(
    native_process_request: dict[str, object],
    source_shapes_by_port: dict[str, tuple[int, int, int]],
) -> tuple[int, int, int]:
    """Validate input constraints before launching PixInsight or reserving an output.

    Args:
        native_process_request: Operation bound by the node.
        source_shapes_by_port: HWC sizes of the leased NPY sources.

    Returns:
        Exact result layout required for publication.

    Raises:
        ValueError: Missing, incompatible or empty inputs.
    """
    native_process_name = native_process_request["process"]
    native_parameter_values = native_process_request["parameters"]
    if not isinstance(native_parameter_values, dict) or not source_shapes_by_port:
        raise ValueError("Missing PixInsight parameters or input")
    if native_process_name in ("BlurXTerminator", "StarXTerminator", "NoiseXTerminator"):
        if set(source_shapes_by_port) != {"image"}:
            raise ValueError("Expected a single plugin target")
        image_height_pixels, image_width_pixels, image_channel_count = source_shapes_by_port["image"]
        if image_channel_count not in (1, 3) or min(image_width_pixels, image_height_pixels) <= 0:
            raise ValueError("Expected a nonempty grayscale or RGB plugin target")
        return source_shapes_by_port["image"]
    if native_process_name in ("LRGBCombination", "ChannelCombination"):
        if native_process_name == "ChannelCombination" and set(source_shapes_by_port) != {"first", "second", "third"}:
            raise ValueError("Expected three channel planes")
        if len(set(source_shapes_by_port.values())) != 1 or any(
            source_pixel_shape[2] != 1 for source_pixel_shape in source_shapes_by_port.values()
        ):
            raise ValueError("Expected matching monochrome planes")
        return (*next(iter(source_shapes_by_port.values()))[:2], RGB_CHANNEL_COUNT)
    if native_process_name in ("ImageIntegration", "HDRComposition", "GradientMergeMosaic", "GradientHDRComposition"):
        minimum_frame_count = 3 if native_process_name == "ImageIntegration" else 2
        if len(source_shapes_by_port) < minimum_frame_count or len(set(source_shapes_by_port.values())) != 1:
            raise ValueError(f"{native_process_name} requires at least {minimum_frame_count} matching frames")
        return next(iter(source_shapes_by_port.values()))
    if native_process_name == "MergeCFA":
        if set(source_shapes_by_port) != {"cfa0", "cfa1", "cfa2", "cfa3"} or len(set(source_shapes_by_port.values())) != 1:
            raise ValueError("Expected four matching CFA planes")
        plane_height_pixels, plane_width_pixels, plane_channel_count = source_shapes_by_port["cfa0"]
        if plane_channel_count != 1:
            raise ValueError("Expected monochrome CFA planes")
        return plane_height_pixels * 2, plane_width_pixels * 2, 1
    if "image" not in source_shapes_by_port:
        raise ValueError("Missing target image")
    output_height_pixels, output_width_pixels, output_channel_count = source_shapes_by_port["image"]
    if native_process_name == "ImageCalibration":
        if not set(source_shapes_by_port).intersection({"bias", "dark", "flat"}) or len(set(source_shapes_by_port.values())) != 1:
            raise ValueError("Expected at least one matching calibration master")
    if native_process_name == "DefectMap" and source_shapes_by_port.get("reference") != (output_height_pixels, output_width_pixels, 1):
        raise ValueError("Expected a matching monochrome defect map")
    if (
        native_process_name
        in (
            "SCNR",
            "BackgroundNeutralization",
            "ColorCalibration",
            "ColorSaturation",
            "ChannelMatch",
            "AssistedColorCalibration",
            "NarrowbandNormalization",
            "ChannelExtraction",
            "ConvertToGrayscale",
        )
        and output_channel_count != RGB_CHANNEL_COUNT
    ):
        raise ValueError(f"{native_process_name} requires RGB input")
    if native_process_name in ("ConvertToRGBColor", "Superbias", "SplitCFA", "Debayer") and output_channel_count != 1:
        raise ValueError(f"{native_process_name} requires monochrome input")
    if native_process_name == "LinearFit" and source_shapes_by_port.get("reference") != source_shapes_by_port["image"]:
        raise ValueError("LinearFit requires matching reference and target layouts")
    if "mask" in source_shapes_by_port and source_shapes_by_port["mask"] != (output_height_pixels, output_width_pixels, 1):
        raise ValueError("Expected a matching monochrome mask")
    if native_process_name in ("ConvertToGrayscale", "ChannelExtraction", "StarMask", "RangeSelection"):
        output_channel_count = 1
    elif native_process_name in ("ConvertToRGBColor", "Debayer"):
        output_channel_count = RGB_CHANNEL_COUNT
    elif native_process_name == "SplitCFA":
        if output_height_pixels % 2 or output_width_pixels % 2:
            raise ValueError("SplitCFA requires even dimensions")
        output_height_pixels //= 2
        output_width_pixels //= 2
    elif native_process_name == "StarAlignment":
        if "reference" not in source_shapes_by_port:
            raise ValueError("Missing registration reference")
        output_height_pixels, output_width_pixels = source_shapes_by_port["reference"][:2]
    elif native_process_name == "Resample":
        output_width_pixels = native_parameter_values["xSize"]
        output_height_pixels = native_parameter_values["ySize"]
    elif native_process_name in ("Rotation", "DynamicCrop"):
        output_height_pixels = output_width_pixels = math.ceil(math.hypot(output_width_pixels, output_height_pixels)) + 1
    elif native_process_name == "FastRotation" and native_parameter_values["mode"] in (1, 2):
        output_width_pixels, output_height_pixels = output_height_pixels, output_width_pixels
    elif native_process_name == "Crop":
        output_width_pixels += native_parameter_values["leftMargin"] + native_parameter_values["rightMargin"]
        output_height_pixels += native_parameter_values["topMargin"] + native_parameter_values["bottomMargin"]
    elif native_process_name == "IntegerResample":
        dimension_reduction_factor = -native_parameter_values["zoomFactor"]
        if dimension_reduction_factor < 2:
            raise ValueError("Expected integer reduction by at least two")
        output_width_pixels //= dimension_reduction_factor
        output_height_pixels //= dimension_reduction_factor
    if min(output_width_pixels, output_height_pixels) < 1:
        raise ValueError("PixInsight output would be empty")
    return output_height_pixels, output_width_pixels, output_channel_count


@contextmanager
def prepare_frame_exchange(
    frame_paths_by_port: dict[str, Path | tuple[Path, ...]],
    output_paths_by_port: dict[str, Path],
    frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
    operation_cancellation_callback: Callable[[], None],
    native_process_request: dict[str, object],
) -> Iterator[dict[str, object]]:
    """Reserve a fresh stage file and verify full output before the SDK can publish it.

    Args:
        frame_paths_by_port: Connected images from the SDK.
        output_paths_by_port: Exclusive destinations in the current stage.
        frame_scope_callback: Borrow pixels for non-native source layouts.
        operation_cancellation_callback: Checkpoint between input conversions.
        native_process_request: Trusted declaration of the selected operation and parameters.

    Yields:
        The channel descriptors and output layout for one request.

    Raises:
        ValueError: Input sizes differ or the output was not completely written.
    """
    with ExitStack() as input_resource_stack:
        expected_output_ports = {
            "AutomaticBackgroundExtractor": {"image", "model"},
            "ChannelExtraction": {"first", "second", "third"},
            "SplitCFA": {"cfa0", "cfa1", "cfa2", "cfa3"},
        }.get(native_process_request["process"], {"image"})
        if set(output_paths_by_port) != expected_output_ports or len(set(output_paths_by_port.values())) != len(expected_output_ports):
            raise ValueError("Missing or duplicate PixInsight output paths")
        exchange_directory_path = next(iter(output_paths_by_port.values())).parent
        sources_by_port = {}
        source_shapes_by_port = {}
        sequence_frame_paths = frame_paths_by_port.get("sequence")
        if sequence_frame_paths is not None:
            if len(frame_paths_by_port) != 1 or not isinstance(sequence_frame_paths, tuple):
                raise ValueError("Expected one ordered sequence")
            frame_paths_by_port = {
                str(sequence_frame_index): source_frame_path for sequence_frame_index, source_frame_path in enumerate(sequence_frame_paths)
            }
        for channel_port_identifier, channel_input_path in frame_paths_by_port.items():
            if not isinstance(channel_input_path, Path):
                raise ValueError("Expected an individual image path")
            operation_cancellation_callback()
            image_height_pixels, image_width_pixels, image_channel_count, channel_source_location = _describe_image_source(
                channel_input_path, channel_port_identifier, frame_scope_callback, input_resource_stack, exchange_directory_path
            )
            source_shapes_by_port[channel_port_identifier] = (image_height_pixels, image_width_pixels, image_channel_count)
            channel_source_location.update(width=image_width_pixels, height=image_height_pixels, channels=image_channel_count)
            sources_by_port[channel_port_identifier] = channel_source_location

        output_pixel_shape = resolve_output_shape(native_process_request, source_shapes_by_port)
        output_layouts_by_port = {}
        expected_bytes_by_path = {}
        output_height_pixels, output_width_pixels, output_channel_count = output_pixel_shape
        for output_port_identifier, output_image_path in output_paths_by_port.items():
            with output_image_path.open("xb") as output_header_stream:
                numpy.lib.format.write_array_header_1_0(
                    output_header_stream, {"descr": EXCHANGE_PIXEL_DTYPE.str, "fortran_order": False, "shape": output_pixel_shape}
                )
                output_offset_bytes = output_header_stream.tell()
            output_layouts_by_port[output_port_identifier] = {
                "width": output_width_pixels,
                "height": output_height_pixels,
                "channels": output_channel_count,
                "rows": PIXEL_BLOCK_ROWS,
                "output": {"path": output_image_path.as_posix(), "offset": output_offset_bytes},
            }
            expected_bytes_by_path[output_image_path] = (
                output_offset_bytes + output_height_pixels * output_width_pixels * output_channel_count * EXCHANGE_PIXEL_DTYPE.itemsize
            )
        exchange_request_fields = {"sources": sources_by_port, "rows": PIXEL_BLOCK_ROWS, "outputs": output_layouts_by_port}
        native_process_name = native_process_request["process"]
        if native_process_name in ("Rotation", "DynamicCrop"):
            geometry_directory_path = input_resource_stack.enter_context(open_exchange_workspace(exchange_directory_path))
            geometry_record_path = geometry_directory_path / "geometry.json"
            output_layouts_by_port["image"]["geometryPath"] = geometry_record_path.as_posix()
        if native_process_name in ("ImageCalibration", "CosmeticCorrection"):
            with open_exchange_workspace(exchange_directory_path) as calibration_directory_path:
                calibration_paths_by_port = {
                    source_port_identifier: (calibration_directory_path / f"{source_port_identifier}.xisf").as_posix()
                    for source_port_identifier in sources_by_port
                }
                try:
                    yield exchange_request_fields | {
                        "calibration": calibration_paths_by_port | {"directory": calibration_directory_path.as_posix()}
                    }
                finally:
                    for calibration_file_path in calibration_directory_path.glob("*.xisf"):
                        record_exchange_file(calibration_file_path, calibration_file_path.stat().st_size)
        elif sequence_frame_paths is None:
            yield exchange_request_fields
        else:
            with open_exchange_workspace(exchange_directory_path) as sequence_directory_path:
                sequence_source_records = list(sources_by_port.values())
                temporary_frame_paths = []
                for sequence_frame_index, source_location_record in enumerate(sequence_source_records):
                    temporary_frame_path = sequence_directory_path / f"frame-{sequence_frame_index:06d}.xisf"
                    source_location_record["temporaryPath"] = temporary_frame_path.as_posix()
                    temporary_frame_paths.append(temporary_frame_path)
                try:
                    yield exchange_request_fields | {"sources": {}, "sequence": sequence_source_records}
                finally:
                    for temporary_frame_path in temporary_frame_paths:
                        if temporary_frame_path.is_file():
                            record_exchange_file(temporary_frame_path, temporary_frame_path.stat().st_size)
        if native_process_name in ("Rotation", "DynamicCrop"):
            actual_height_pixels, actual_width_pixels = json.loads(geometry_record_path.read_text(encoding="utf-8-sig"))
            if not all(
                type(result_dimension_pixels) is int and 0 < result_dimension_pixels <= output_width_pixels
                for result_dimension_pixels in (actual_height_pixels, actual_width_pixels)
            ):
                raise ValueError("Invalid rotation output dimensions")
            result_image_path = output_paths_by_port["image"]
            with result_image_path.open("r+b") as result_header_stream:
                numpy.lib.format.write_array_header_1_0(
                    result_header_stream,
                    {
                        "descr": EXCHANGE_PIXEL_DTYPE.str,
                        "fortran_order": False,
                        "shape": (actual_height_pixels, actual_width_pixels, output_channel_count),
                    },
                )
                if result_header_stream.tell() != output_layouts_by_port["image"]["output"]["offset"]:
                    raise ValueError("Unexpected NPY header length")
                expected_bytes_by_path[result_image_path] = (
                    result_header_stream.tell()
                    + actual_height_pixels * actual_width_pixels * output_channel_count * EXCHANGE_PIXEL_DTYPE.itemsize
                )
        for output_image_path, expected_output_bytes in expected_bytes_by_path.items():
            with output_image_path.open("r+b") as output_image_stream:
                if os.fstat(output_image_stream.fileno()).st_size != expected_output_bytes:
                    raise ValueError("Incorrect PixInsight output length")
                os.fsync(output_image_stream.fileno())
