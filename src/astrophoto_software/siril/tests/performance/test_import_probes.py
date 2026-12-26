"""Verify the selected boundaries before starting an isolated host."""

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_probes import install_import_probes

performance_test_directory_path = Path(__file__).resolve().parent
repository_root_path = performance_test_directory_path.parents[4]


def test_trace_host_rejects_development_workspace_path(tmp_path, monkeypatch):
    """Reject a misplaced workspace before creating a host or touching library data."""
    import trace_host

    development_home_path = tmp_path / ".artifact/dev-home"
    monkeypatch.setattr(trace_host, "repository_root_path", tmp_path)
    monkeypatch.setattr(sys, "argv", ["trace_host.py", str(development_home_path)])

    with pytest.raises(ValueError, match="performance directory"):
        trace_host.run_trace_host()
    assert not development_home_path.exists()


def test_install_import_probes_instruments_upload_stream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Instrument the disposable source tree for upload stream boundaries."""
    shutil.copytree(
        repository_root_path / "src/astrophoto",
        tmp_path / "src/astrophoto",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    plan_file_path = tmp_path / "plan.json"
    (tmp_path / "js").mkdir()
    shutil.copy(repository_root_path / "js/main.js", tmp_path / "js")
    plan_file_path.write_text(
        json.dumps(
            {
                "expanded": [
                    "background",
                    "row",
                    "upload",
                    "background.batch",
                    "upload.stream",
                    "details",
                    "background.batch.stage",
                    "upload.stream.dispatch",
                    "form",
                    "form.render",
                    "form.render.fields",
                    "background.batch.mkdir",
                    "background.batch.preparing",
                    "background.batch.register",
                    "submit",
                    "background.complete",
                    "upload.finish",
                    "preview",
                ]
            }
        )
    )
    monkeypatch.setenv("ASTROPHOTO_IMPORT_PLAN", str(plan_file_path))
    install_import_probes(tmp_path, tmp_path)
    media_route_source_text = (
        tmp_path / "src/astrophoto/api/routes/media.py"
    ).read_text(encoding="utf8")
    assert "async for upload_chunk_bytes in _perf_chunks(" in media_route_source_text
    assert media_route_source_text.count("partial(_perf_worker, upload_file_writer, upload_chunk_bytes)") == 1
    assert media_route_source_text.index("'upload.stream'") < media_route_source_text.index(
        "'upload.stream.dispatch'"
    )
    commit_source_text = (tmp_path / "src/astrophoto/services/media/imports/commit.py").read_text(encoding="utf8")
    assert commit_source_text.count("with _perf_span('background.batch',") == 1
    assert commit_source_text.count("with _perf_span('background.complete',") == 1
    paths_source_text = (tmp_path / "src/astrophoto/storage/media/paths.py").read_text(encoding="utf8")
    creation_method_source = paths_source_text.split("def ensure_media_directory(", 1)[1].split("\n    def ", 1)[0]
    assert paths_source_text.count("with _perf_span('background.batch.mkdir.validate',") == 1
    assert "with _perf_span('background.batch.mkdir.validate'," in creation_method_source


@pytest.mark.parametrize("is_direct_import_mode", [True, False])
def test_import_timeline_omits_removed_waits_before_selection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    is_direct_import_mode: bool,
) -> None:
    """Build timeline evidence with and without the browser upload boundary."""
    import import_flow as import_flow_scenario_module
    from perf_tree import aggregate, read, save, select

    monkeypatch.setattr(
        import_flow_scenario_module,
        "IS_DIRECT_IMPORT_MODE_ENABLED",
        is_direct_import_mode,
    )
    source_project_file_path = tmp_path / "project.json"
    monkeypatch.setattr(
        import_flow_scenario_module,
        "IMPORT_SOURCE_IMAGE_PATH",
        source_project_file_path,
    )
    save(source_project_file_path, [])
    browser_trace_record = dict(
        timeOrigin=0,
        marks=dict(
            selection=0,
            selected=1,
            confirm_ready_observed=130,
            count_observed=180,
            expand_click=190,
            row_observed=200,
            detailsScan=11,
            rowScan=191,
        ),
        readiness=dict(details=12, confirm=120, count=170, row=192),
        clicks=[
            dict(text=visible_click_label, at=click_timestamp_ms)
            for visible_click_label, click_timestamp_ms in [
                ("Check files", 2),
                ("Enter details", 100),
                ("Import images (1)", 140),
            ]
        ],
        calls=[dict(path="/asset-imports/preview", start=6, end=10), dict(path="/asset-imports", start=141, end=145)],
    )
    if not is_direct_import_mode:
        browser_trace_record["calls"].append(
            dict(path="/asset-uploads/file", start=3, end=5)
        )
    expanded_boundary_names = ["details", "row", "form"]
    import_flow_scenario_module.build_import_timeline(
        tmp_path,
        tmp_path,
        browser_trace_record,
        expanded_boundary_names,
    )
    epoch_metadata_record = read(tmp_path / "epoch.json")
    assert (
        epoch_metadata_record["wall_ms"] == 200
        and epoch_metadata_record["remaining_ms"] == 62
    )
    recorded_timeline_events = [
        json.loads(json_line_text)
        for json_line_text in (tmp_path / "events.jsonl")
        .read_text()
        .splitlines()
    ]
    aggregated_latency_rows = aggregate(
        recorded_timeline_events,
        expanded_boundary_names,
    )
    selected_expansion_queue = select(aggregated_latency_rows, "latency", 0.3)
    assert selected_expansion_queue["targets"][:2] == ["background", "form.render"]
    assert selected_expansion_queue["excluded"]["enter_wait"] == "automation"
    assert selected_expansion_queue["excluded"]["row.scan"] == "observer"
    del browser_trace_record["marks"]["rowScan"]
    with pytest.raises(ValueError, match="DOM scan"):
        import_flow_scenario_module.build_import_timeline(
            tmp_path,
            tmp_path,
            browser_trace_record,
            expanded_boundary_names,
        )
