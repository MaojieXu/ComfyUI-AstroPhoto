"""Opt-in checks for performance entry points without a host or browser."""

import json
import re
from contextlib import ExitStack
from pathlib import Path

import numpy
import pytest
from tests.performance import __main__ as performance_cli_module


def test_module_entries_expose_unique_scenarios(capsys):
    """Each module advertises unique IDs and real source locations."""
    seen_scenario_identifiers = set()
    for scenario_module_path in Path(__file__).parent.glob("*/*.py"):
        if not re.search(
            r"\b[A-Z0-9_]*SCENARIOS\s*=",
            scenario_module_path.read_text(encoding="utf8"),
        ):
            continue
        scenario_module_name = f"{scenario_module_path.parent.name}.{scenario_module_path.stem}"
        parsed_cli_arguments = performance_cli_module.build_performance_argument_parser().parse_args(
            ["list", scenario_module_name, "--json"]
        )
        assert parsed_cli_arguments.handler(parsed_cli_arguments) == 0
        for declared_scenario_case in json.loads(capsys.readouterr().out):
            assert declared_scenario_case["id"] not in seen_scenario_identifiers
            assert (
                performance_cli_module.PROJECT_ROOT_PATH / declared_scenario_case["entry"]
            ).is_file()
            seen_scenario_identifiers.add(declared_scenario_case["id"])
    assert {
        "storage.fits_import",
        "mcp.management",
        "frontend.asset_library",
    } <= seen_scenario_identifiers, ", ".join(sorted(seen_scenario_identifiers))


def test_scoped_selection_rejects_unmatched_scenarios():
    """Reject unmatched scenarios rather than running the entire module."""
    parsed_cli_arguments = performance_cli_module.build_performance_argument_parser().parse_args(
        ["list", "database.business", "--scenario", "database.transactions"]
    )
    assert [
        selected_scenario_case.benchmark_scenario_identifier
        for selected_scenario_case in performance_cli_module._select_performance_scenarios(
            parsed_cli_arguments
        )
    ] == ["database.transactions"]
    parsed_cli_arguments.scenario = "storage.fits_import"
    with pytest.raises(SystemExit, match="Missing"):
        performance_cli_module._select_performance_scenarios(parsed_cli_arguments)


def test_video_instrumentation_exposes_probe_context():
    """Enter and release all production hooks without invoking a decoder."""
    from tests.performance.storage.ser_import import VideoImportProfile

    with VideoImportProfile().activate_import_probes():
        pass


def test_storage_probes_record_staged_and_published_bytes(tmp_path: Path):
    """Check hook binding, byte attribution and removal on a four-byte fixture."""
    from tests.performance.support.profiler import BenchmarkInstrumentationEngine
    from tests.performance.support.profiling_astrophoto import collect_storage_file_operations

    from astrophoto.storage.library.layout import LibraryStorageLayout
    from astrophoto.storage.media import ManagedMediaPaths, publication, reading, staging, uploads

    library_storage_root = tmp_path / "library"
    library_storage_root.mkdir()
    managed_media_paths = ManagedMediaPaths(LibraryStorageLayout(library_storage_root))
    storage_probe_engine = BenchmarkInstrumentationEngine()
    publish_original_file = publication.publish_staged_file
    with ExitStack() as storage_probe_stack:
        collect_storage_file_operations(storage_probe_engine, storage_probe_stack)
        upload_file_writer = uploads.create_upload_writer(
            managed_media_paths, "ad944432-933d-4c83-a0d4-cf03de4b13e6", maximum_upload_bytes=4
        )
        upload_file_writer.write_upload_chunk(b"fits")
        upload_file_writer.finish_upload_file()
        stage_file_key = managed_media_paths.allocate_operation_stage_key(1, 0)
        staged_media_file = staging.write_image_array(managed_media_paths, stage_file_key, numpy.ones((2, 2), dtype=numpy.uint16))
        published_media_file = publication.publish_staged_file(
            managed_media_paths,
            staged_media_file,
            asset_media_type="image",
            media_asset_name="M42",
            stored_media_filename="frame.zarr",
            should_create_asset_directory=True,
        )
        reading.copy_managed_file(
            managed_media_paths,
            published_media_file.published_relative_key,
            tmp_path,
            "copy.zarr",
            published_media_file.published_file_identity,
        )
    assert publication.publish_staged_file is publish_original_file
    for expected_span_name in ("file.upload.finish", "file.write_image_array", "file.publish", "file.copy_out"):
        assert [
            recorded_file_span.span_attribute_mapping["logical_bytes"]
            for recorded_file_span in storage_probe_engine.recorded_span_events
            if recorded_file_span.declared_span_name == expected_span_name
        ] == [4 if expected_span_name == "file.upload.finish" else staged_media_file.staged_file_identity.media_size_bytes]


def test_import_profile_counts_compressed_image_bytes(tmp_path: Path):
    """Measure only the byte counter for one isolated image write."""
    from tests.performance.storage.import_profile import ImportBenchmarkProfile

    from astrophoto.storage.library.layout import LibraryStorageLayout
    from astrophoto.storage.media import ManagedMediaPaths, staging

    managed_media_paths = ManagedMediaPaths(LibraryStorageLayout(tmp_path))
    stage_file_key = managed_media_paths.allocate_operation_stage_key(1, 0)
    import_probe_profile = ImportBenchmarkProfile()
    with import_probe_profile.activate_import_probes():
        staged_image_file = staging.write_image_array(managed_media_paths, stage_file_key, numpy.ones((2, 2), dtype=numpy.uint16))
    assert import_probe_profile.build_profile_record()["bytes"] == {
        "write_image_array": staged_image_file.staged_file_identity.media_size_bytes
    }


def test_unknown_scale_reports_rejected_workload(tmp_path, monkeypatch):
    """Record rejected workloads under the default report tree without running a scenario."""
    monkeypatch.setattr(
        performance_cli_module,
        "PERFORMANCE_REPORT_ROOT",
        tmp_path
        / performance_cli_module.PERFORMANCE_REPORT_ROOT.relative_to(
            performance_cli_module.PROJECT_ROOT_PATH
        ),
    )
    parsed_cli_arguments = performance_cli_module.build_performance_argument_parser().parse_args(
        ["run", "storage.fits_import", "--scale", "unknown"]
    )
    assert parsed_cli_arguments.handler(parsed_cli_arguments) == 1
    (manifest_file_path,) = (
        tmp_path / ".artifact/performance/reports"
    ).glob("*/manifest.json")
    decoded_report_payload = json.loads(
        manifest_file_path.read_text(encoding="utf8")
    )
    assert decoded_report_payload["failed_scenarios"] == ["storage.fits_import"]
    assert "unknown scale" in decoded_report_payload["scenarios"][0]["error"]


@pytest.mark.parametrize(
    "benchmark_mode_name",
    ["benchmark", "profile", "trace"],
)
def test_fits_report_runs_public_modes(tmp_path, benchmark_mode_name):
    """Exercise the public runner on three small synthetic images."""
    from tests.performance.support import media

    original_function_references = (
        media.build_import_preview,
        media.commit_import_plan,
        media.read_import_receipt,
    )
    parsed_cli_arguments = performance_cli_module.build_performance_argument_parser().parse_args(
        [
            "run",
            "storage.fits_import",
            "--scale",
            "smoke",
            "--runs",
            "1",
            "--mode",
            benchmark_mode_name,
            "--warmup",
            "0",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert parsed_cli_arguments.handler(parsed_cli_arguments) == 0
    assert original_function_references == (
        media.build_import_preview,
        media.commit_import_plan,
        media.read_import_receipt,
    )
    decoded_report_payload = json.loads(
        (tmp_path / f"storage.fits_import.{benchmark_mode_name}.json").read_text(
            encoding="utf8"
        )
    )
    assert decoded_report_payload["validation"]["passed"] and decoded_report_payload["rows"]
    if benchmark_mode_name != "benchmark":
        for measurement_row_payload in decoded_report_payload["rows"]:
            profiled_function_records = measurement_row_payload["profile"]["functions"]
            for workflow_step_name in ("preview", "commit", "receipt"):
                assert profiled_function_records[f"workflow.import.{workflow_step_name}"]["calls"] >= 1
    if benchmark_mode_name == "trace":
        assert decoded_report_payload["trace_files"] and all(
            (tmp_path / trace_relative_path).is_file()
            for trace_relative_path in decoded_report_payload["trace_files"]
        )
    with pytest.raises(SystemExit, match="fresh"):
        parsed_cli_arguments.handler(parsed_cli_arguments)
