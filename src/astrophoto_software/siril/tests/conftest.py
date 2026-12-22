"""Full-resolution inputs for independent Siril nodes."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import Geometry, Input, NodeContext, NodeDefinition, Parameter
from astrophoto_software.siril.driver import SirilDriver


@pytest.fixture
def run_node(tmp_path: Path) -> Callable[..., NodeContext]:
    source = tmp_path / "rgb.fits"
    width, height = 100, 80
    pixels = np.random.default_rng(42).random((3, height, width), dtype=np.float32)
    fits.writeto(source, pixels)

    def run(node: NodeDefinition, env: SirilDriver, **overrides: object) -> NodeContext:
        (image,) = node.inputs
        (result,) = node.outputs
        values: dict[Input[Any] | Parameter[Any], object] = {image: source}
        for parameter in node.parameters:
            values[parameter] = overrides.pop(parameter.id, parameter.default)
        assert not overrides, f"Unknown test parameters: {overrides}"
        size = (width, height)
        ctx = NodeContext(
            values=values,
            paths={result: (tmp_path / "result.fits",)},
            env=env,
            compute_factor=1,
            checkpoint=lambda: None,
            geometry={image: Geometry(size, size)},
        )
        assert node.backend is not None
        node.backend(ctx)
        return ctx

    return run
