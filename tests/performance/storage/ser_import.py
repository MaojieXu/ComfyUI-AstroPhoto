"""Opt-in SER storage benchmark, isolated from the development host."""

from __future__ import annotations

import argparse
import json
import platform
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event

import av
import numpy
from sqlalchemy import select
from tests.performance.support.postgres import BenchmarkDatabaseManager
from tests.performance.support.runtime import InlineMediaOperationRunner

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.assets import AssetLibraryService, AssetTokenManager
from astrophoto.services.media import MediaLibraryService
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths

from .ser_profile import VideoImportProfile

SER_FILE_HEADER = struct.Struct("<14s7I120sQQ")
BENCHMARK_VIDEO_CASES = {
    "small": ("mp4", 640, 480, 30),
    "mono": ("ser", 1920, 1080, 120),
    "avi": ("avi", 1280, 720, 60),
    "short": ("mp4", 1920, 1080, 30),
    "long": ("mp4", 1920, 1080, 120),
    "ten": ("mov", 1280, 720, 60),
}


def generate_benchmark_video(source_video_path: Path, benchmark_case_name: str) -> None:
    """Generate one deterministic SER, AVI, MP4 or MOV benchmark source file.

    Args:
        source_video_path: Destination path receiving the generated video file.
        benchmark_case_name: Named case from BENCHMARK_VIDEO_CASES selecting format and size.
    """
    video_format_suffix, image_width_pixels, image_height_pixels, frame_count_total = BENCHMARK_VIDEO_CASES[benchmark_case_name]
    if video_format_suffix == "ser":
        pixel_random_generator = numpy.random.default_rng(72)
        with source_video_path.open("xb") as video_output_stream:
            video_output_stream.write(
                SER_FILE_HEADER.pack(
                    b"LUCAM-RECORDER",
                    0,
                    8,
                    0,
                    image_width_pixels,
                    image_height_pixels,
                    16,
                    frame_count_total,
                    b"",
                    0,
                    0,
                )
            )
            for _ in range(frame_count_total):
                video_output_stream.write(
                    pixel_random_generator.integers(
                        0,
                        65536,
                        (image_height_pixels, image_width_pixels),
                        dtype=numpy.uint16,
                    )
                )
        return
    video_codec_options = {
        "mp4": ["libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p"],
        "avi": ["ffv1", "-pix_fmt", "gray16le"],
        "mov": ["prores_ks", "-profile:v", "2", "-pix_fmt", "yuv422p10le"],
    }
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size={image_width_pixels}x{image_height_pixels}:rate=30",
            "-frames:v",
            str(frame_count_total),
            "-c:v",
            *video_codec_options[video_format_suffix],
            str(source_video_path),
        ],
        check=True,
    )


def verify_imported_video(source_video_path: Path, output_ser_path: Path, benchmark_case_name: str) -> None:
    """Verify a published SER file matches its generated benchmark source.

    Args:
        source_video_path: Original generated source video or SER path.
        output_ser_path: Published SER file produced by the import benchmark.
        benchmark_case_name: Named case from BENCHMARK_VIDEO_CASES selecting expected format.
    """
    video_format_suffix, image_width_pixels, image_height_pixels, frame_count_total = BENCHMARK_VIDEO_CASES[benchmark_case_name]
    is_rgb_video = video_format_suffix in ("mp4", "mov")
    video_bit_depth = 8 if video_format_suffix == "mp4" else 16
    with output_ser_path.open("rb") as imported_ser_stream:
        assert SER_FILE_HEADER.unpack(imported_ser_stream.read(178))[:8] == (
            b"LUCAM-RECORDER",
            0,
            100 if is_rgb_video else 0,
            0,
            image_width_pixels,
            image_height_pixels,
            video_bit_depth,
            frame_count_total,
        )
        if video_format_suffix == "ser":
            with source_video_path.open("rb") as source_video_stream:
                source_video_stream.seek(178)
                for _ in range(frame_count_total):
                    expected_ser_payload = source_video_stream.read(image_width_pixels * image_height_pixels * 2)
                    actual_ser_payload = imported_ser_stream.read(image_width_pixels * image_height_pixels * 2)
                    assert expected_ser_payload == actual_ser_payload
        else:
            frame_pixel_format = {
                "avi": "gray16le",
                "mp4": "rgb24",
                "mov": "rgb48le",
            }[video_format_suffix]
            with av.open(str(source_video_path)) as decoded_video_container:
                decoded_frame_count = 0
                for decoded_video_frame in decoded_video_container.decode(video=0):
                    decoded_frame_pixels = decoded_video_frame.to_ndarray(format=frame_pixel_format)
                    assert imported_ser_stream.read(decoded_frame_pixels.nbytes) == decoded_frame_pixels.tobytes()
                    decoded_frame_count += 1
                assert decoded_frame_count == frame_count_total
        assert not imported_ser_stream.read(1)


def run_ser_import_benchmark(
    benchmark_root_path: Path,
    source_video_path: Path,
    benchmark_case_name: str,
    is_plain_import_mode: bool,
) -> dict[str, object]:
    """Run the isolated SER import benchmark for one named video case.

    Args:
        benchmark_root_path: Temporary root hosting the isolated benchmark storage.
        source_video_path: Generated source video or SER file to import.
        benchmark_case_name: Named case from BENCHMARK_VIDEO_CASES selecting verification.
        is_plain_import_mode: Whether instrumented probes and profiler spans are disabled.

    Returns:
        Mapping of profile metrics, timings, byte counts and frame rate for one run.
    """
    benchmark_database_manager = BenchmarkDatabaseManager()
    benchmark_storage_root = benchmark_root_path / ".astrophoto"
    benchmark_storage_root.mkdir()
    managed_media_files = ManagedMediaPaths(LibraryStorageLayout(benchmark_storage_root))
    inline_import_runner = InlineMediaOperationRunner(
        benchmark_database_manager, RuntimeMediaSettings()
    )
    media_runtime_service = MediaLibraryService(
        database_transaction_manager=benchmark_database_manager,
        asset_record_service=AssetLibraryService(
            benchmark_database_manager,
            AssetTokenManager("test", "bench"),
            managed_media_files,
        ),
        managed_media_paths=managed_media_files,
        media_operation_runner=inline_import_runner,
        media_runtime_settings=inline_import_runner.media_runtime_settings,
        application_runtime_id="test",
    )
    import_media_request = MediaImportInput(
        media_type="video",
        source=HostPathsSource(kind="host_paths", paths=[str(source_video_path)]),
    )
    video_import_profile = VideoImportProfile()

    try:
        with (
            video_import_profile.activate_import_probes() if not is_plain_import_mode else nullcontext(),
            video_import_profile.record_process_memory_samples(),
        ):
            initial_cpu_seconds = time.process_time()
            benchmark_start_seconds = time.perf_counter()
            with video_import_profile.measure_span_duration("preview"):
                import_preview_plan = build_import_preview(media_runtime_service, import_media_request)
                assert (
                    import_preview_plan.is_import_allowed
                    and import_preview_plan.import_plan_item_records[0].planned_action_kind == "to_ser"
                ), import_preview_plan.import_plan_blocker_messages
            with video_import_profile.measure_span_duration("submit"):
                submitted_operation_id = commit_import_plan(
                    media_runtime_service,
                    import_preview_plan.import_preview_identifier,
                    "benchmark",
                ).media_operation_identifier
            with video_import_profile.measure_span_duration("execute"):
                inline_import_runner.queued_media_operations[submitted_operation_id](
                    MediaOperationControlState(Event(), Event())
                )
            with video_import_profile.measure_span_duration("receipt"):
                imported_receipt_record = read_import_receipt(media_runtime_service, submitted_operation_id)
                assert (
                    imported_receipt_record.operation_status_kind == "completed"
                    and imported_receipt_record.created_asset_count == 1
                ), repr(imported_receipt_record)[:500]
                created_asset_detail = media_runtime_service.asset_record_service.read_asset_detail(
                    imported_receipt_record.created_unit_results[0].created_asset_identifier
                )
                assert (
                    created_asset_detail.asset_file_count == 1
                    and created_asset_detail.asset_media_type == "video"
                )
            elapsed_benchmark_seconds = time.perf_counter() - benchmark_start_seconds
            elapsed_cpu_seconds = time.process_time() - initial_cpu_seconds
        with benchmark_database_manager.open_read_session() as database_read_session:
            managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
            published_video_path = (
                managed_media_files.resolve_asset_directory("video", created_asset_detail.asset_display_name)
                / managed_file_record.managed_file_stored_filename
            )
            verify_imported_video(
                source_video_path,
                published_video_path,
                benchmark_case_name,
            )
            assert managed_file_record.managed_file_size_bytes == published_video_path.stat().st_size
            return {
                **video_import_profile.collect_profile_metrics(),
                "case": benchmark_case_name,
                "plain": is_plain_import_mode,
                "total": elapsed_benchmark_seconds,
                "cpu": elapsed_cpu_seconds,
                "input_bytes": source_video_path.stat().st_size,
                "output_bytes": managed_file_record.managed_file_size_bytes,
                "fps": BENCHMARK_VIDEO_CASES[benchmark_case_name][-1] / elapsed_benchmark_seconds,
            }
    finally:
        benchmark_database_manager.close_benchmark_database()


def run_ser_import_cli() -> None:
    """Parse standalone SER benchmark arguments and run isolated child measurements."""
    benchmark_argument_parser = argparse.ArgumentParser()
    benchmark_argument_parser.add_argument(
        "--cases",
        nargs="+",
        choices=BENCHMARK_VIDEO_CASES,
        default=list(BENCHMARK_VIDEO_CASES),
    )
    benchmark_argument_parser.add_argument("--runs", type=int, default=3)
    benchmark_argument_parser.add_argument("--output", type=Path, required=True)
    benchmark_argument_parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    benchmark_argument_parser.add_argument("--plain", action="store_true", help=argparse.SUPPRESS)
    parsed_cli_arguments = benchmark_argument_parser.parse_args()
    output_json_path = parsed_cli_arguments.output.resolve()
    if not __debug__ or parsed_cli_arguments.runs < 1 or output_json_path.exists():
        benchmark_argument_parser.error("Require assertions, positive runs and a fresh output path")
    output_json_path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output_json_path.parent) as benchmark_temporary_directory:
        temporary_root_path = Path(benchmark_temporary_directory)
        if parsed_cli_arguments.child:
            benchmark_result_row = run_ser_import_benchmark(
                temporary_root_path,
                parsed_cli_arguments.child,
                parsed_cli_arguments.cases[0],
                parsed_cli_arguments.plain,
            )
            output_json_path.write_text(json.dumps(benchmark_result_row), encoding="utf8")
            return
        benchmark_report_payload = dict(
            os=platform.platform(),
            cpu=platform.processor(),
            python=platform.python_version(),
            av=av.__version__,
            numpy=numpy.__version__,
            cases=BENCHMARK_VIDEO_CASES,
            runs=parsed_cli_arguments.runs,
            rows=[],
        )
        for benchmark_case_name in parsed_cli_arguments.cases:
            source_video_path = temporary_root_path / (benchmark_case_name + "." + BENCHMARK_VIDEO_CASES[benchmark_case_name][0])
            generate_benchmark_video(source_video_path, benchmark_case_name)
            for trial_round_index in range(parsed_cli_arguments.runs + 1):
                trial_output_path = temporary_root_path / f"{benchmark_case_name}-{trial_round_index}.json"
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tests.performance.storage.ser_import",
                        "--child",
                        str(source_video_path),
                        "--cases",
                        benchmark_case_name,
                        "--output",
                        str(trial_output_path),
                        *(["--plain"] if trial_round_index == 0 else []),
                    ],
                    check=True,
                )
                benchmark_result_row = json.loads(trial_output_path.read_text(encoding="utf8"))
                benchmark_report_payload["rows"].append(benchmark_result_row)
                output_json_path.write_text(
                    json.dumps(benchmark_report_payload, indent=2),
                    encoding="utf8",
                )
                print(
                    benchmark_case_name,
                    trial_round_index,
                    round(benchmark_result_row["total"], 3),
                    round(
                        (benchmark_result_row["peak"] - benchmark_result_row["rss_start"]) / 2**20,
                        1,
                    ),
                    flush=True,
                )
            source_video_path.unlink()


if __name__ == "__main__":
    run_ser_import_cli()
