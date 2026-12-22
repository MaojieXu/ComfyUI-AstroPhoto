"""Demosaic a floating point Bayer mosaic without applying a display transform."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, Text

from ...environment import require_finite

IMAGE = Input.image("image", label=Text("Bayer image", "Bayer 图像"))
RESULT = Output.image("result", label=Text("RGB", "RGB"))
PATTERNS = ("RGGB", "BGGR", "GRBG", "GBRG")
PATTERN = Parameter.choice(
    "pattern",
    label=Text("Bayer pattern", "Bayer 排列"),
    default="header",
    options=("header", *PATTERNS),
    description=Text(
        "Use BAYERPAT or select the pattern at the first stored pixel. Without a header use full resolution.",
        "读取 BAYERPAT 或选择矩阵首像素处的排列。缺少头信息时请使用全分辨率。",
    ),
)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    if pixels.ndim != 2 or min(pixels.shape) < 2:
        raise ValueError("Debayer requires a two-dimensional Bayer mosaic of at least 2 x 2 pixels")
    stored = str(header.get("BAYERPAT", "")).strip().upper()
    if stored not in PATTERNS and ctx.compute_factor > 1:
        raise ValueError("Without a valid Bayer header, use full resolution to preserve the mosaic")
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
    title=Text("Debayer", "去马赛克"),
    category=Text("Calibration", "校准"),
    description=Text("Reconstruct RGB from a Bayer mosaic with Malvar 2004.", "使用 Malvar 2004 从 Bayer 阵列重建 RGB 图像。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(PATTERN,),
    components=(
        Select(PATTERN, labels=(Text("From FITS header", "从 FITS 头读取"), *(Text(p, p) for p in PATTERNS))),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
