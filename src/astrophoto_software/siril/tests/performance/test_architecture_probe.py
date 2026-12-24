"""Dry install only, without any ComfyUI execution."""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tune_probes import install

here = Path(__file__).resolve().parent


def test_live_probe_keeps_native_exchange(tmp_path, monkeypatch):
    key = "EX-ref"
    for name in (
        "astrophoto_software/siril/adapter/image_bridge.py",
        "astrophoto_software/siril/adapter/image_worker.py",
        "astrophoto/host/nodes/image.py",
        "astrophoto/services/nodes/preview/display.py",
        "astrophoto/services/nodes/preview/stretch.py",
    ):
        dest = tmp_path / "src" / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(here.parents[4] / "src" / name, dest)
    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps(dict(architecture=key, expanded=["compute", "compute.after", "render", "render.server", "render.server.panel"]))
    )
    monkeypatch.setenv("ASTROPHOTO_TUNE_PLAN", str(plan))
    install(tmp_path, tmp_path)
    worker = (tmp_path / "src/astrophoto_software/siril/adapter/image_worker.py").read_text(encoding="utf8")
    assert 'siril.cmd("load", "input.xisf")' in worker
    assert 'siril.cmd("savetif32"' in worker
    assert 'siril.cmd("autostretch"' in worker
    assert (tmp_path / "src/astrophoto_software/siril/adapter/image_worker.py").read_bytes() == (
        here.parents[4] / "src/astrophoto_software/siril/adapter/image_worker.py"
    ).read_bytes()
