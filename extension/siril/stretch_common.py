"""Shared Siril GHT-family command validation and native execution."""

import math
from pathlib import Path

from ._dependencies import errors, fits, paths, locations
from .processing import check_output, prepare_result, publish_frame, run_script, script_target
from .session import quote

DIRECTIONS = ("forward", "inverse")
COLORS = ("independent", "human", "even", "saturation")
CHANNELS = ("all", "R", "G", "B", "RG", "RB", "GB")
CLIPS = ("rgbblend", "clip", "rescale", "globalrescale")
MIN_STRENGTH = 1.401298464324817e-45


def stretch_command(kind, direction="forward", strength=1.0, shadows=0.0, pivot=0.0,
                    highlights=1.0, color="independent", channels="all", clip="rgbblend", *,
                    shape=None, batch=False):
    numeric = (strength, shadows, pivot, highlights) + (() if shape is None else (shape,))
    try:
        valid = all(type(value) in (int, float) and math.isfinite(value) for value in numeric)
    except OverflowError:
        valid = False
    if (not valid or kind not in {"ght", "modasinh"} or (kind == "ght") != (shape is not None)
            or direction not in DIRECTIONS or color not in COLORS or channels not in CHANNELS
            or clip not in CLIPS or not MIN_STRENGTH <= strength <= 10
            or (shape is not None and not 0 <= shape <= 15) or not 0 <= shadows <= pivot <= highlights <= 1
            or (color == "saturation" and channels != "all")):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid stretch parameters")
    name = kind if direction == "forward" else f"inv{kind}"
    command = f"seq{name} src" if batch else name
    args = [command, f"-D={strength:.17g}"]
    if shape is not None:
        args.append(f"-B={shape:.17g}")
    args.extend((f"-LP={shadows:.17g}", f"-SP={pivot:.17g}", f"-HP={highlights:.17g}", f"-clipmode={clip}"))
    args.append("-sat" if color == "saturation" else f"-{color}")
    if channels != "all":
        args.append(channels)
    return " ".join(args)


def check_input(info, color):
    if color == "saturation" and info.channels != 3:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Saturation stretch requires an RGB image")


def check_finite(path):
    import numpy as np
    from astropy.io import fits as astrofits

    with astrofits.open(path, mode="readonly", memmap=False, do_not_scale_image_data=True) as hdus:
        _, hdu = fits.image_hdu(hdus)
        pixels = hdu.data
        for row in range(0, pixels.shape[-2], 64):
            if not np.isfinite(pixels[..., row:row + 64, :]).all():
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Stretch output contains non-finite pixels")
        del pixels


def stretch_image(runtime, software, image_path, scope_id, interrupted, command, color):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    check_input(original, color)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


def stretch_batch(runtime, software, folder_path, scope_id, interrupted, command, color):
    from .batch import process_batch
    from .nodes.cropping import crop_frames
    from .frame_identity import read_manifest

    source = paths.canonicalize_root(folder_path)
    if not source.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    identified = read_manifest(source) is not None

    def prepare_frame(_frame, info):
        check_input(info, color)
        return ()

    def validate_output(original, result):
        if (original.width, original.height, original.channels) != (result.width, result.height, result.channels):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected output dimensions or channel count")

    (output,), report = process_batch(runtime, software, source, scope_id, interrupted, command,
        (("folder_result", "stretch_"),), prepare_frame=prepare_frame,
        validate_output=validate_output, validate_file=check_finite,
        frames=crop_frames(source) if identified else None, propagate_cfa_identity=identified,
        group_key=lambda _, info: (info.width, info.height, info.channels))
    return output, report
