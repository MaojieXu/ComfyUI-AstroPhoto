"""Demosaic a floating point Bayer mosaic without applying a display transform."""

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
    load_localized_node_catalog,
)

from ...environment import validate_finite_pixels

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
DEBAYER_RGB_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
HEADER_PATTERN_OPTION = "header"
BAYER_PATTERN_OPTIONS = ("RGGB", "BGGR", "GRBG", "GBRG")
MINIMUM_BAYER_IMAGE_SIDE_PIXELS = 2
MALVAR_FILTER_CONTEXT_ROWS = 2
RGB_CHANNEL_COUNT = 3
DEBAYER_TILE_HEIGHT_PIXELS = 256
FITS_CHANNEL_AXIS_KEYWORD = "CTYPE3"
RGB_CHANNEL_TYPE_VALUE = "RGB"
BAYER_PATTERN_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "pattern",
    localized_help_record=node_locale_catalog.parameters.pattern,
    default_parameter_value=HEADER_PATTERN_OPTION,
    choice_option_values=(HEADER_PATTERN_OPTION, *BAYER_PATTERN_OPTIONS),
)


def run_debayer_node(node_execution_context: NodeExecutionContext) -> None:
    """Demosaic a Bayer mosaic into an RGB working image using row tiles.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.

    Raises:
        ValueError: The image is not a two-dimensional Bayer mosaic, the selected pattern is unsupported, or pixels are non-finite.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    if (
        source_image_pixels.ndim != 2
        or min(source_image_pixels.shape) < MINIMUM_BAYER_IMAGE_SIDE_PIXELS
    ):
        raise ValueError("Debayer requires a two-dimensional Bayer mosaic of at least 2 x 2 pixels")
    stored_bayer_pattern = str(source_fits_header.get("BAYERPAT", "")).strip().upper()
    requested_bayer_pattern = node_execution_context[BAYER_PATTERN_PARAMETER]
    effective_bayer_pattern = (
        stored_bayer_pattern if requested_bayer_pattern == HEADER_PATTERN_OPTION else requested_bayer_pattern
    )
    if effective_bayer_pattern not in BAYER_PATTERN_OPTIONS:
        raise ValueError("Select the Bayer pattern of the first stored pixel")
    validate_finite_pixels(source_image_pixels)
    from colour_demosaicing import demosaicing_CFA_Bayer_Malvar2004

    # The 5x5 filters need two context rows. Even offsets retain the CFA phase.
    image_height_pixels, image_width_pixels = source_image_pixels.shape
    debayered_rgb_image = numpy.empty(
        (RGB_CHANNEL_COUNT, image_height_pixels, image_width_pixels),
        dtype=numpy.float32,
    )
    for tile_start_row in range(0, image_height_pixels, DEBAYER_TILE_HEIGHT_PIXELS):
        node_execution_context.execution_checkpoint_callback()
        tile_stop_row = min(tile_start_row + DEBAYER_TILE_HEIGHT_PIXELS, image_height_pixels)
        tile_top_row = max(tile_start_row - MALVAR_FILTER_CONTEXT_ROWS, 0)
        demosaiced_rgb_tile = demosaicing_CFA_Bayer_Malvar2004(
            source_image_pixels[
                tile_top_row : tile_stop_row + MALVAR_FILTER_CONTEXT_ROWS
            ],
            effective_bayer_pattern,
        )
        debayered_rgb_image[:, tile_start_row:tile_stop_row] = numpy.moveaxis(
            demosaiced_rgb_tile[
                tile_start_row - tile_top_row : tile_stop_row - tile_top_row
            ],
            -1,
            0,
        )
    for header_keyword_name in ("BAYERPAT", "XBAYROFF", "YBAYROFF"):
        source_fits_header.pop(header_keyword_name, None)
    source_fits_header[FITS_CHANNEL_AXIS_KEYWORD] = RGB_CHANNEL_TYPE_VALUE
    node_execution_context.software_environment_context.save_float32_result(
        debayered_rgb_image,
        source_fits_header,
        node_execution_context.get_output_path(DEBAYER_RGB_OUTPUT),
    )


DEBAYER_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoDebayer",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(DEBAYER_RGB_OUTPUT,),
    declared_parameter_descriptors=(BAYER_PATTERN_PARAMETER,),
    declared_component_descriptors=(
        ChoiceSelectControl(BAYER_PATTERN_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            DEBAYER_RGB_OUTPUT,
            default_preview_port=DEBAYER_RGB_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_debayer_node,
)
