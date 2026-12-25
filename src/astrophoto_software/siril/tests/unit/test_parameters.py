"""Check a representative user selection at the Siril operation boundary."""

from collections.abc import Sequence
from unittest.mock import Mock

import pytest

from astrophoto_software.siril.adapter.driver import SirilCommandDriver
from astrophoto_software.siril.nodes.color import remove_green_noise
from astrophoto_software.siril.nodes.detail import gaussian_blur, unsharp_mask
from astrophoto_software.siril.nodes.geometry import pixel_binning
from astrophoto_software.siril.nodes.stretch import asinh_stretch, linear_stretch, midtone_transfer


@pytest.mark.parametrize(
    (
        "siril_node_definition",
        "selected_parameter_values",
        "expected_operation_tokens",
    ),
    [
        (asinh_stretch.ASINH_STRETCH_NODE_DEFINITION, dict(stretch=25.0, offset=0.1, human=True, clipmode="clip"), "asinh -human 25.0 0.1 -clipmode=clip"),
        (linear_stretch.LINEAR_STRETCH_NODE_DEFINITION, dict(blackpoint=0.125, saturation=True, clipmode="clip"), "linstretch -BP=0.125 -sat -clipmode=clip"),
        (midtone_transfer.MIDTONE_TRANSFER_NODE_DEFINITION, dict(low=0.1, mid=0.35, high=0.9), "mtf 0.1 0.35 0.9"),
        (remove_green_noise.REMOVE_GREEN_NOISE_NODE_DEFINITION, dict(preserve_lightness=False, protection="maximum_mask", amount=0.4), "rmgreen -nopreserve 2 0.4"),
        (pixel_binning.PIXEL_BINNING_NODE_DEFINITION, dict(coefficient=5, sum=True), "binxy 5 -sum"),
        (gaussian_blur.GAUSSIAN_BLUR_NODE_DEFINITION, dict(sigma=2.5), "gauss 2.5"),
        (unsharp_mask.UNSHARP_MASK_NODE_DEFINITION, dict(sigma=2.5, amount=0.8), "unsharp 2.5 0.8"),
    ],
)
def test_selected_node_parameters_build_expected_siril_tokens(
    siril_node_definition,
    selected_parameter_values,
    expected_operation_tokens,
    execute_siril_node,
    tmp_path,
    monkeypatch,
):
    """Map representative node parameter values to expected Siril operation tokens."""
    siril_driver_environment = SirilCommandDriver(tmp_path / "unused.exe")
    operation_capture_mock = Mock()
    monkeypatch.setattr(
        siril_driver_environment, "run_image_operation", operation_capture_mock
    )
    execute_siril_node(
        siril_node_definition,
        siril_driver_environment,
        **selected_parameter_values,
    )
    captured_operation_tokens = operation_capture_mock.call_args.kwargs[
        "siril_operation_tokens"
    ]
    assert _split_operation_tokens(
        captured_operation_tokens
    ) == _split_operation_tokens(
        expected_operation_tokens.split()
    )


def test_autostretch_passes_unlinked_shadows_and_background(tmp_path, monkeypatch):
    """Keep the driver mapping covered independently of the future node API."""
    siril_driver_environment = SirilCommandDriver(tmp_path / "unused.exe")
    operation_capture_mock = Mock()
    monkeypatch.setattr(
        siril_driver_environment, "run_image_operation", operation_capture_mock
    )

    siril_driver_environment.run_autostretch_operation(
        tmp_path / "in.fit",
        tmp_path / "out.fit",
        shadows_clipping_value=-1.5,
        target_background_value=0.4,
        is_linked_channels=False,
        operation_cancellation_callback=lambda: None,
    )

    assert operation_capture_mock.call_args.kwargs["siril_operation_tokens"] == (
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
    recording_driver_mock = Mock(spec=SirilCommandDriver)
    with pytest.raises(ValueError, match="divisible"):
        execute_siril_node(
            pixel_binning.PIXEL_BINNING_NODE_DEFINITION,
            recording_driver_mock,
            coefficient=3,
        )
    recording_driver_mock.run_image_operation.assert_not_called()
