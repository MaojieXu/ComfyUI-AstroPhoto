"""Export one FITS image to a durable ComfyUI output file."""

import logging
import os
import tempfile
from pathlib import Path
from uuid import uuid4

from .._dependencies import config, errors, fits as frame_io, manager, paths, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import _relative_name, quote

logger = logging.getLogger(__name__)
FORMATS = ("fits", "png", "jpeg", "tiff", "bmp", "pnm", "jxl")
DESCRIPTION = "Save one FITS image to the ComfyUI output folder without automatic stretching."
DESCRIPTION_ZH = "将一张 FITS 图像导出到 ComfyUI 输出文件夹，不自动拉伸。"
HELP = {
    "format": "Choose the exported image format.\n\nFITS: retain scientific image data.\nPNG: lossless integer image.\nJPEG: 8-bit lossy image.\nTIFF: 8-bit, 16-bit or 32-bit image.\nBMP: 8-bit image.\nPNM: 16-bit PGM or PPM image.\nJPEG XL: uses Siril's fixed quality in version 1.4.5.\n\nNo automatic stretch is applied; linear images may appear dark.",
    "filename": "Set the exported file's base name.\n\nThe output goes to the ComfyUI output folder. A unique identifier and the format extension are added; existing files are not overwritten.",
    "tiff_depth": "Choose the bit depth for TIFF output.\n\n8-bit and 16-bit use integer samples and can lose precision.\n32-bit uses floating-point samples.\n\nOnly used for TIFF.",
    "astro": "Control whether to include Astro-TIFF metadata.\n\nOn: include astronomical image metadata.\nOff: write a standard TIFF.\n\nOnly used for TIFF; application compatibility varies.",
    "deflate": "Control TIFF compression.\n\nOn: use deflate compression.\nOff: write uncompressed TIFF.\n\nOnly used for TIFF.",
    "jpeg_quality": "Control JPEG quality.\n\nA lower value usually produces a smaller file with more visible compression loss; a higher value typically preserves more detail.\n\nOnly used for JPEG. Siril accepts 10–100 and defaults to 100.",
    "checksum": "Control FITS checksum keywords.\n\nOn: add CHECKSUM and DATASUM.\nOff: do not request checksums.\n\nOnly used for FITS.",
    "jxl_effort": "Control JPEG XL compression effort.\n\nHigher values can take longer for limited size benefit.\n\nOnly used for JPEG XL; Siril accepts 1–9 and defaults to 7. Siril 1.4.5 ignores the supplied quality parameter, so it is not offered here.",
    "jxl_8bit": "Control JPEG XL sample depth.\n\nOn: force 8-bit output.\nOff: use Siril's normal output depth.\n\nOnly used for JPEG XL.",
}
HELP_ZH = {
    "format": "选择导出图像的格式。\n\nFITS：保留科学图像数据。\nPNG：无损整数图像。\nJPEG：8 位有损图像。\nTIFF：8 位、16 位或 32 位图像。\nBMP：8 位图像。\nPNM：16 位 PGM 或 PPM 图像。\nJPEG XL：Siril 1.4.5 使用固定质量。\n\n不会自动拉伸；线性图像可能看起来较暗。",
    "filename": "设置导出文件的基本名称。\n\n结果保存到 ComfyUI 输出文件夹，并自动添加唯一标识和格式扩展名；不会覆盖现有文件。",
    "tiff_depth": "选择 TIFF 输出位深。\n\n8 位和 16 位使用整数，可能损失精度。\n32 位使用浮点数。\n\n仅 TIFF 使用。",
    "astro": "控制是否加入 Astro-TIFF 元数据。\n\n开启：加入天文图像元数据。\n关闭：写入普通 TIFF。\n\n仅 TIFF 使用；不同应用的兼容性可能不同。",
    "deflate": "控制 TIFF 压缩。\n\n开启：使用 deflate 压缩。\n关闭：输出未压缩 TIFF。\n\n仅 TIFF 使用。",
    "jpeg_quality": "控制 JPEG 质量。\n\n数值较低通常文件更小但压缩失真更明显；数值较高通常保留更多细节。\n\n仅 JPEG 使用；Siril 接受 10–100，默认 100。",
    "checksum": "控制 FITS 校验和关键字。\n\n开启：写入 CHECKSUM 和 DATASUM。\n关闭：不请求写入校验和。\n\n仅 FITS 使用。",
    "jxl_effort": "控制 JPEG XL 压缩工作量。\n\n数值较高可能耗时更长，但文件尺寸收益有限。\n\n仅 JPEG XL 使用；Siril 接受 1–9，默认 7。Siril 1.4.5 会忽略传入的质量参数，因此此处不提供该参数。",
    "jxl_8bit": "控制 JPEG XL 的输出位深。\n\n开启：强制输出 8 位。\n关闭：使用 Siril 的正常输出位深。\n\n仅 JPEG XL 使用。",
}


def export_command(*, format="fits", tiff_depth="16", astro=False, deflate=False, jpeg_quality=100,
                   checksum=False, jxl_effort=7, jxl_8bit=False):
    if format not in FORMATS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a supported export format.")
    if format == "fits":
        if type(checksum) is not bool:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        return None, ".fit"
    if format == "tiff":
        if tiff_depth not in ("8", "16", "32") or type(astro) is not bool or type(deflate) is not bool:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        command = {"8": "savetif8", "16": "savetif", "32": "savetif32"}[tiff_depth]
        return f"{command} exported" + (" -astro" if astro else "") + (" -deflate" if deflate else ""), ".tif"
    if format == "jpeg":
        if type(jpeg_quality) is not int or not 10 <= jpeg_quality <= 100:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        return f"savejpg exported {jpeg_quality}", ".jpg"
    if format == "jxl":
        if type(jxl_effort) is not int or not 1 <= jxl_effort <= 9 or type(jxl_8bit) is not bool:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        return f"savejxl exported -effort={jxl_effort}" + (" -8bit" if jxl_8bit else ""), ".jxl"
    return {"png": ("savepng exported", ".png"), "bmp": ("savebmp exported", ".bmp"),
            "pnm": ("savepnm exported", None)}[format]


def _signature(path, image_format):
    if not path.is_file() or path.stat().st_size == 0:
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce an export file.")
    with path.open("rb") as source:
        header = source.read(16)
    signatures = {"fits": (b"SIMPLE  =",), "png": (b"\x89PNG\r\n\x1a\n",), "jpeg": (b"\xff\xd8\xff",),
                  "tiff": (b"II*\x00", b"MM\x00*"), "bmp": (b"BM",), "pnm": (b"P5", b"P6"),
                  "jxl": (b"\xff\x0a", b"\x00\x00\x00\x0cJXL \r\n\x87\n")}
    if not header.startswith(signatures[image_format]):
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "The exported file has an unexpected format.")
    if image_format == "fits":
        frame_io.inspect_fits(path)


def export_image(runtime, software, image_path, output_directory, filename, scope_id, interrupted, **values):
    _relative_name(filename)
    if len(filename) > 128:
        raise errors.StorageError("INVALID_STORAGE_PATH", "The export name is too long.")
    command, suffix = export_command(**values)
    image_format = values.get("format", "fits")
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = frame_io.inspect_fits(source)
    if info.channels not in (1, 3):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Export requires a monochrome or RGB image.")
    if image_format == "pnm":
        suffix = ".pgm" if info.channels == 1 else ".ppm"
    output = paths.checked_path(Path(output_directory))
    if not output.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND", "The ComfyUI output folder is unavailable.")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    operation_id = uuid4().hex
    destination = output / f"{filename}_{operation_id}{suffix}"
    staging = None
    try:
        # Clean the node work directory before the durable rename. Its cleanup
        # can fail on Windows and must not turn a committed export into a retry.
        with prepare_result(scope) as directory:
            work = Path(directory)
            result = work / f"exported{suffix}"
            if image_format == "fits":
                manager.stage_copy(source, result, list(info.revision), checkpoint)
                if values.get("checksum"):
                    from astropy.io import fits

                    with fits.open(result, mode="update", memmap=False, do_not_scale_image_data=True) as hdus:
                        for hdu in hdus:
                            hdu.add_checksum()
                            checkpoint()
            else:
                run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command), checkpoint, timeout=3600)
            _signature(result, image_format)
            fd, temp_name = tempfile.mkstemp(prefix=".astrophoto-export-", suffix=suffix, dir=output)
            staging = Path(temp_name)
            with os.fdopen(fd, "wb") as target, result.open("rb") as src:
                while block := src.read(1024 * 1024):
                    checkpoint()
                    target.write(block)
                target.flush()
                os.fsync(target.fileno())
            _signature(staging, image_format)
        checkpoint()
        try:
            paths.rename_noreplace(staging, destination)
        except FileExistsError:
            # An already existing target was never ours to replace.
            raise errors.StorageError("OBJECT_CONFLICT", "An export with this name already exists.") from None
        except OSError as exc:
            # An operating-system error may occur after the name became visible.
            # The caller must investigate this operation rather than rerun it.
            if destination.exists():
                raise errors.StorageError("EXPORT_COMMIT_UNCERTAIN", "The export may have been published; check the destination before retrying.", details={"operation_id": operation_id}) from exc
            raise
        staging = None
        try:
            config.sync_directory(output)
        except OSError as exc:
            # Existence and matching bytes cannot prove the directory entry was
            # durably synced. Expose the committed path; never retry the rename.
            raise errors.StorageError("EXPORT_COMMIT_UNCERTAIN", "The export was published but its durability is unconfirmed.", details={"operation_id": operation_id}) from exc
        return str(destination)
    finally:
        if staging is not None:
            try:
                staging.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove unfinished export staging file %s", staging, exc_info=True)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class ImageExportNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Export Image", category=COMMANDS["save"].category,
                description=DESCRIPTION, search_aliases=["save", "export image", "导出图像"], inputs=[
                    ImagePath.Input("image_path", display_name="To export · File path", tooltip="Connect one monochrome or RGB FITS image."),
                    io.Combo.Input("format", options=list(FORMATS), default="fits", display_name="Format", tooltip=HELP["format"]),
                    io.String.Input("filename", default="astrophoto", display_name="File name", tooltip=HELP["filename"]),
                    io.Combo.Input("tiff_depth", options=["8", "16", "32"], default="16", display_name="TIFF bit depth", tooltip=HELP["tiff_depth"]),
                    io.Boolean.Input("astro", default=False, display_name="Astro-TIFF metadata", tooltip=HELP["astro"]),
                    io.Boolean.Input("deflate", default=False, display_name="TIFF compression", tooltip=HELP["deflate"]),
                    io.Int.Input("jpeg_quality", default=100, min=10, max=100, display_name="JPEG quality", tooltip=HELP["jpeg_quality"]),
                    io.Boolean.Input("checksum", default=False, display_name="FITS checksum", tooltip=HELP["checksum"]),
                    io.Int.Input("jxl_effort", default=7, min=1, max=9, display_name="JPEG XL effort", tooltip=HELP["jxl_effort"]),
                    io.Boolean.Input("jxl_8bit", default=False, display_name="JPEG XL 8-bit", tooltip=HELP["jxl_8bit"]),
                    cls.scope_input(),
                ], outputs=[io.String.Output(id="export_path", display_name="Exported file path", tooltip="Absolute path of the exported file in the ComfyUI output folder.")],
                hidden=[io.Hidden.unique_id], is_output_node=True, not_idempotent=True)

        @classmethod
        def execute(cls, image_path, filename="astrophoto", astrophoto_result_scope="", **values):
            import folder_paths
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = export_image(storage, cls.runtime.processing_bundle.software, image_path,
                    folder_paths.get_output_directory(), filename, cls.result_scope(astrophoto_result_scope, "export"),
                    throw_exception_if_processing_interrupted, **values)
            return io.NodeOutput(result, ui={"text": [result]})

    return ImageExportNode


LABELS_ZH = {"format": "格式", "filename": "文件名称", "tiff_depth": "TIFF 位深", "astro": "Astro-TIFF 元数据",
             "deflate": "TIFF 压缩", "jpeg_quality": "JPEG 质量", "checksum": "FITS 校验和",
             "jxl_effort": "JPEG XL 压缩工作量", "jxl_8bit": "JPEG XL 8 位"}
DEFINITION = NodeDefinition("save", "AstroPhotoSiril_export", {
    "display_name": "导出图像", "description": DESCRIPTION_ZH,
    "inputs": {"image_path": {"name": "待导出 · 文件路径", "tooltip": "连接一张单色或 RGB FITS 图像。"},
               **{key: {"name": name, "tooltip": HELP_ZH[key]} for key, name in LABELS_ZH.items()}},
    "outputs": {"0": {"name": "导出文件路径", "tooltip": "ComfyUI 输出文件夹中导出文件的绝对路径。"}},
}, load_node, {"id": "save", "title": "Export Image", "title_zh": "导出图像", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [], "search_aliases": ["save", "export image", "导出图像"]})
