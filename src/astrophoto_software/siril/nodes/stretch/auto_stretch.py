"""Future native IMAGE auto-stretch node template excluded from the shipped catalog."""

from astrophoto.nodes import (
    IMAGE,
    NodeDefinition,
    Parameter,
    Preview,
    load_i18n,
)

from ...adapter.driver import Siril

node_locale_catalog = load_i18n(__file__)


SHADOWS_CLIPPING_PARAMETER = Parameter.float(
    "shadowsclip",
    localized_help_record=node_locale_catalog.parameters.shadowsclip,
    default=-2.8,
    min=-10.0,
    max=10.0,
    step=0.1,
)

TARGET_BACKGROUND_PARAMETER = Parameter.float(
    "targetbg",
    localized_help_record=node_locale_catalog.parameters.targetbg,
    default=0.25,
    min=0.0,
    max=1.0,
    step=0.01,
)

LINKED_CHANNELS_PARAMETER = Parameter.boolean(
    "linked",
    localized_help_record=node_locale_catalog.parameters.linked,
    default=True,
)


def run_siril_auto_stretch_node(
    source_image_pixels: IMAGE,
    shadows_clipping_value: float,
    target_background_value: float,
    is_linked_channels: bool,
) -> IMAGE:
    """Apply Siril automatic stretching to a full-resolution image.

    Args:
        source_image_pixels: Full-resolution Float32 image in BHWC format.
        shadows_clipping_value: Black point offset in sigma units.
        target_background_value: Target background brightness between 0 and 1.
        is_linked_channels: Whether RGB channels share a stretch curve.

    Returns:
        A stretched image with the original dimensions and channels.
    """
    return Siril.autostretch(
        source_image_pixels,
        shadowsclip=shadows_clipping_value,
        targetbg=target_background_value,
        linked=is_linked_channels,
    )


SIRIL_AUTO_STRETCH_NODE_DEFINITION = NodeDefinition(
    node_id="AstroPhotoSirilImageAutoStretch",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs={"image": IMAGE},
    outputs={"result": IMAGE},
    parameters=(
        SHADOWS_CLIPPING_PARAMETER,
        TARGET_BACKGROUND_PARAMETER,
        LINKED_CHANNELS_PARAMETER,
    ),
    backend=run_siril_auto_stretch_node,
    preview=Preview(stretch="none"),
)
