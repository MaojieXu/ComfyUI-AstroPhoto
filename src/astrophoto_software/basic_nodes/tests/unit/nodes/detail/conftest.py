"""Execution helper for detail filter tests."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext


@pytest.fixture
def run_detail():
    def run(module, pixels, *, header=None, scale_x=1.0, scale_y=1.0, **overrides):
        saved = {}
        image = np.asarray(pixels, dtype=np.float32)

        class Env:
            def load(self, source):
                return image, {} if header is None else header

            def save(self, result, saved_header, destination):
                saved["pixels"] = result

        values = {parameter: overrides.get(parameter.id, parameter.default) for parameter in module.NODE.parameters}
        values[module.IMAGE] = Path("input.fits")
        context = NodeContext(
            values=values,
            paths={module.RESULT: (Path("result.fits"),)},
            env=Env(),
            compute_factor=1,
            checkpoint=lambda: None,
            geometry={module.IMAGE: SimpleNamespace(scale_x=scale_x, scale_y=scale_y)},
        )
        module.execute(context)
        return saved["pixels"]

    return run
