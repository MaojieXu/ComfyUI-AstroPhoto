"""Copy or clear an existing WCS solution without modifying image pixels."""

from pathlib import Path

from .._dependencies import errors, fits, manager, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote

MODES = ("copy", "clear")


def _read_image(path, *, reference=False, with_wcs=True):
    from astropy.io import fits as astrofits
    from astropy.wcs import WCS

    try:
        with astrofits.open(path, memmap=False) as hdus:
            index, image = fits.image_hdu(hdus)
            if reference and index != 0:
                raise errors.StorageError("FITS_INVALID", "The WCS reference must be in the primary FITS image")
            return image.data.copy(), WCS(image.header).celestial if with_wcs else None
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("FITS_INVALID", "Cannot read FITS image and WCS") from exc


def verify_result(source, result, reference, *, mode, flip=False):
    import numpy as np

    original, _ = _read_image(source, with_wcs=False)
    pixels, output_wcs = _read_image(result)
    if pixels.shape != original.shape or not np.array_equal(pixels, original, equal_nan=True):
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "WCS editing changed image pixels")
    if mode == "clear":
        if output_wcs.has_celestial:
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "The output still has a celestial WCS")
        return
    reference_pixels, reference_wcs = _read_image(reference, reference=True)
    if reference_pixels.shape[-2:] != original.shape[-2:] or not reference_wcs.has_celestial or not output_wcs.has_celestial:
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Reference and output require matching image dimensions and valid WCS")
    height, width = original.shape[-2:]
    points = np.array([[0., 0.], [width - 1., 0.], [0., height - 1.],
                       [width - 1., height - 1.], [(width - 1.) / 2., (height - 1.) / 2.]])
    source_points = points.copy()
    if flip:
        source_points[:, 1] = height - 1. - source_points[:, 1]
    try:
        actual = np.asarray(output_wcs.all_pix2world(points, 0), dtype=float)
        expected = np.asarray(reference_wcs.all_pix2world(source_points, 0), dtype=float)
        delta = actual - expected
        delta[:, 0] = (delta[:, 0] + 180.) % 360. - 180.
        if not np.isfinite(actual).all() or not np.isfinite(expected).all() or np.max(np.abs(delta)) > 1e-7:
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Copied WCS does not match the reference solution")
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Cannot verify copied WCS") from exc


def edit_wcs(runtime, software, image_path, reference_path, scope_id, interrupted, *, mode="copy", flip=False):
    if mode not in MODES or type(flip) is not bool or (mode == "copy" and not reference_path):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a WCS action and connect its required reference")
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        reference = None
        command = "addwcs"
        if mode == "copy":
            _, source_reference = locations.resolve_input(runtime, reference_path)
            ref_info, _ = fits.inspect_fits(source_reference)
            if (ref_info.width, ref_info.height) != (original.width, original.height):
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Reference and target dimensions must match")
            reference = work / "reference.fit"
            manager.stage_copy(source_reference, reference, manager.fingerprint(manager.source_stat(source_reference)),
                               checkpoint, checksum=True)
            _, wcs = _read_image(reference, reference=True)
            if not wcs.has_celestial:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Reference does not contain a celestial WCS")
            command += " " + quote(reference.as_posix()) + (" -flip" if flip else "")
        log = run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command, "save result"),
                         checkpoint, timeout=3600)
        if mode == "copy" and "WCS solution loaded from" not in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not report loading the WCS solution")
        if mode == "clear" and not any(text in log for text in ("WCS solution removed", "nothing to remove")):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not report removing the WCS solution")
        result = work / "result.fit"
        verify_result(source, result, reference, mode=mode, flip=flip)
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Copy a compatible WCS solution from another FITS image or clear the current solution."
DESCRIPTION_ZH = "从参考 FITS 图像复制 WCS 解，或清除当前解。"
ALIASES = ["addwcs", "WCS", "WCS 解复制或清除"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class WcsEditNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Copy or Clear WCS",
                category=COMMANDS["addwcs"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="Target · File path", tooltip="Connect the image whose WCS solution will be changed."),
                    ImagePath.Input("reference_path", display_name="Reference WCS · File path", optional=True,
                        tooltip="Connect a plate-solved FITS image for Copy mode. It must correspond to the same pixels and geometry; matching dimensions alone do not prove alignment."),
                    io.Combo.Input("mode", options=list(MODES), default="copy", display_name="Action",
                        tooltip="Choose how to edit the WCS.\n\nCopy: replace the target WCS with the reference solution.\nClear: remove the target's WCS solution."),
                    io.Boolean.Input("flip", default=False, display_name="Flip WCS vertically",
                        tooltip="Control whether to flip the copied coordinate solution vertically.\n\nOn: use when the reference solution has the opposite vertical row order.\nOff: copy the solution as-is.\n\nOnly used for Copy; image pixels are not flipped."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="WCS result · File path",
                    tooltip="Image with copied or cleared WCS; pixels are unchanged.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, reference_path="", mode="copy", flip=False, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = edit_wcs(storage, cls.runtime.processing_bundle.software, image_path, reference_path,
                    cls.result_scope(astrophoto_result_scope, "wcs-edit"), throw_exception_if_processing_interrupted,
                    mode=mode, flip=flip)
            return cls.path_output(result)

    return WcsEditNode


DEFINITION = NodeDefinition("addwcs", "AstroPhotoSiril_addwcs", {
    "display_name": "WCS 解复制或清除", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "目标 · 文件路径", "tooltip": "连接需要修改 WCS 解的目标图像。"},
        "reference_path": {"name": "参考 WCS · 文件路径", "tooltip": "复制模式连接已解析的 FITS 图像。参考图和目标图必须像素位置及几何一致；尺寸相同不能证明已经对齐。"},
        "mode": {"name": "操作方式", "tooltip": "选择 WCS 修改方式。\n\n复制：用参考解替换目标的 WCS 解。\n清除：移除目标的 WCS 解。"},
        "flip": {"name": "垂直翻转 WCS", "tooltip": "控制是否垂直翻转复制的坐标解。\n\n开启：用于参考解与目标的垂直行序相反。\n关闭：直接复制参考解。\n\n仅复制模式使用；不会翻转图像像素。"},
    },
    "outputs": {"0": {"name": "WCS 结果 · 文件路径", "tooltip": "复制或清除 WCS 后的图像，像素保持不变。"}},
}, load_node, {"title": "Copy or Clear WCS", "title_zh": "WCS 解复制或清除", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
