"""Check a representative user selection at the Siril operation boundary."""

from collections.abc import Sequence
from unittest.mock import Mock

import pytest

from astrophoto_software.siril.adapter.driver import SirilDriver
from astrophoto_software.siril.nodes.color import remove_green_noise
from astrophoto_software.siril.nodes.detail import gaussian_blur, unsharp_mask
from astrophoto_software.siril.nodes.geometry import pixel_binning
from astrophoto_software.siril.nodes.stretch import asinh_stretch, linear_stretch, midtone_transfer


@pytest.mark.parametrize(
    ("node", "values", "expected"),
    [
        (asinh_stretch.NODE, dict(stretch=25.0, offset=0.1, human=True, clipmode="clip"), "asinh -human 25.0 0.1 -clipmode=clip"),
        (linear_stretch.NODE, dict(blackpoint=0.125, saturation=True, clipmode="clip"), "linstretch -BP=0.125 -sat -clipmode=clip"),
        (midtone_transfer.NODE, dict(low=0.1, mid=0.35, high=0.9), "mtf 0.1 0.35 0.9"),
        (remove_green_noise.NODE, dict(preserve_lightness=False, protection="maximum_mask", amount=0.4), "rmgreen -nopreserve 2 0.4"),
        (pixel_binning.NODE, dict(coefficient=5, sum=True), "binxy 5 -sum"),
        (gaussian_blur.NODE, dict(sigma=2.5), "gauss 2.5"),
        (unsharp_mask.NODE, dict(sigma=2.5, amount=0.8), "unsharp 2.5 0.8"),
    ],
)
def test_parameter_mapping(node, values, expected, run_node, tmp_path, monkeypatch):
    env = SirilDriver(tmp_path / "unused.exe")
    capture = Mock()
    monkeypatch.setattr(env, "run_image", capture)
    run_node(node, env, **values)
    operation = capture.call_args.kwargs["operation"]
    assert _arguments(operation) == _arguments(expected.split())


def test_autostretch_passes_unlinked_shadows_and_background(tmp_path, monkeypatch):
    """Keep the driver mapping covered independently of the future node API."""
    driver = SirilDriver(tmp_path / "unused.exe")
    capture = Mock()
    monkeypatch.setattr(driver, "run_image", capture)

    driver.autostretch(tmp_path / "in.fit", tmp_path / "out.fit", shadowsclip=-1.5, targetbg=0.4, linked=False, cancel=lambda: None)

    assert capture.call_args.kwargs["operation"] == ("autostretch", "-1.5", "0.4")


def _arguments(tokens: Sequence[str]) -> tuple[list[str], list[str]]:
    positional: list[str] = []
    flags: list[str] = []
    for token in tokens:
        if token.startswith("-") and token[1:2].isalpha():
            flags.append(token)
        else:
            positional.append(token)
    return positional, sorted(flags)


def test_binning_rejects_nondivisible_input_before_launch(run_node):
    driver = Mock(spec=SirilDriver)
    with pytest.raises(ValueError, match="divisible"):
        run_node(pixel_binning.NODE, driver, coefficient=3)
    driver.run_image.assert_not_called()
