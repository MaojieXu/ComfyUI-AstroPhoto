"""Calibrate FITS light and flat frames with optional master references."""

from typing import cast

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    ToggleControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
MASTER_BIAS_INPUT = NodeInputPort.create_optional_image_input(
    "master_bias", port_display_label=node_locale_catalog.inputs.master_bias
)
MASTER_DARK_INPUT = NodeInputPort.create_optional_image_input(
    "master_dark", port_display_label=node_locale_catalog.inputs.master_dark
)
MASTER_FLAT_INPUT = NodeInputPort.create_optional_image_input(
    "master_flat", port_display_label=node_locale_catalog.inputs.master_flat
)
MASTER_DARK_FLAT_INPUT = NodeInputPort.create_optional_image_input(
    "master_dark_flat", port_display_label=node_locale_catalog.inputs.master_dark_flat
)
MASTER_INPUT_PORTS = (MASTER_BIAS_INPUT, MASTER_DARK_INPUT, MASTER_FLAT_INPUT, MASTER_DARK_FLAT_INPUT)

CALIBRATED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

LIGHT_CALIBRATION_MODE = "light"
FLAT_CALIBRATION_MODE = "flat"
CALIBRATION_MODE_OPTIONS = (LIGHT_CALIBRATION_MODE, FLAT_CALIBRATION_MODE)
IS_BIAS_IN_MASTER_DARK_BY_DEFAULT = True
CALIBRATION_TYPE_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "calibration_type",
    localized_help_record=node_locale_catalog.parameters.calibration_type,
    default_parameter_value=LIGHT_CALIBRATION_MODE,
    choice_option_values=CALIBRATION_MODE_OPTIONS,
)
DARK_CONTAINS_BIAS_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "dark_contains_bias",
    localized_help_record=node_locale_catalog.parameters.dark_contains_bias,
    is_default_parameter_value=IS_BIAS_IN_MASTER_DARK_BY_DEFAULT,
)

NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    *MASTER_INPUT_PORTS,
    CALIBRATED_IMAGE_OUTPUT,
    default_preview_port=CALIBRATED_IMAGE_OUTPUT,
)


def _validate_calibration_connections(
    calibration_processing_mode: str,
    *,
    is_bias_in_master_dark: bool,
    master_bias_pixels: Float32ImageArray | None,
    master_dark_pixels: Float32ImageArray | None,
    master_flat_pixels: Float32ImageArray | None,
    master_dark_flat_pixels: Float32ImageArray | None,
) -> None:
    """Validate which master reference connections are permitted by the selected mode.

    Args:
        calibration_processing_mode: Requested light or flat calibration mode.
        is_bias_in_master_dark: Whether the master dark already includes bias.
        master_bias_pixels: Connected master bias samples, or None.
        master_dark_pixels: Connected master dark samples, or None.
        master_flat_pixels: Connected master flat samples, or None.
        master_dark_flat_pixels: Connected master dark-flat samples, or None.

    Raises:
        ValueError: The mode is unknown or does not support the reference combination.
    """
    if calibration_processing_mode not in CALIBRATION_MODE_OPTIONS:
        raise ValueError(f"Unknown Image Calibration type: {calibration_processing_mode}")
    if calibration_processing_mode == LIGHT_CALIBRATION_MODE:
        if master_dark_flat_pixels is not None:
            raise ValueError("Image Calibration light mode does not accept master_dark_flat")
        if is_bias_in_master_dark and master_bias_pixels is not None and master_dark_pixels is not None:
            raise ValueError("Image Calibration dark_contains_bias rejects master_bias with master_dark")
        if master_bias_pixels is None and master_dark_pixels is None and master_flat_pixels is None:
            raise ValueError("Image Calibration light requires at least one calibration master")
        return

    incompatible_master_inputs = [
        master_input_port.node_port_identifier
        for master_input_port, connected_master_pixels in (
            (MASTER_DARK_INPUT, master_dark_pixels),
            (MASTER_FLAT_INPUT, master_flat_pixels),
        )
        if connected_master_pixels is not None
    ]
    if incompatible_master_inputs:
        raise ValueError(
            f"Image Calibration flat mode does not accept {', '.join(incompatible_master_inputs)}"
        )
    if master_bias_pixels is not None and master_dark_flat_pixels is not None:
        raise ValueError("Image Calibration flat mode accepts either master_bias or master_dark_flat, not both")
    if master_bias_pixels is None and master_dark_flat_pixels is None:
        raise ValueError("Image Calibration flat requires master_bias or master_dark_flat")


def _validate_reference_shape(
    reference_image_pixels: Float32ImageArray,
    calibration_master_name: str,
    expected_image_shape: tuple[int, ...],
) -> None:
    """Reject a calibration master whose array shape differs from the source image.

    Args:
        reference_image_pixels: Master reference samples to validate.
        calibration_master_name: Human-readable master input name for diagnostics.
        expected_image_shape: Required source image array shape.

    Raises:
        ValueError: The reference array shape does not match the expected image shape.
    """
    if reference_image_pixels.shape != expected_image_shape:
        raise ValueError(
            f"Image Calibration {calibration_master_name} shape {reference_image_pixels.shape} "
            f"does not match image shape {expected_image_shape}"
        )


def _calculate_flat_median_level(flat_image_pixels: Float32ImageArray) -> float:
    """Calculate the median level of finite positive master flat samples.

    Args:
        flat_image_pixels: Master flat samples used for relative response normalization.

    Returns:
        Median positive sample level used as the flat normalization factor.

    Raises:
        ValueError: The flat contains no finite positive samples.
    """
    finite_positive_mask = numpy.isfinite(flat_image_pixels) & (flat_image_pixels > 0.0)
    finite_positive_samples = flat_image_pixels[finite_positive_mask]
    if not finite_positive_samples.size:
        raise ValueError("Image Calibration master flat requires at least one finite positive pixel")
    return float(numpy.median(finite_positive_samples, overwrite_input=True))


def _normalize_image_by_flat(
    bias_dark_corrected_pixels: Float32ImageArray,
    master_flat_pixels: Float32ImageArray,
) -> Float32ImageArray:
    """Divide bias- and dark-corrected samples by the normalized master flat.

    Non-finite, non-positive normalized flat samples and invalid quotients become NaN.

    Args:
        bias_dark_corrected_pixels: Image samples after bias and dark correction.
        master_flat_pixels: Master flat samples used for relative response correction.

    Returns:
        Flat-corrected image samples as a float32 array.
    """
    flat_median_level = _calculate_flat_median_level(master_flat_pixels)
    with numpy.errstate(invalid="ignore", divide="ignore", over="ignore"):
        normalized_master_flat = numpy.divide(master_flat_pixels, flat_median_level)
    valid_flat_mask = numpy.isfinite(normalized_master_flat) & (normalized_master_flat > 0.0)
    flat_corrected_pixels = numpy.full(
        bias_dark_corrected_pixels.shape,
        numpy.nan,
        dtype=numpy.float32,
    )
    with numpy.errstate(invalid="ignore", divide="ignore", over="ignore"):
        numpy.divide(
            bias_dark_corrected_pixels,
            normalized_master_flat,
            out=flat_corrected_pixels,
            where=valid_flat_mask,
        )
    flat_corrected_pixels[~numpy.isfinite(flat_corrected_pixels)] = numpy.nan
    return flat_corrected_pixels


def apply_image_calibration(
    source_image_pixels: Float32ImageArray,
    *,
    calibration_processing_mode: str = LIGHT_CALIBRATION_MODE,
    master_bias_pixels: Float32ImageArray | None = None,
    master_dark_pixels: Float32ImageArray | None = None,
    master_flat_pixels: Float32ImageArray | None = None,
    master_dark_flat_pixels: Float32ImageArray | None = None,
    is_bias_in_master_dark: bool = IS_BIAS_IN_MASTER_DARK_BY_DEFAULT,
) -> Float32ImageArray:
    """Apply light or flat calibration without clipping signed pixel values.

    Args:
        source_image_pixels: Float32 source light or flat image samples.
        calibration_processing_mode: Light subtraction or flat master subtraction mode.
        master_bias_pixels: Optional master bias samples.
        master_dark_pixels: Optional master dark samples.
        master_flat_pixels: Optional master flat samples.
        master_dark_flat_pixels: Optional combined master dark-flat samples.
        is_bias_in_master_dark: Whether master dark samples already include the bias level.

    Returns:
        Calibrated float32 image samples.

    Raises:
        ValueError: The mode, reference combination, or master shape is invalid, or the master flat has no positive samples.
    """
    _validate_calibration_connections(
        calibration_processing_mode,
        is_bias_in_master_dark=is_bias_in_master_dark,
        master_bias_pixels=master_bias_pixels,
        master_dark_pixels=master_dark_pixels,
        master_flat_pixels=master_flat_pixels,
        master_dark_flat_pixels=master_dark_flat_pixels,
    )
    for master_input_port, connected_master_pixels in (
        (MASTER_BIAS_INPUT, master_bias_pixels),
        (MASTER_DARK_INPUT, master_dark_pixels),
        (MASTER_FLAT_INPUT, master_flat_pixels),
        (MASTER_DARK_FLAT_INPUT, master_dark_flat_pixels),
    ):
        if connected_master_pixels is not None:
            _validate_reference_shape(connected_master_pixels, master_input_port.node_port_identifier, source_image_pixels.shape)

    if calibration_processing_mode == FLAT_CALIBRATION_MODE:
        flat_reference_pixels = cast(
            Float32ImageArray,
            master_dark_flat_pixels if master_dark_flat_pixels is not None else master_bias_pixels,
        )
        return numpy.subtract(source_image_pixels, flat_reference_pixels)

    if master_dark_pixels is not None:
        bias_dark_corrected_pixels = numpy.subtract(source_image_pixels, master_dark_pixels)
        # Connection validation permits both masters only when the dark excludes bias.
        if master_bias_pixels is not None:
            numpy.subtract(bias_dark_corrected_pixels, master_bias_pixels, out=bias_dark_corrected_pixels)
    elif master_bias_pixels is not None:
        bias_dark_corrected_pixels = numpy.subtract(source_image_pixels, master_bias_pixels)
    else:
        bias_dark_corrected_pixels = source_image_pixels

    if master_flat_pixels is not None:
        return _normalize_image_by_flat(bias_dark_corrected_pixels, master_flat_pixels)
    return bias_dark_corrected_pixels


def run_image_calibration_node(node_execution_context: NodeExecutionContext) -> None:
    """Execute image calibration with the connected master references.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.

    Raises:
        ValueError: A master has incompatible dimensions or the calibration inputs are invalid.
    """
    calibration_processing_mode: str = node_execution_context[CALIBRATION_TYPE_PARAMETER]
    is_bias_in_master_dark = node_execution_context[DARK_CONTAINS_BIAS_PARAMETER]
    master_paths_by_port = {master_input_port: node_execution_context[master_input_port] for master_input_port in MASTER_INPUT_PORTS}
    source_image_dimensions = node_execution_context.input_sizes_by_port[SOURCE_IMAGE_INPUT]
    for connected_master_input, connected_master_path in master_paths_by_port.items():
        if connected_master_path is not None:
            connected_master_dimensions = node_execution_context.input_sizes_by_port[connected_master_input]
            if connected_master_dimensions != source_image_dimensions:
                raise ValueError(
                    f"Image Calibration {connected_master_input.node_port_identifier} dimensions {connected_master_dimensions} "
                    f"differ from image {source_image_dimensions}"
                )

    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    master_pixels_by_port = {
        master_input_port: (
            None
            if master_image_path is None
            else node_execution_context.software_environment_context.load_working_image(master_image_path)[0]
        )
        for master_input_port, master_image_path in master_paths_by_port.items()
    }
    calibrated_image_pixels = apply_image_calibration(
        source_image_pixels,
        calibration_processing_mode=calibration_processing_mode,
        master_bias_pixels=master_pixels_by_port[MASTER_BIAS_INPUT],
        master_dark_pixels=master_pixels_by_port[MASTER_DARK_INPUT],
        master_flat_pixels=master_pixels_by_port[MASTER_FLAT_INPUT],
        master_dark_flat_pixels=master_pixels_by_port[MASTER_DARK_FLAT_INPUT],
        is_bias_in_master_dark=is_bias_in_master_dark,
    )
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        calibrated_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(CALIBRATED_IMAGE_OUTPUT),
    )


IMAGE_CALIBRATION_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoImageCalibrationV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT, *MASTER_INPUT_PORTS),
    declared_output_ports=(CALIBRATED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(CALIBRATION_TYPE_PARAMETER, DARK_CONTAINS_BIAS_PARAMETER),
    declared_component_descriptors=(
        ChoiceSelectControl(CALIBRATION_TYPE_PARAMETER, is_segmented_selection=True),
        ToggleControlComponent(
            DARK_CONTAINS_BIAS_PARAMETER,
            control_visibility_condition=(
                CALIBRATION_TYPE_PARAMETER,
                (LIGHT_CALIBRATION_MODE,),
            ),
        ),
        NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT, has_size_matching_requirement=True
    ),
    execution_backend_callback=run_image_calibration_node,
)
