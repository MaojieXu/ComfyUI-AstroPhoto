"""Dry install only, without any ComfyUI execution."""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tune_probes import install_tune_probes

performance_test_directory_path = Path(__file__).resolve().parent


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
            performance_test_directory_path.parents[4]
            / "src"
            / source_relative_path,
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
    instrumented_worker_source = (
        tmp_path / "src/astrophoto_software/siril/adapter/image_worker.py"
    ).read_text(encoding="utf8")
    assert 'siril.cmd("load", "input.xisf")' in instrumented_worker_source
    assert 'siril.cmd("savetif32"' in instrumented_worker_source
    assert 'siril.cmd("autostretch"' in instrumented_worker_source
    assert (
        tmp_path / "src/astrophoto_software/siril/adapter/image_worker.py"
    ).read_bytes() == (
        performance_test_directory_path.parents[4]
        / "src/astrophoto_software/siril/adapter/image_worker.py"
    ).read_bytes()
