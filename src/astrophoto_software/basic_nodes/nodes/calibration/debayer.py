"""Demosaic a floating point Bayer mosaic without applying a display transform."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, load_i18n

from ...environment import require_finite

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
PATTERNS = ("RGGB", "BGGR", "GRBG", "GBRG")
PATTERN = Parameter.choice(
    "pattern",
    localized_help_record=node_locale_catalog.parameters.pattern,
    default="header",
    options=("header", *PATTERNS),
)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    if pixels.ndim != 2 or min(pixels.shape) < 2:
        raise ValueError("Debayer requires a two-dimensional Bayer mosaic of at least 2 x 2 pixels")
    stored = str(header.get("BAYERPAT", "")).strip().upper()
    pattern = stored if ctx[PATTERN] == "header" else ctx[PATTERN]
    if pattern not in PATTERNS:
        raise ValueError("Select the Bayer pattern of the first stored pixel")
    require_finite(pixels)
    from colour_demosaicing import demosaicing_CFA_Bayer_Malvar2004

    # The 5x5 filters need two context rows. Even offsets retain the CFA phase.
    height, width = pixels.shape
    rgb = np.empty((3, height, width), dtype=np.float32)
    for start in range(0, height, 256):
        ctx.checkpoint()
        stop = min(start + 256, height)
        top = max(start - 2, 0)
        tile = demosaicing_CFA_Bayer_Malvar2004(pixels[top : stop + 2], pattern)
        rgb[:, start:stop] = np.moveaxis(tile[start - top : stop - top], -1, 0)
    for key in ("BAYERPAT", "XBAYROFF", "YBAYROFF"):
        header.pop(key, None)
    header["CTYPE3"] = "RGB"
    ctx.env.save(rgb, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoDebayer",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(PATTERN,),
    components=(
        Select(PATTERN),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
