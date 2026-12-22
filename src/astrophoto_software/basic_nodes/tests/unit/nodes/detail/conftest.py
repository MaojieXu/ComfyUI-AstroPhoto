"""Execution helper for detail filter tests."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext


@pytest.fixture
def run_detail():
    def run(module, pixels, *, header=None, **overrides):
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
            checkpoint=lambda: None,
        )
        module.execute(context)
        return saved["pixels"]

    return run
