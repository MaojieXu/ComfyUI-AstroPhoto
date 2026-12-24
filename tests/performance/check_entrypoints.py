"""Opt-in checks for performance entry points without a host or browser."""

import json
from pathlib import Path

import pytest
from tests.performance import __main__ as cli


def test_module_entries(capsys):
    """Each module advertises unique IDs and real source locations."""
    seen = set()
    for path in Path(__file__).parent.glob("*/*.py"):
        if "SCENARIOS =" not in path.read_text(encoding="utf8"):
            continue
        module = f"{path.parent.name}.{path.stem}"
        args = cli.build_parser().parse_args(["list", module, "--json"])
        assert args.handler(args) == 0
        for case in json.loads(capsys.readouterr().out):
            assert case["id"] not in seen
            assert (cli.ROOT / case["entry"]).is_file()
            seen.add(case["id"])
    assert {"storage.fits_import", "mcp.management", "frontend.asset_library"} <= seen


def test_scoped_selection():
    """Reject unmatched scenarios rather than running the entire module."""
    args = cli.build_parser().parse_args(["list", "database.business", "--scenario", "database.transactions"])
    assert [case.id for case in cli._select_scenarios(args)] == ["database.transactions"]
    args.scenario = "storage.fits_import"
    with pytest.raises(SystemExit, match="Missing"):
        cli._select_scenarios(args)


def test_video_instrumentation():
    """Enter and release all production hooks without invoking a decoder."""
    from tests.performance.storage.ser_import import VideoImportProfile

    with VideoImportProfile().activate_import_probes():
        pass


def test_unknown_scale(tmp_path, monkeypatch):
    """Record rejected workloads under the default report tree without running a scenario."""
    monkeypatch.setattr(cli, "REPORT_ROOT", tmp_path / cli.REPORT_ROOT.relative_to(cli.ROOT))
    args = cli.build_parser().parse_args(["run", "storage.fits_import", "--scale", "unknown"])
    assert args.handler(args) == 1
    (manifest,) = (tmp_path / ".artifact/performance/reports").glob("*/manifest.json")
    report = json.loads(manifest.read_text(encoding="utf8"))
    assert report["failed_scenarios"] == ["storage.fits_import"]
    assert "unknown scale" in report["scenarios"][0]["error"]


@pytest.mark.parametrize("mode", ["benchmark", "profile", "trace"])
def test_fits_report(tmp_path, mode):
    """Exercise the public runner on three small synthetic images."""
    from tests.performance.support import media

    originals = media.preview, media.commit, media.import_receipt
    args = cli.build_parser().parse_args(
        [
            "run",
            "storage.fits_import",
            "--scale",
            "smoke",
            "--runs",
            "1",
            "--mode",
            mode,
            "--warmup",
            "0",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert args.handler(args) == 0
    assert originals == (media.preview, media.commit, media.import_receipt)
    report = json.loads((tmp_path / f"storage.fits_import.{mode}.json").read_text(encoding="utf8"))
    assert report["validation"]["passed"] and report["rows"]
    if mode != "benchmark":
        for row in report["rows"]:
            functions = row["profile"]["functions"]
            for step in ("preview", "commit", "receipt"):
                assert functions[f"workflow.import.{step}"]["calls"] >= 1
    if mode == "trace":
        assert report["trace_files"] and all((tmp_path / name).is_file() for name in report["trace_files"])
    with pytest.raises(SystemExit, match="fresh"):
        args.handler(args)
