"""Check a representative user selection at the Siril operation boundary."""

from collections.abc import Sequence
from unittest.mock import create_autospec

import pytest

from astrophoto_software.siril.adapter.driver import SirilCommandDriver
from astrophoto_software.siril.adapter.image_bridge import _validate_input_layout
from astrophoto_software.siril.nodes.color import remove_green_noise
from astrophoto_software.siril.nodes.detail import gaussian_blur, unsharp_mask
from astrophoto_software.siril.nodes.geometry import pixel_binning
from astrophoto_software.siril.nodes.stretch import asinh_stretch, linear_stretch, midtones_transfer


@pytest.fixture
def siril_operation_capture(tmp_path, monkeypatch):
    """Use the real driver for shape checks and intercept the final operation.

    Args:
        tmp_path: Directory holding the unused executable path.
        monkeypatch: Replace the call that would start Siril.

    Returns:
        Driver and signature-checked operation mock.
    """
    siril_command_driver = SirilCommandDriver(tmp_path / "unused.exe")
    image_operation_mock = create_autospec(siril_command_driver.run_image_operation)
    monkeypatch.setattr(siril_command_driver, "run_image_operation", image_operation_mock)
    return siril_command_driver, image_operation_mock


@pytest.mark.parametrize(
    (
        "siril_node_definition",
        "selected_parameter_values",
        "expected_operation_command",
    ),
    [
        (
            asinh_stretch.SIRIL_ASINH_STRETCH_NODE_DEFINITION,
            dict(stretch=25.0, offset=0.1, human=True, clipmode="clip"),
            "asinh -human 25.0 0.1 -clipmode=clip",
        ),
        (
            linear_stretch.SIRIL_LINEAR_STRETCH_NODE_DEFINITION,
            dict(blackpoint=0.125, saturation=True, clipmode="clip"),
            "linstretch -BP=0.125 -sat -clipmode=clip",
        ),
        (midtones_transfer.SIRIL_MIDTONES_TRANSFER_NODE_DEFINITION, dict(low=0.1, mid=0.35, high=0.9), "mtf 0.1 0.35 0.9"),
        (
            remove_green_noise.SIRIL_REMOVE_GREEN_NOISE_NODE_DEFINITION,
            dict(preserve_lightness=False, protection="maximum_mask", amount=0.4),
            "rmgreen -nopreserve 2 0.4",
        ),
        (pixel_binning.SIRIL_PIXEL_BINNING_NODE_DEFINITION, dict(coefficient=5, sum=True), "binxy 5 -sum"),
        (gaussian_blur.SIRIL_GAUSSIAN_BLUR_NODE_DEFINITION, dict(sigma=2.5), "gauss 2.5"),
        (unsharp_mask.SIRIL_UNSHARP_MASK_NODE_DEFINITION, dict(sigma=2.5, amount=0.8), "unsharp 2.5 0.8"),
    ],
)
def test_selected_node_parameters_build_expected_siril_tokens(
    siril_node_definition,
    selected_parameter_values,
    expected_operation_command,
    execute_siril_node,
):
    """Map selected parameter values to Siril operation tokens."""
    frame_command_adapter = execute_siril_node(siril_node_definition, **selected_parameter_values)
    (captured_operation_tokens,) = frame_command_adapter.frame_operation_commands
    assert _split_operation_tokens(captured_operation_tokens) == _split_operation_tokens(expected_operation_command.split())


def test_autostretch_passes_unlinked_shadows_and_background(tmp_path, siril_operation_capture):
    """Keep the driver mapping covered independently of the future node API."""
    siril_command_driver, image_operation_mock = siril_operation_capture

    siril_command_driver.run_autostretch_operation(
        tmp_path / "in.fit",
        tmp_path / "out.fit",
        shadows_clipping_value=-1.5,
        target_background_value=0.4,
        is_linked_channels=False,
        operation_cancellation_callback=lambda: None,
    )

    image_operation_mock.assert_called_once()
    assert image_operation_mock.call_args.kwargs["siril_operation_tokens"] == (
        "autostretch",
        "-1.5",
        "0.4",
    )


def _split_operation_tokens(
    siril_operation_tokens: Sequence[str],
) -> tuple[list[str], list[str]]:
    """Split tokens into positional values and sorted dash-prefixed flags.

    Args:
        siril_operation_tokens: Ordered Siril command tokens to classify.

    Returns:
        Positional token list and sorted flag token list.
    """
    positional_value_tokens: list[str] = []
    command_option_tokens: list[str] = []
    for siril_operation_token in siril_operation_tokens:
        if siril_operation_token.startswith("-") and siril_operation_token[1:2].isalpha():
            command_option_tokens.append(siril_operation_token)
        else:
            positional_value_tokens.append(siril_operation_token)
    return positional_value_tokens, sorted(command_option_tokens)


def test_binning_rejects_nondivisible_input_before_launch(execute_siril_node):
    """Reject non-divisible binning dimensions before invoking the driver."""
    frame_command_adapter = execute_siril_node(pixel_binning.SIRIL_PIXEL_BINNING_NODE_DEFINITION, coefficient=3)
    with pytest.raises(ValueError, match="divisible"):
        _validate_input_layout(frame_command_adapter.frame_operation_commands[0], (80, 100, 3), None)
