"""Calibrate FITS light and flat frames with optional master references."""

from pathlib import Path
from typing import cast

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Text,
    Toggle,
)

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
MASTER_BIAS = Input.optional_image("master_bias", label=Text("Master Bias", "主偏置场"))
MASTER_DARK = Input.optional_image("master_dark", label=Text("Master Dark", "主暗场"))
MASTER_FLAT = Input.optional_image("master_flat", label=Text("Master Flat", "主平场"))
MASTER_DARK_FLAT = Input.optional_image("master_dark_flat", label=Text("Master Dark Flat", "平场暗场主帧"))

RESULT = Output.image("result", label=Text("Result", "结果"))

CALIBRATION_TYPE = Parameter.choice(
    "calibration_type",
    label=Text("Calibration Type", "校准类型"),
    default="light",
    options=("light", "flat"),
    description=Text("Choose light calibration or flat calibration.", "选择亮场校准或平场校准。"),
)
DARK_CONTAINS_BIAS = Parameter.boolean(
    "dark_contains_bias",
    label=Text("Dark Contains Bias", "暗场包含偏置"),
    default=True,
    description=Text(
        "Avoid subtracting bias again when the master dark already includes it.",
        "主暗场已含偏置时，避免重复扣除偏置。",
    ),
)

VIEW = Preview(IMAGE, MASTER_BIAS, MASTER_DARK, MASTER_FLAT, MASTER_DARK_FLAT, RESULT, default=RESULT)


def _validate_options(calibration_type: str) -> None:
    if calibration_type not in ("light", "flat"):
        raise ValueError(f"Unknown Image Calibration type: {calibration_type}")


def _validate_connections(
    calibration_type: str,
    *,
    dark_contains_bias: bool,
    master_bias: object | None,
    master_dark: object | None,
    master_flat: object | None,
    master_dark_flat: object | None,
) -> None:
    if calibration_type == "light":
        if master_dark_flat is not None:
            raise ValueError("Image Calibration light mode does not accept master_dark_flat")
        if dark_contains_bias and master_bias is not None and master_dark is not None:
            raise ValueError("Image Calibration dark_contains_bias rejects master_bias with master_dark")
        if master_bias is None and master_dark is None and master_flat is None:
            raise ValueError("Image Calibration light requires at least one calibration master")
        return

    incompatible = [name for name, value in (("master_dark", master_dark), ("master_flat", master_flat)) if value is not None]
    if incompatible:
        raise ValueError(f"Image Calibration flat mode does not accept {', '.join(incompatible)}")
    if master_bias is not None and master_dark_flat is not None:
        raise ValueError("Image Calibration flat mode accepts either master_bias or master_dark_flat, not both")
    if master_bias is None and master_dark_flat is None:
        raise ValueError("Image Calibration flat requires master_bias or master_dark_flat")


def _require_shape(reference: Pixels, name: str, expected: tuple[int, ...]) -> None:
    if reference.shape != expected:
        raise ValueError(f"Image Calibration {name} shape {reference.shape} does not match image shape {expected}")


def _common_flat_factor(pixels: Pixels) -> float:
    positive = np.isfinite(pixels) & (pixels > 0.0)
    values = pixels[positive]
    if not values.size:
        raise ValueError("Image Calibration master flat requires at least one finite positive pixel")
    return float(np.median(values, overwrite_input=True))


def _divide_by_flat(numerator: Pixels, flat: Pixels) -> Pixels:
    factor = _common_flat_factor(flat)
    with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
        denominator = np.divide(flat, factor)
    denominator[~np.isfinite(denominator)] = np.nan
    valid = np.isfinite(denominator) & (denominator > 0.0)
    result = np.full(numerator.shape, np.nan, dtype=np.float32)
    with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
        np.divide(numerator, denominator, out=result, where=valid)
    result[~np.isfinite(result)] = np.nan
    return result


def calibrate(
    image: Pixels,
    *,
    calibration_type: str = "light",
    master_bias: Pixels | None = None,
    master_dark: Pixels | None = None,
    master_flat: Pixels | None = None,
    master_dark_flat: Pixels | None = None,
    dark_contains_bias: bool = True,
) -> Pixels:
    """Apply light or flat calibration without clipping signed pixel values."""
    _validate_options(calibration_type)
    _validate_connections(
        calibration_type,
        dark_contains_bias=dark_contains_bias,
        master_bias=master_bias,
        master_dark=master_dark,
        master_flat=master_flat,
        master_dark_flat=master_dark_flat,
    )
    source = image
    bias = master_bias
    dark = master_dark
    flat = master_flat
    dark_flat = master_dark_flat
    for name, reference in (
        ("master_bias", bias),
        ("master_dark", dark),
        ("master_flat", flat),
        ("master_dark_flat", dark_flat),
    ):
        if reference is not None:
            _require_shape(reference, name, source.shape)

    if calibration_type == "flat":
        reference = cast(Pixels, dark_flat if dark_flat is not None else bias)
        return np.subtract(source, reference)

    if dark is not None:
        corrected = np.subtract(source, dark)
        if not dark_contains_bias and bias is not None:
            np.subtract(corrected, bias, out=corrected)
    elif bias is not None:
        corrected = np.subtract(source, bias)
    else:
        corrected = source

    if flat is not None:
        corrected = _divide_by_flat(corrected, flat)
    return corrected


def execute(ctx: NodeContext) -> None:
    calibration_type: str = ctx[CALIBRATION_TYPE]
    dark_contains_bias: bool = ctx[DARK_CONTAINS_BIAS]
    bias_path: Path | None = ctx[MASTER_BIAS]
    dark_path: Path | None = ctx[MASTER_DARK]
    flat_path: Path | None = ctx[MASTER_FLAT]
    dark_flat_path: Path | None = ctx[MASTER_DARK_FLAT]
    original_size = ctx.geometry[IMAGE].original_size
    for field, path in (
        (MASTER_BIAS, bias_path),
        (MASTER_DARK, dark_path),
        (MASTER_FLAT, flat_path),
        (MASTER_DARK_FLAT, dark_flat_path),
    ):
        if path is not None and ctx.geometry[field].original_size != original_size:
            raise ValueError(
                f"Image Calibration {field.id} original dimensions {ctx.geometry[field].original_size} differ from image {original_size}"
            )

    pixels, header = ctx.env.load(ctx[IMAGE])
    bias = None if bias_path is None else ctx.env.load(bias_path)[0]
    dark = None if dark_path is None else ctx.env.load(dark_path)[0]
    flat = None if flat_path is None else ctx.env.load(flat_path)[0]
    dark_flat = None if dark_flat_path is None else ctx.env.load(dark_flat_path)[0]
    result = calibrate(
        pixels,
        calibration_type=calibration_type,
        master_bias=bias,
        master_dark=dark,
        master_flat=flat,
        master_dark_flat=dark_flat,
        dark_contains_bias=dark_contains_bias,
    )
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoImageCalibrationV2",
    title=Text("Image Calibration", "图像校准"),
    category=Text("Calibration", "校准"),
    description=Text(
        "Calibrate light frames with optional bias, dark, dark flat, and median-normalized master flat, or subtract bias/dark flat from flat frames.",
        "使用可选偏置场、暗场、平场暗场及中位数归一化主平场校准亮场，或从平场中扣除偏置场/平场暗场。",
    ),
    inputs=(IMAGE, MASTER_BIAS, MASTER_DARK, MASTER_FLAT, MASTER_DARK_FLAT),
    outputs=(RESULT,),
    parameters=(CALIBRATION_TYPE, DARK_CONTAINS_BIAS),
    components=(
        Select(CALIBRATION_TYPE, labels=(Text("Light", "亮场"), Text("Flat", "平场")), segmented=True),
        Toggle(DARK_CONTAINS_BIAS, visible_when=(CALIBRATION_TYPE, ("light",))),
        VIEW,
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
