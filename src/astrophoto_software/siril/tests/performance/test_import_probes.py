"""Verify the selected boundaries before starting an isolated host."""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_probes import install

here = Path(__file__).resolve().parent
root = here.parents[4]


def test_trace_rejects_development_root(tmp_path, monkeypatch):
    """Reject a misplaced workspace before creating a host or touching library data."""
    import trace_host

    home = tmp_path / ".artifact/dev-home"
    monkeypatch.setattr(trace_host, "root", tmp_path)
    monkeypatch.setattr(sys, "argv", ["trace_host.py", str(home)])

    with pytest.raises(ValueError, match="performance directory"):
        trace_host.main()
    assert not home.exists()


def test_install(tmp_path, monkeypatch):
    shutil.copytree(root / "src/astrophoto", tmp_path / "src/astrophoto", ignore=shutil.ignore_patterns("__pycache__"))
    plan = tmp_path / "plan.json"
    (tmp_path / "js").mkdir()
    shutil.copy(root / "js/main.js", tmp_path / "js")
    plan.write_text(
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
    monkeypatch.setenv("IMPORT_PLAN", str(plan))
    install(tmp_path, tmp_path)
    route = (tmp_path / "src/astrophoto/api/routes/media.py").read_text(encoding="utf8")
    assert "async for upload_chunk_bytes in _perf_chunks(" in route
    assert route.index("'upload.stream'") < route.index("'upload.stream.dispatch'")


@pytest.mark.skipif(not os.getenv("ASTROPHOTO_IMPORT_REPLAY"), reason="Requires local diagnostic traces")
def test_historical_evidence(tmp_path, monkeypatch):
    """Replay recorded import traces under an isolated performance root."""
    import import_flow as flow
    from perf_compare import compare
    from perf_tree import cli, read

    data = Path(os.environ["ASTROPHOTO_IMPORT_REPLAY"])
    dest = tmp_path / ".artifact/performance"
    for name in ("fits-local-1222", "fits-local-drill", "fits-direct-p1-measured", "image-fits-local-1222-epoch-000"):
        folder = dest / name
        folder.mkdir(parents=True)
        for item in (data / name).glob("*.json"):
            shutil.copy(item, folder)
        for epoch in (data / name).glob("epoch-*"):
            (folder / epoch.name).mkdir()
            for item in epoch.glob("*.json*"):
                shutil.copy(item, folder / epoch.name)
    monkeypatch.setattr(flow, "name", "fits-direct")
    monkeypatch.setattr(flow, "direct", True)
    monkeypatch.setattr(flow, "contract", lambda: read(dest / "fits-local-1222/contract.json"))
    monkeypatch.setattr(sys, "argv", ["test", "extend", "--experiment", "new", "--from", "fits-local-1222"])
    cli(tmp_path, flow)
    queue = read(dest / "new/epoch-000/next.json")
    assert queue["targets"] == ["background", "form"]
    assert (queue["candidates"], queue["n"], queue["k"]) == (6, 6, 2)
    assert [r["score"] for r in queue["ranking"][:2]] == [215.9, 31.6]
    report = compare(dest / "fits-local-drill/epoch-003", dest / "fits-direct-p1-measured/epoch-000")
    assert report["metrics"]["remaining_ms"]["delta"] == -27
    assert report["metrics"]["wall_ms"]["after"] == 417.3
    assert "limitations" in report
    monkeypatch.setattr(sys, "argv", ["test", "extend", "--experiment", "deep", "--from", "fits-local-drill", "--epoch", "3"])
    cli(tmp_path, flow)
    state = read(dest / "deep/state.json")
    assert state["completed_expansions"] == 3 and state["budget"] == 6
    assert len(state["targets"]) == 9


@pytest.mark.parametrize("direct", [True, False])
def test_waits_removed_before_selection(tmp_path, monkeypatch, direct):
    import import_flow as flow
    from perf_tree import aggregate, read, save, select

    monkeypatch.setattr(flow, "direct", direct)
    monkeypatch.setattr(flow, "source", tmp_path / "project.json")
    save(flow.source, [])
    browser = dict(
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
        clicks=[dict(text=t, at=v) for t, v in [("Check files", 2), ("Enter details", 100), ("Import images (1)", 140)]],
        calls=[dict(path="/asset-imports/preview", start=6, end=10), dict(path="/asset-imports", start=141, end=145)],
    )
    if not direct:
        browser["calls"].append(dict(path="/asset-uploads/file", start=3, end=5))
    expanded = ["details", "row", "form"]
    flow.timeline(tmp_path, tmp_path, browser, expanded)
    meta = read(tmp_path / "epoch.json")
    assert meta["wall_ms"] == 200 and meta["remaining_ms"] == 62
    rows = aggregate([json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()], expanded)
    queue = select(rows, "latency", 0.3)
    assert queue["targets"][:2] == ["background", "form.render"]
    assert queue["excluded"]["enter_wait"] == "automation"
    assert queue["excluded"]["row.scan"] == "observer"
    del browser["marks"]["rowScan"]
    with pytest.raises(ValueError, match="DOM scan"):
        flow.timeline(tmp_path, tmp_path, browser, expanded)
