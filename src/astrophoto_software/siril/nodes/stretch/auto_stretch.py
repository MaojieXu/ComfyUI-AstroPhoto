from astrophoto.nodes import (
    IMAGE,
    NodeDefinition,
    Parameter,
    Preview,
    load_i18n,
)

from ...adapter.driver import Siril

i18n = load_i18n(__file__)


SHADOWSCLIP = Parameter.float(
    "shadowsclip",
    i18n=i18n.parameters.shadowsclip,
    default=-2.8,
    min=-10.0,
    max=10.0,
    step=0.1,
)

TARGETBG = Parameter.float(
    "targetbg",
    i18n=i18n.parameters.targetbg,
    default=0.25,
    min=0.0,
    max=1.0,
    step=0.01,
)

LINKED = Parameter.boolean(
    "linked",
    i18n=i18n.parameters.linked,
    default=True,
)


def execute(
    image: IMAGE,
    shadowsclip: float,
    targetbg: float,
    linked: bool,
) -> IMAGE:
    """Apply Siril automatic stretching to a full-resolution image.

    Args:
        image: Full-resolution Float32 image in BHWC format.
        shadowsclip: Black point offset in sigma units.
        targetbg: Target background brightness between 0 and 1.
        linked: Whether RGB channels share a stretch curve.

    Returns:
        A stretched image with the original dimensions and channels.
    """
    return Siril.autostretch(
        image,
        shadowsclip=shadowsclip,
        targetbg=targetbg,
        linked=linked,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilImageAutoStretch",
    title=i18n.title,
    category=i18n.category,
    description=i18n.description,
    inputs={"image": IMAGE},
    outputs={"result": IMAGE},
    parameters=(SHADOWSCLIP, TARGETBG, LINKED),
    backend=execute,
    preview=Preview(stretch="none"),
)
