from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import pixel_limits, pixel_thresholds, region_fill, replace_nonpositive


@pytest.mark.parametrize("module,invoke", [
    (region_fill, lambda runtime, source, scope: region_fill.fill_image(runtime, None, source, scope, "whole", 0, None, lambda: None)),
    (pixel_limits, lambda runtime, source, scope: pixel_limits.limit_image(runtime, None, source, scope, "clip", lambda: None)),
    (replace_nonpositive, lambda runtime, source, scope: replace_nonpositive.replace_pixels(runtime, None, source, scope, 1, lambda: None)),
    (pixel_thresholds, lambda runtime, source, scope: pixel_thresholds.threshold_image(runtime, None, source, scope, "lower", 0, 65535, lambda: None)),
])
def test_failed_run_preserves_last_result(tmp_path, monkeypatch, module, invoke):
    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((4, 4), dtype=np.float32))
    runtime = SimpleNamespace(root=tmp_path, node_results=NodeResultStore(tmp_path), closing=Event())
    scope = str(uuid4())
    old = runtime.node_results.for_scope(scope).output(runtime.node_results.for_scope(scope).root, "image_result", "result.fit")
    old.parent.mkdir(parents=True)
    old.write_bytes(b"previous result")
    monkeypatch.setattr(module.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(module, "script_target", lambda *_: (Path("siril"), lambda: None))
    def fail(*_args, **_kwargs):
        raise module.errors.StorageError("SIRIL_RUN_FAILED")
    monkeypatch.setattr(module, "run_script", fail)
    with pytest.raises(module.errors.StorageError):
        invoke(runtime, str(source), scope)
    assert old.read_bytes() == b"previous result"
