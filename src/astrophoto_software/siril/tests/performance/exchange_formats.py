"""Isolated Siril format capability checks on a small asymmetric frame."""

import os
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy
import tifffile
from astropy.io import fits
from numpy.typing import NDArray

XISF_ATTACHMENT_OFFSET_BYTES = 4096
FORMAT_CHECK_TIMEOUT_SECONDS = 20
STDOUT_TAIL_BYTES = 450
STDERR_TAIL_BYTES = 350


def write_xisf_file(xisf_file_path: Path, channel_image_planes: NDArray[numpy.float32]) -> None:
    """Write a small planar Float32 RGB image as an XISF file.

    Args:
        xisf_file_path: Destination path for the generated XISF file.
        channel_image_planes: Float32 image planes with shape (3, height, width).
    """
    image_channel_count, image_height_pixels, image_width_pixels = (
        channel_image_planes.shape
    )
    xisf_xml_header_bytes = (
        f'<xisf version="1.0" xmlns="http://www.pixinsight.com/xisf">'
        f'<Image geometry="{image_width_pixels}:{image_height_pixels}:{image_channel_count}" sampleFormat="Float32" colorSpace="RGB" '
        f'pixelStorage="Planar" bounds="0:1" location="attachment:{XISF_ATTACHMENT_OFFSET_BYTES}:{channel_image_planes.nbytes}"/></xisf>'
    ).encode()
    with xisf_file_path.open("xb") as xisf_output_stream:
        xisf_output_stream.write(
            (
                b"XISF0100"
                + struct.pack("<II", len(xisf_xml_header_bytes), 0)
                + xisf_xml_header_bytes
            ).ljust(XISF_ATTACHMENT_OFFSET_BYTES, b"\0")
        )
        numpy.ascontiguousarray(
            channel_image_planes, dtype="<f4"
        ).tofile(xisf_output_stream)


def check_exchange_formats(temporary_workspace_path: Path) -> None:
    """Check Siril format load and save round trips in an isolated workspace.

    Args:
        temporary_workspace_path: Isolated workspace directory holding check files.
    """
    reference_rgb_planes = numpy.random.default_rng(42).random(
        (3, 40, 60), dtype=numpy.float32
    )
    reference_rgb_planes[0, 0, :2] = [-0.1, 1.2]
    fits.writeto(
        temporary_workspace_path / "src.fit", reference_rgb_planes
    )
    tifffile.imwrite(
        temporary_workspace_path / "src.tif",
        reference_rgb_planes.transpose(1, 2, 0),
        photometric="rgb",
        metadata=None,
    )
    write_xisf_file(
        temporary_workspace_path / "src.xisf", reference_rgb_planes
    )
    siril_initialization_file_path = temporary_workspace_path / "siril.ini"
    siril_initialization_file_path.write_text(
        "[core]\nforce_16bit=false\n"
    )
    isolated_environment_values = os.environ.copy()
    for environment_variable_name in (
        "TEMP",
        "TMP",
        "APPDATA",
        "USERPROFILE",
        "HOME",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
    ):
        isolated_environment_values[environment_variable_name] = str(
            temporary_workspace_path
        )
    siril_script_file_path = temporary_workspace_path / "check.ssf"

    def run_format_check(source_format_extension: str, siril_script_commands: str) -> bool:
        """Write and run one offline Siril script, printing output tails on failure.

        Args:
            source_format_extension: Format identifier used in the diagnostic output.
            siril_script_commands: Load and save commands for this format.

        Returns:
            Whether Siril completed the script successfully.
        """
        siril_script_file_path.write_text(f"requires 1.4.0\n{siril_script_commands}close\n")
        siril_process_result = subprocess.run(
            [
                r"C:\Program Files\Siril\bin\siril-cli.exe",
                "--offline",
                "--initfile",
                str(siril_initialization_file_path),
                "-s",
                str(siril_script_file_path),
            ],
            env=isolated_environment_values,
            cwd=temporary_workspace_path,
            capture_output=True,
            timeout=FORMAT_CHECK_TIMEOUT_SECONDS,
        )
        if siril_process_result.returncode:
            print(
                source_format_extension,
                siril_process_result.stdout[-STDOUT_TAIL_BYTES:],
                siril_process_result.stderr[-STDERR_TAIL_BYTES:],
            )
            return False
        return True

    def calculate_row_order_difference_counts(saved_rgb_planes: numpy.ndarray) -> list[int]:
        """Count sample differences for stored and vertically reversed rows.

        Args:
            saved_rgb_planes: Round-trip image in channel, row, column order.

        Returns:
            Sample mismatch counts in the two candidate row orders.
        """
        return [
            numpy.count_nonzero(oriented_rgb_planes != reference_rgb_planes)
            for oriented_rgb_planes in (saved_rgb_planes, saved_rgb_planes[:, ::-1])
        ]

    for source_format_extension in ("fit", "tif", "xisf"):
        if not run_format_check(
            source_format_extension,
            f"load src.{source_format_extension}\n"
            f"save from{source_format_extension}\n"
            f"savetif32 to{source_format_extension}\n",
        ):
            continue
        saved_fits_planes = fits.getdata(
            next(
                temporary_workspace_path.glob(
                    f"from{source_format_extension}.fit*"
                )
            )
        )
        saved_tiff_pixels = tifffile.memmap(
            temporary_workspace_path / f"to{source_format_extension}.tif",
            mode="r",
        )
        for comparison_result_label, compared_rgb_planes in (
            ("read", saved_fits_planes),
            ("roundtrip", saved_tiff_pixels.transpose(2, 0, 1)),
        ):
            print(
                source_format_extension,
                comparison_result_label,
                compared_rgb_planes.shape,
                compared_rgb_planes.dtype,
                compared_rgb_planes.min(),
                compared_rgb_planes.max(),
                calculate_row_order_difference_counts(compared_rgb_planes),
            )
        del saved_tiff_pixels, compared_rgb_planes
    if run_format_check("jxl", "load src.fit\nsavejxl probe -quality=10.0\nload probe.jxl\nsave fromjxl\n"):
        jxl_fits_planes = fits.getdata(next(temporary_workspace_path.glob("fromjxl.fit*")))
        print(
            "jxl",
            jxl_fits_planes.dtype,
            jxl_fits_planes.min(),
            jxl_fits_planes.max(),
            calculate_row_order_difference_counts(jxl_fits_planes),
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        dir=Path(__file__).resolve().parents[5] / ".artifact/temp"
    ) as temporary_directory_path:
        check_exchange_formats(Path(temporary_directory_path))
