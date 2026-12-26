"""Dry install only, without any ComfyUI execution."""

import ast
import json
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock

import numpy
import pytest
import zarr
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tune_probes import install_tune_probes

performance_test_directory_path = Path(__file__).resolve().parent


def test_image_probe_matches_current_callable_names_and_worker(tmp_path):
    """Check trace selectors and startup stamps on an isolated worker copy."""
    import image_atoms

    assert {
        "run_native_image_operation", "run_siril_autostretch_exchange", "close_image_exchange_worker",
        "render_preview_pixels", "render_preview_panel", "render_published_preview",
    } <= image_atoms.HOST_TRACED_FUNCTION_NAMES
    assert "run_worker_request" in image_atoms.SDK_TRACED_FUNCTION_NAMES
    measurement_directory_path = tmp_path / "image-atom-test"
    plugin_directory_path = measurement_directory_path / "custom_nodes" / "test-extension"
    worker_relative_path = Path("src/astrophoto_software/siril/adapter/image_worker.py")
    original_worker_path = performance_test_directory_path.parents[4] / worker_relative_path
    copied_worker_path = plugin_directory_path / worker_relative_path
    copied_worker_path.parent.mkdir(parents=True)
    shutil.copy(original_worker_path, copied_worker_path)
    with pytest.raises(ValueError):
        image_atoms.install_worker_probe(plugin_directory_path, tmp_path / "image-another-test")
    assert copied_worker_path.read_bytes() == original_worker_path.read_bytes()
    image_atoms.install_worker_probe(plugin_directory_path, measurement_directory_path)
    instrumented_worker_source = copied_worker_path.read_text(encoding="utf8")
    compile(instrumented_worker_source, str(copied_worker_path), "exec")
    assert instrumented_worker_source.count("_stamps.append(") == 5
    assert instrumented_worker_source.index("connected_siril_interface.connect()") < instrumented_worker_source.index("boot.json")
    assert instrumented_worker_source.index("boot.json") < instrumented_worker_source.index("authenticated_worker_pipe.send_bytes")
    with pytest.raises(ValueError):
        image_atoms.install_worker_probe(plugin_directory_path, measurement_directory_path)
    assert copied_worker_path.read_text(encoding="utf8") == instrumented_worker_source


def test_image_trace_preserves_both_report_layouts():
    """Match trace labels to real host functions and verify the two sample layouts."""
    import image_atoms

    from astrophoto.api.routes.media import build_import_routes
    from astrophoto.services.nodes.preview.display import render_preview_pixels
    from astrophoto.services.nodes.preview.observation import render_published_preview
    from astrophoto_software.siril.adapter.image_bridge import SirilImageExchangeAdapter

    assert image_atoms.resolve_trace_label(render_preview_pixels.__qualname__) == "render_pixels"
    assert image_atoms.resolve_trace_label(render_published_preview.__qualname__) == "observe"
    assert image_atoms.resolve_trace_label(build_import_routes.__qualname__ + ".<locals>.save_uploaded_media") == "import_routes.<locals>.upload"
    assert SirilImageExchangeAdapter.run_siril_autostretch_exchange.__qualname__ == image_atoms.IMAGE_BRIDGE_QUALIFIED_NAME
    frame_local_variables = {
        "execution_node_identifier": "7",
        "output_image_tensor": numpy.arange(15, dtype=numpy.float32).reshape(1, 3, 5, 1),
    }
    assert image_atoms.read_image_trace_metadata("run_native_image_operation", frame_local_variables, is_line_trace=True) == [
        "7", [1, 3, 5, 1], "float32", 7.0,
    ]
    assert image_atoms.read_image_trace_metadata("run_native_image_operation", frame_local_variables, is_line_trace=False) == [
        "7", "float32", [1, 3, 5, 1], [0, 4, 10, 14, 7],
    ]
    bridge_adapter_mock = MagicMock(execution_trace_events={"seq": 5})
    assert image_atoms.read_image_trace_metadata(
        image_atoms.IMAGE_BRIDGE_QUALIFIED_NAME, {"self": bridge_adapter_mock}, is_line_trace=True
    ) == {"seq": 5}


def test_image_difference_counts_samples_across_row_blocks():
    """Check per-channel subtraction across a block boundary without unsigned wraparound."""
    from architecture_flow import compare_pixel_arrays

    reference_image_pixels = numpy.zeros((1, 65, 2, 3), dtype=numpy.uint8)
    candidate_image_pixels = reference_image_pixels.copy()
    reference_image_pixels[0, 0, 0, :2] = [3, 230]
    candidate_image_pixels[0, 64, 1, 0] = 8
    assert compare_pixel_arrays(candidate_image_pixels, reference_image_pixels) == [3, 230.0]
    with pytest.raises(ValueError):
        compare_pixel_arrays(candidate_image_pixels, reference_image_pixels[:, :-1])
    with pytest.raises(ValueError):
        compare_pixel_arrays(candidate_image_pixels, reference_image_pixels.astype(numpy.float32))


@pytest.mark.parametrize("is_agent_case", [False, True])
def test_offline_report_tracks_each_completed_preview_once(tmp_path, monkeypatch, is_agent_case):
    """Reconstruct both report modes using recorded times, a tiny Zarr array and a mock catalog."""
    import image_atom_report

    case_workspace_path = tmp_path / "image-example"
    library_directory_path = case_workspace_path / "custom_nodes" / image_atom_report.REPOSITORY_ROOT_PATH.name / ".artifact/image-demo/.astrophoto"
    library_directory_path.mkdir(parents=True)
    source_image_path = tmp_path / "source.fit"
    source_pixel_values = numpy.arange(15, dtype=numpy.float32).reshape(3, 5)
    fits.writeto(source_image_path, source_pixel_values)
    image_store_path = library_directory_path / "matrix.zarr"
    zarr.create_array(store=image_store_path, data=source_pixel_values[..., None], zarr_format=3)
    matrix_size_bytes = sum(image_part_path.stat().st_size for image_part_path in image_store_path.rglob("*") if image_part_path.is_file())
    database_connection_mock = MagicMock()
    query_result_mock = database_connection_mock.return_value.__enter__.return_value.execute.return_value
    query_result_mock.fetchone.return_value = (1,)
    query_result_mock.fetchall.return_value = [("zarr", matrix_size_bytes, 0, "float32")]
    monkeypatch.setattr(image_atom_report, "open_postgres_connection", database_connection_mock)
    monkeypatch.setattr(image_atom_report, "PERFORMANCE_ARTIFACT_ROOT_PATH", tmp_path)
    monkeypatch.setattr(image_atom_report, "ORIGINAL_IMAGE_FILE_PATH", source_image_path)
    monkeypatch.setattr(image_atom_report, "EXPECTED_MATRIX_SHAPE", (1, 3, 5, 1))
    for report_collection_name in ("measured_sample_rows", "measured_timeline_rows", "measured_case_rows", "measured_resource_rows"):
        monkeypatch.setattr(image_atom_report, report_collection_name, [])
    (case_workspace_path / "closed.json").write_text("[1,0]")
    (case_workspace_path / "resources.jsonl").write_text('[0,"ready",42]\n')
    (case_workspace_path / "events.jsonl").write_text('[112000000,"gc","start",2]\n[114000000,"gc","stop",2]\n')
    browser_request_records = [
        dict(path="/asset-uploads/1", start=4, headers=5, status=201),
        dict(path="/asset-imports/preview", start=6, headers=7, status=200),
        dict(path="/asset-imports", start=12, headers=13, status=200),
        dict(path="/assets", start=14, headers=15, status=200),
    ]
    browser_timing_record = dict(
        clicks=[[3, "Check files"], [8, "Enter details"], [11, "Import images (1)"], [17, "Images"]],
        frames=[], calls=browser_request_records, tasks=[], graphs=[],
    )
    browser_steps_record = dict(selection=1, selected=2, details=9, confirm=10, count=16, listed=18)
    agent_call_records = [dict(name="list_canvas", start=0, received=1)]
    trial_call_ranges = []
    for trial_index_value, center_sample_value in enumerate((80, 91, 97, 102, 113)):
        trial_start_ms = 100 * (trial_index_value + 1)
        browser_request_records.extend((
            dict(path="/api/prompt", start=trial_start_ms + 8, headers=trial_start_ms + 9, status=200),
            dict(path="/api/history/1", start=trial_start_ms + 11, headers=trial_start_ms + 15),
        ))
        if is_agent_case:
            first_call_index = len(agent_call_records)
            trial_start_ns = trial_start_ms * 1_000_000
            agent_call_records.append(dict(name="refresh_preview", start=trial_start_ns, received=trial_start_ns + 1_000_000))
            if trial_index_value:
                agent_call_records.append(dict(
                    name="get_preview", start=trial_start_ns + 2_000_000, received=trial_start_ns + 3_000_000,
                    generation=trial_index_value, center=0,
                ))
            agent_call_records.append(dict(
                name="get_preview", start=trial_start_ns + 16_000_000, received=trial_start_ns + 17_000_000,
                baseStart=trial_start_ns + 18_000_000, decoded=trial_start_ns + 19_000_000, end=trial_start_ns + 20_000_000,
                generation=trial_index_value + 1, center=center_sample_value, size=812,
            ))
            trial_call_ranges.append([0.25, first_call_index, len(agent_call_records), trial_index_value + 1])
        else:
            if trial_index_value:
                browser_steps_record[f"p{trial_index_value - 1}"] = trial_start_ms
            else:
                browser_steps_record.update(drag=100, dropped=101, linked=102, trigger=103, link=[0, 1, 2], centervalue=115)
            browser_request_records.append(dict(
                path="/nodes/render", start=trial_start_ms + 16, headers=trial_start_ms + 17, end=trial_start_ms + 18,
                format="uint8", status=200, bytes=33313216,
            ))
            browser_timing_record["frames"].append(dict(
                start=trial_start_ms + 19, made=trial_start_ms + 20, width=6652, height=5008,
                strips=[[trial_start_ms + 21 + strip_row_index, trial_start_ms + 22 + strip_row_index] for strip_row_index in range(20)],
                drawn=trial_start_ms + 42, raf=trial_start_ms + 43, end=trial_start_ms + 44,
            ))
    if is_agent_case:
        (case_workspace_path / "agent.json").write_text(json.dumps(dict(
            start=0, ready=1, discovered=2, trials=trial_call_ranges, calls=agent_call_records,
        )))
    (case_workspace_path / "browser.json").write_text(json.dumps(dict(
        steps=browser_steps_record, timing=browser_timing_record, errors=[], version="test",
    )))
    image_atom_report.collect_case_measurements("example", source_pixel_values)
    sample_report_rows = image_atom_report.measured_sample_rows
    assert [sample_report_row[-1] for sample_report_row in sample_report_rows if sample_report_row[4] == "total"] == [
        17, *([20 if is_agent_case else 44] * 5)
    ]
    assert [sample_report_row[-1] for sample_report_row in sample_report_rows if sample_report_row[5] == "history and gc"] == [
        2, 0, 0, 0, 0,
    ]
    if is_agent_case:
        assert [sample_report_row[-1] for sample_report_row in sample_report_rows if sample_report_row[5] == "poll sleep and overhead"] == [
            15, 14, 14, 14, 14,
        ]


def test_offline_tuning_and_architecture_share_browser_window(tmp_path, monkeypatch):
    """Check the two report formats against a tiny saved trace without launching an experiment."""
    import architecture_flow
    import tune_flow
    from perf_tree import read, save

    experiment_root_path = tmp_path / "rgb-arch"
    workspace_directory_path = tmp_path / "image-recording"
    library_directory_path = workspace_directory_path / "custom_nodes" / tune_flow.repository_root_path.name / ".artifact/image-demo/.astrophoto"
    library_directory_path.mkdir(parents=True)
    source_image_pixels = numpy.zeros((1, 3, 5, 3), dtype=numpy.float32)
    output_image_pixels = numpy.full_like(source_image_pixels, 0.5)
    source_image_path = tmp_path / "source.fit"
    fits.writeto(source_image_path, source_image_pixels[0].transpose(2, 0, 1))
    zarr.create_array(
        store=library_directory_path / "matrix.zarr", data=source_image_pixels[0], zarr_format=3, config={"write_empty_chunks": True}
    )
    numpy.save(workspace_directory_path / "output.npy", output_image_pixels)
    (workspace_directory_path / "pixels.bin").write_bytes(bytes([128]) * 45)
    (workspace_directory_path / "last.png").touch()
    database_connection_mock = MagicMock()
    cursor_result_mock = database_connection_mock.return_value.__enter__.return_value.execute.return_value
    cursor_result_mock.fetchone.return_value = (1,)
    cursor_result_mock.fetchall.return_value = [("completed",)]
    for offline_report_module in (tune_flow, architecture_flow):
        monkeypatch.setattr(offline_report_module, "TUNING_SOURCE_IMAGE_PATH", source_image_path)
        monkeypatch.setattr(offline_report_module, "TUNING_IMAGE_TENSOR_DIMENSIONS", [1, 3, 5, 3])
        monkeypatch.setattr(offline_report_module, "open_postgres_connection", database_connection_mock)
    monkeypatch.setattr(architecture_flow, "ARCHITECTURE_BASELINE_DIRECTORY", experiment_root_path)
    architecture_run_path = experiment_root_path / "A"
    tuning_epoch_path = experiment_root_path / "epoch-000"
    for run_directory_path in (architecture_run_path, tuning_epoch_path):
        run_directory_path.mkdir(parents=True)
        save(run_directory_path / "work.json", workspace_directory_path.name)
    save(experiment_root_path / "state.json", {})
    save(experiment_root_path / "contract.json", tune_flow.build_tuning_contract())
    save(architecture_run_path / "contract.json", tune_flow.build_tuning_contract())
    save(workspace_directory_path / "peers.json", [2, 3])
    save(
        workspace_directory_path / "bridge.json",
        [0, [[dict(pid=2, worker=[3], seq=1), 0.25], [dict(pid=2, worker=[3], seq=2, start=21_000_000, end=25_000_000), 0.29]]],
    )
    browser_timing_record = dict(
        previous=0.25,
        edit=10.5,
        frames=[dict(end=9), dict(height=3, width=5, start=42, made=43, drawn=44, strips=[[43, 44]], end=50.5)],
        calls=[
            dict(path="/prompt", start=9),
            dict(path="/prompt", start=20, status=200),
            dict(path="nodes/render", start=30, headers=33, read=35, end=40, bytes=45, format="uint8", status=200),
            dict(path="nodes/render", start=51),
        ],
    )
    save(workspace_directory_path / "browser.json", dict(timing=browser_timing_record, errors=[], steps=dict(trigger=1, centervalue=0.5), version="test"))
    save(workspace_directory_path / "panels.json", [[31_000_000, 32_000_000, 32_500_000]])
    save(workspace_directory_path / "packing.json", [32_250_000])
    save(workspace_directory_path / "layout.json", [[31_500_000]])
    (architecture_run_path / "resources.jsonl").write_text(
        "".join(
            json.dumps(dict(pid=sampled_process_id, role=process_role_name, ns=sample_time_ns, rss=1, cpu_ms=0, read=0, write=0)) + "\n"
            for sampled_process_id, process_role_name in enumerate(("host", "siril", "worker", "renderer"), 1)
            for sample_time_ns in (10_000_000, 50_500_000)
        ),
        encoding="utf8",
    )
    architecture_flow.report_architecture_variant("A")
    tune_flow.recover_tuning_scenario(tuning_epoch_path, ["compute", "paint", "render", "render.server", "render.server.panel"])
    architecture_report_record = read(architecture_run_path / "report.json")
    tuning_epoch_record = read(tuning_epoch_path / "epoch.json")
    assert architecture_report_record["wall"] == tuning_epoch_record["wall_ms"] == 40
    assert architecture_report_record["requests"] == tuning_epoch_record["requests"] == 2
    assert architecture_report_record["bridge"] == 4
    assert (tuning_epoch_record["begin"], tuning_epoch_record["end"]) == (10_500_000, 50_500_000)
    assert architecture_report_record["display_diff"] == [0, 0]
    assert read(tuning_epoch_path / "validation.json")["database"] is True
    tuning_events_by_identifier = {
        tuning_timeline_event["id"]: tuning_timeline_event
        for tuning_timeline_event in map(json.loads, (tuning_epoch_path / "events.jsonl").read_text(encoding="utf8").splitlines())
    }
    assert tuning_events_by_identifier["paint.put"]["start"] == 43_000_000
    assert tuning_events_by_identifier["render.server.panel.map"]["end"] == 32_000_000
    assert tuning_events_by_identifier["render.server.pack"]["start"] == 32_250_000


def test_live_probe_keeps_native_exchange(tmp_path, monkeypatch):
    """Install the live probe and verify native exchange calls remain intact."""
    selected_architecture_variant = "EX-ref"
    for source_relative_path in (
        "astrophoto_software/siril/adapter/image_bridge.py",
        "astrophoto_software/siril/adapter/image_worker.py",
        "astrophoto/host/nodes/image.py",
        "astrophoto/services/nodes/preview/display.py",
        "astrophoto/services/nodes/preview/stretch.py",
    ):
        copied_source_path = tmp_path / "src" / source_relative_path
        copied_source_path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(
            performance_test_directory_path.parents[4] / "src" / source_relative_path,
            copied_source_path,
        )
    tuning_plan_path = tmp_path / "plan.json"
    tuning_plan_path.write_text(
        json.dumps(
            dict(
                architecture=selected_architecture_variant,
                expanded=[
                    "compute",
                    "compute.after",
                    "render",
                    "render.server",
                    "render.server.panel",
                ],
            )
        )
    )
    monkeypatch.setenv("ASTROPHOTO_TUNE_PLAN", str(tuning_plan_path))
    install_tune_probes(tmp_path, tmp_path)
    instrumented_panel_path = tmp_path / "src/astrophoto/services/nodes/preview/stretch.py"
    instrumented_panel_source = instrumented_panel_path.read_text(encoding="utf8")
    panel_timing_lines = [
        source_line_index
        for source_line_index, source_line_text in enumerate(instrumented_panel_source.splitlines(), 1)
        if "tune_probes.parallel_timing_records.append(" in source_line_text
    ]
    pool_start_line, dispatch_start_line, dispatch_end_line, pool_end_line = panel_timing_lines
    (executor_context_node,) = [
        panel_syntax_node
        for panel_syntax_node in ast.walk(ast.parse(instrumented_panel_source))
        if isinstance(panel_syntax_node, ast.With) and "ThreadPoolExecutor" in ast.unparse(panel_syntax_node.items[0].context_expr)
    ]
    assert pool_start_line < executor_context_node.lineno < dispatch_start_line
    assert dispatch_start_line == executor_context_node.body[0].lineno < dispatch_end_line
    assert dispatch_end_line == executor_context_node.end_lineno < pool_end_line
    assert "display_sample_scale.sample_zero_offset" in instrumented_panel_source
    copied_adapter_directory = tmp_path / "src/astrophoto_software/siril/adapter"
    instrumented_bridge_source = (copied_adapter_directory / "image_bridge.py").read_text(encoding="utf8")
    assert "capture_bridge_result(self.execution_trace_events, target_background_value, mapped_result_pixels)" in instrumented_bridge_source
    assert "[self.siril_pipe_session._child_siril_process.pid, self.worker_process_identity[0]]" in instrumented_bridge_source
    copied_worker_path = copied_adapter_directory / "image_worker.py"
    worker_command_calls = [
        call_expression_node
        for call_expression_node in ast.walk(ast.parse(copied_worker_path.read_bytes()))
        if isinstance(call_expression_node, ast.Call)
        and isinstance(call_expression_node.func, ast.Attribute)
        and call_expression_node.func.attr == "cmd"
    ]
    worker_command_calls.sort(key=lambda call_expression_node: call_expression_node.lineno)
    assert [ast.literal_eval(command_call_node.args[0]) for command_call_node in worker_command_calls] == [
        "load",
        "autostretch",
        "savetif32",
    ]
    assert ast.literal_eval(worker_command_calls[0].args[1]) == "input.xisf"
    assert (
        copied_worker_path.read_bytes()
        == (performance_test_directory_path.parents[4] / "src/astrophoto_software/siril/adapter/image_worker.py").read_bytes()
    )
