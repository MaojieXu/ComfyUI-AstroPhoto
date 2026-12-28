"""Serial full-resolution IMAGE exchange with a dedicated Siril process."""

import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

import numpy
from astropy.io import fits

from astrophoto.nodes.exchange import open_resource_allocation, record_exchange_file

from . import session

GRAYSCALE_CHANNEL_COUNT = 1
RGB_CHANNEL_COUNT = 3
SINGLE_IMAGE_BATCH_COUNT = 1
DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS = 60


def _write_fits_input(input_file_path: Path, input_image_pixels: numpy.ndarray, bayer_pattern_name: str | None = None) -> None:
    """Write a native HWC frame as monochrome or planar RGB Float32 FITS.

    Args:
        input_file_path: Private CLI input.
        input_image_pixels: Decoded HWC frame.
        bayer_pattern_name: Optional temporary CFA pattern.
    """
    if input_image_pixels.ndim != 3 or input_image_pixels.shape[-1] not in (1, 3) or input_image_pixels.dtype != numpy.float32:
        raise ValueError("Expected Float32 grayscale or RGB pixels")
    planar_image_pixels = (
        input_image_pixels[..., 0] if input_image_pixels.shape[-1] == 1 else numpy.moveaxis(input_image_pixels, -1, 0)
    )
    input_image_header = fits.Header()
    if bayer_pattern_name:
        input_image_header["BAYERPAT"] = bayer_pattern_name
    fits.writeto(input_file_path, numpy.ascontiguousarray(planar_image_pixels), header=input_image_header)
    record_exchange_file(input_file_path, input_file_path.stat().st_size)


def _read_fits_output(output_file_path: Path, expected_bhwc_shape: tuple[int, ...] | None) -> numpy.ndarray:
    """Detach native Float32 pixels before releasing the temporary result.

    Args:
        output_file_path: Siril output owned by this exchange.
        expected_bhwc_shape: Requested batch, height, width and channels.
    """
    result_image_planes = result_frame_pixels = None
    try:
        with fits.open(output_file_path, memmap=True) as result_image_hdus:
            result_image_planes = result_image_hdus[0].data
            if result_image_planes is None or result_image_planes.dtype.kind != "f" or result_image_planes.dtype.itemsize != 4:
                raise ValueError("Expected Float32 FITS output")
            result_frame_pixels = (
                result_image_planes[..., None] if result_image_planes.ndim == 2 else numpy.moveaxis(result_image_planes, 0, -1)
            )
            if result_frame_pixels.ndim != 3 or result_frame_pixels.shape[-1] not in (1, 3) or not result_frame_pixels.size:
                raise ValueError("Unsupported Siril image layout")
            if expected_bhwc_shape and result_frame_pixels.shape != expected_bhwc_shape[1:]:
                raise ValueError("Unexpected Siril result dimensions")
            return numpy.array(result_frame_pixels[None], dtype=numpy.float32, order="C", copy=True)
    finally:
        del result_frame_pixels, result_image_planes
        output_file_path.unlink(missing_ok=True)


def _build_exchange_commands(
    frame_operation_commands: tuple[tuple[str, ...], ...],
    source_port_names: set[str],
    sequence_frame_count: int,
) -> tuple[str, ...]:
    """Wrap trusted processing commands in private FITS input and output operations.

    Args:
        frame_operation_commands: Commands from the registered callback.
        source_port_names: Connected input names.
        sequence_frame_count: Number of files in the ordered sequence.
    """
    operation_command_name = frame_operation_commands[0][0] if frame_operation_commands else ""
    exchange_command_lines = ["setext fit", "set32bits"]
    if sequence_frame_count:
        if operation_command_name == "setref" and int(frame_operation_commands[0][2]) > sequence_frame_count:
            raise ValueError("Reference frame is outside the supplied sequence")
        exchange_command_lines.append("link frames_ -start=1")
    elif operation_command_name not in {"rgbcomp", "calibrate_single", "merge_cfa", "ffti"}:
        exchange_command_lines.append("load image.fit")
    for operation_command_tokens in frame_operation_commands:
        if operation_command_tokens[0] in {"calibrate", "calibrate_single"}:
            calibration_master_names = sorted(source_port_names & {"bias", "dark", "flat"})
            if not calibration_master_names:
                raise ValueError("Connect a bias, dark or flat master for calibration")
            if "-opt" in operation_command_tokens and "dark" not in calibration_master_names:
                raise ValueError("Dark optimization requires a master dark")
            if "-equalize_cfa" in operation_command_tokens and "flat" not in calibration_master_names:
                raise ValueError("Flat equalization requires a master flat")
            operation_command_tokens += tuple(
                f"-{master_port_name}=masters/{master_port_name}.fit" for master_port_name in calibration_master_names
            )
        exchange_command_lines.append(" ".join(operation_command_tokens))
    if not sequence_frame_count and operation_command_name not in {"calibrate_single", "rgbcomp"}:
        if operation_command_name not in {
            "split",
            "split_cfa",
            "extract_Green",
            "extract_Ha",
            "extract_HaOIII",
            "fftd",
            "extract",
        }:
            exchange_command_lines.append("save result.fit")
        exchange_command_lines.append("close")
    return tuple(exchange_command_lines)


def _resolve_exchange_outputs(
    exchange_directory_path: Path, operation_command_name: str, target_paths_by_port: dict[str, tuple[Path, ...]]
) -> list[tuple[Path, Path]]:
    """Match each result to its declared port, refusing gaps and ambiguous file sets.

    Args:
        exchange_directory_path: Private directory holding Siril output.
        operation_command_name: First command of the operation.
        target_paths_by_port: SDK destinations by output port.
    """
    if "sequence" in target_paths_by_port:
        sequence_result_paths = target_paths_by_port["sequence"]
        indexed_result_paths = {}
        for generated_file_path in exchange_directory_path.glob("result_frames_*.fit"):
            member_index_text = generated_file_path.stem[len("result_frames_") :]
            if member_index_text.isdecimal():
                member_index_value = int(member_index_text)
                if member_index_value in indexed_result_paths:
                    raise ValueError("Duplicate Siril sequence member")
                indexed_result_paths[member_index_value] = generated_file_path
        expected_member_indices = set(range(1, len(sequence_result_paths) + 1))
        missing_member_indices = sorted(expected_member_indices.difference(indexed_result_paths))
        if missing_member_indices:
            raise ValueError(
                f"Siril failed to produce {len(missing_member_indices)} frame(s), first missing indices: {missing_member_indices[:10]}"
            )
        if len(indexed_result_paths) != len(sequence_result_paths):
            raise ValueError("Siril produced unexpected sequence members")
        return [
            (indexed_result_paths[member_index_value], member_target_path)
            for member_index_value, member_target_path in enumerate(sequence_result_paths, 1)
        ]
    if operation_command_name in {"extract", "split_cfa"}:
        generated_plane_paths = sorted(
            generated_file_path
            for generated_file_path in exchange_directory_path.glob("*.fit")
            if generated_file_path.name != "image.fit"
        )
        if len(generated_plane_paths) != len(target_paths_by_port):
            raise ValueError("Incomplete Siril plane extraction")
        return [
            (generated_file_path, destination_file_paths[0])
            for generated_file_path, destination_file_paths in zip(
                generated_plane_paths, target_paths_by_port.values(), strict=True
            )
        ]
    source_result_names = {
        "calibrate_single": {"image": "result_image.fit"},
        "extract_Green": {"image": "Green_image.fit"},
        "extract_Ha": {"image": "Ha_image.fit"},
        "extract_HaOIII": {"hydrogen": "Ha_image.fit", "oxygen": "OIII_image.fit"},
    }.get(operation_command_name, {})
    return [
        (
            exchange_directory_path
            / source_result_names.get(
                output_port_name, "result.fit" if output_port_name == "image" else f"{output_port_name}.fit"
            ),
            destination_file_paths[0],
        )
        for output_port_name, destination_file_paths in target_paths_by_port.items()
    ]


def _validate_input_layout(
    operation_command_tokens: tuple[str, ...], source_pixel_shape: tuple[int, ...], bayer_pattern_name: str | None
) -> None:
    """Reject incompatible layouts before starting the CLI.

    Args:
        operation_command_tokens: First registered operation.
        source_pixel_shape: Height, width and channels.
        bayer_pattern_name: Explicit sensor pattern, if selected.
    """
    operation_command_name = operation_command_tokens[0]
    if (bayer_pattern_name or operation_command_name in {"merge_cfa", "rgbcomp", "fix_xtrans"}) and source_pixel_shape[2] != 1:
        raise ValueError("Expected a monochrome image")
    if operation_command_name in {"split", "ccm", "rmgreen", "unpurple", "satu"} and source_pixel_shape[2] != 3:
        raise ValueError("Expected an RGB image")
    if operation_command_name == "binxy" and any(
        axis_length_pixels % int(operation_command_tokens[1]) for axis_length_pixels in source_pixel_shape[:2]
    ):
        raise ValueError("Image dimensions must be divisible by the binning factor")


class SirilImageExchangeAdapter:
    """Exchange private FITS files through the shared CLI session."""

    def run_siril_autostretch_exchange(
        self,
        executable_filesystem_path: Path,
        input_image_pixels: numpy.ndarray,
        *,
        shadows_clipping_value: float,
        target_background_value: float | None,
        is_linked_channels: bool,
        operation_cancellation_callback: Callable[[], None],
        input_source_generation_key: object | None = None,
        operation_timeout_seconds: float = DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS,
    ) -> numpy.ndarray:
        """Execute one Siril autostretch exchange and return detached BHWC Float32 pixels.

        Args:
            executable_filesystem_path: Local validated Siril CLI path used by the CLI session.
            input_image_pixels: One-batch BHWC Float32 gray or RGB pixels from the node host.
            shadows_clipping_value: Finite shadows clipping position forwarded to Siril autostretch.
            target_background_value: Optional normalized target background; None selects the diagnostic round trip.
            is_linked_channels: Whether Siril applies linked channel stretching.
            operation_cancellation_callback: Callback polled for cancellation while waiting on locks or CLI progress.
            input_source_generation_key: Host identity, never used to share temporary files.
            operation_timeout_seconds: Maximum seconds allowed for lock wait and CLI exchange.

        Returns:
            Detached BHWC Float32 pixels with the same shape as input_image_pixels.

        Raises:
            ValueError: The input is not one Float32 gray or RGB image or the timeout is invalid.
            RuntimeError: The CLI exits, rejects the request, or returns an invalid response.
        """
        if (
            input_image_pixels.ndim != 4
            or input_image_pixels.shape[0] != SINGLE_IMAGE_BATCH_COUNT
            or input_image_pixels.shape[-1] not in (GRAYSCALE_CHANNEL_COUNT, RGB_CHANNEL_COUNT)
            or input_image_pixels.dtype != numpy.float32
            or not input_image_pixels.size
        ):
            raise ValueError("Expected one Float32 gray or RGB image")
        stretch_command_tokens = ("autostretch",) + (("-linked",) if is_linked_channels else ())
        with tempfile.TemporaryDirectory(prefix="siril-exchange-") as exchange_directory_name:
            exchange_directory_path = Path(exchange_directory_name)
            captured_result_frames = []
            self.run_frame_exchange(
                executable_filesystem_path,
                {"image": exchange_directory_path / "image.npy"},
                {"image": (exchange_directory_path / "result.npy",)},
                (stretch_command_tokens + (repr(float(shadows_clipping_value)), repr(target_background_value)),)
                if target_background_value is not None
                else (),
                operation_cancellation_callback,
                operation_timeout_seconds,
                exchange_directory_path,
                lambda _: nullcontext(input_image_pixels[0]),
                lambda _, result_frame_pixels: captured_result_frames.append(result_frame_pixels),
                None,
            )
            return captured_result_frames[0][None]

    def run_frame_exchange(
        self,
        executable_filesystem_path: Path,
        frame_paths_by_port: dict[str, Path | tuple[Path, ...]],
        target_paths_by_port: dict[str, tuple[Path, ...]],
        frame_operation_commands: tuple[tuple[str, ...], ...],
        operation_cancellation_callback: Callable[[], None],
        operation_timeout_seconds: float,
        exchange_directory_path: Path,
        frame_scope_callback: Callable[[Path], AbstractContextManager[numpy.ndarray]],
        frame_writer_callback: Callable[[Path, numpy.ndarray], None],
        bayer_pattern_name: str | None,
    ) -> None:
        """Stage inputs one at a time and detach each result before SDK publication.

        Args:
            executable_filesystem_path: Validated CLI executable.
            frame_paths_by_port: Leased input paths in declared order.
            target_paths_by_port: Unpublished NPY destinations.
            frame_operation_commands: Ordered operation tokens.
            operation_cancellation_callback: Cancellation checkpoint.
            operation_timeout_seconds: Request deadline.
            exchange_directory_path: Private node exchange workspace.
            frame_scope_callback: Borrow one Float32 HWC input.
            frame_writer_callback: Publish a detached result to the SDK stage.
            bayer_pattern_name: Optional pattern for temporary input headers.
        """
        remaining_time_callback = session.create_remaining_time_callback(
            operation_cancellation_callback, operation_timeout_seconds
        )
        sequence_source_paths = frame_paths_by_port.get("sequence", ())
        sequence_frame_count = len(sequence_source_paths) if isinstance(sequence_source_paths, tuple) else 0
        exchange_command_lines = _build_exchange_commands(
            frame_operation_commands, set(frame_paths_by_port), sequence_frame_count
        )
        initial_command_tokens = frame_operation_commands[0] if frame_operation_commands else ("",)
        operation_command_name = initial_command_tokens[0]
        source_pixel_shape = None
        for input_port_name, input_path_value in frame_paths_by_port.items():
            if not input_port_name.isidentifier():
                raise ValueError("Invalid input port")
            input_member_paths = input_path_value if isinstance(input_path_value, tuple) else (input_path_value,)
            for source_member_index, source_file_path in enumerate(input_member_paths, 1):
                remaining_time_callback()
                input_file_path = exchange_directory_path / f"{input_port_name}.fit"
                if input_port_name == "sequence":
                    input_file_path = exchange_directory_path / f"source_{source_member_index:08d}.fit"
                elif input_port_name in {"bias", "dark", "flat"}:
                    input_file_path = exchange_directory_path / "masters" / input_file_path.name
                    input_file_path.parent.mkdir(exist_ok=True)
                with frame_scope_callback(source_file_path) as input_image_pixels:
                    if source_pixel_shape is None:
                        source_pixel_shape = input_image_pixels.shape
                        _validate_input_layout(initial_command_tokens, source_pixel_shape, bayer_pattern_name)
                    elif source_pixel_shape != input_image_pixels.shape:
                        raise ValueError("Siril input dimensions or channel counts differ")
                    _write_fits_input(input_file_path, input_image_pixels, bayer_pattern_name)
                del input_image_pixels
        if source_pixel_shape is None:
            raise ValueError("Missing Siril input")
        session.run_siril_commands(
            executable_filesystem_path,
            exchange_command_lines,
            cancellation_check_callback=operation_cancellation_callback,
            operation_timeout_seconds=remaining_time_callback(),
            exchange_directory_path=exchange_directory_path,
        )
        expected_result_shape = (1, *source_pixel_shape)
        if operation_command_name == "rgbcomp":
            expected_result_shape = (1, *source_pixel_shape[:2], 3)
        elif operation_command_name in {
            "crop",
            "rotate",
            "binxy",
            "resample",
            "merge_cfa",
            "split",
            "split_cfa",
            "extract_Green",
            "extract_Ha",
            "extract_HaOIII",
            "calibrate",
            "calibrate_single",
            "register",
            "setref",
        }:
            expected_result_shape = None
        for output_file_path, target_file_path in _resolve_exchange_outputs(
            exchange_directory_path, operation_command_name, target_paths_by_port
        ):
            remaining_time_callback()
            if output_file_path.is_symlink() or not output_file_path.is_file():
                raise RuntimeError(f"Siril {operation_command_name} did not generate {output_file_path.name}")
            output_file_bytes = output_file_path.stat().st_size
            record_exchange_file(output_file_path, output_file_bytes)
            with open_resource_allocation("memory", output_file_bytes):
                decoded_result_pixels = _read_fits_output(output_file_path, expected_result_shape)
                if (
                    operation_command_name in {"split", "split_cfa", "merge_cfa", "extract_Ha", "extract_HaOIII", "extract_Green"}
                    and decoded_result_pixels.shape[-1] != 1
                ):
                    raise ValueError("Expected a monochrome output plane")
                if "sequence" in target_paths_by_port:
                    expected_result_shape = decoded_result_pixels.shape
                remaining_time_callback()
                frame_writer_callback(target_file_path, decoded_result_pixels[0])
                del decoded_result_pixels


siril_image_exchange_adapter = SirilImageExchangeAdapter()
