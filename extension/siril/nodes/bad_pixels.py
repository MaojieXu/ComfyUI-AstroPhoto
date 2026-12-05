"""Siril business node for bad pixel repair."""

import math
from pathlib import Path
from sys import float_info

from .. import processing
from .._dependencies import errors, fits, locations
from ..commands import Parameter
from ..node_definition import NodeDefinition
from ..session import quote
from ..stretch_common import check_finite

CFA_COSMETIC_PARAMETERS = (
    Parameter("cold_sigma", "Cold pixel threshold (σ)", 3.0, "Controls sensitivity when detecting abnormal dark pixels.\n\nIf dark spots remain, try lowering the threshold; if dark details are incorrectly repaired, try raising it.\n\nLower values generally detect more dark pixels but can also repair valid detail; higher values are more conservative but may miss bad pixels. Here 0 still performs detection; it does not disable correction as in dark-frame calibration.", 0),
    Parameter("hot_sigma", "Hot pixel threshold (σ)", 3.0, "Controls sensitivity when detecting abnormal bright pixels.\n\nIf bright spots remain, try lowering the threshold; if stars or bright details are incorrectly repaired, try raising it.\n\nLower values generally detect more bright pixels but can also repair stars and valid detail; higher values are more conservative but may miss bad pixels. Here 0 still performs detection; it does not disable correction as in dark-frame calibration.", 0),
)


def _check_cfa(info, image_type):
    if image_type == "CFA" and (info.channels != 1 or info.cfa_period != 2):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA correction requires a single-channel Bayer FITS image")


def _validate_output(original, result):
    if (original.width, original.height, original.channels) != (result.width, result.height, result.channels):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Bad-pixel output geometry does not match its input")


def repair_pixels(runtime, software, source_path, scope_id, batch, interrupted, *, image_type, cold_sigma, hot_sigma):
    if image_type not in {"Normal", "CFA"}:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Invalid image type")
    if not all(
        type(value) in (int, float) and math.isfinite(value) and value >= CFA_COSMETIC_PARAMETERS[0].minimum
        for value in (cold_sigma, hot_sigma)
    ):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    operation = "find_cosme_cfa" if image_type == "CFA" else "find_cosme"
    thresholds = f"{cold_sigma:.17g} {hot_sigma:.17g}"
    if batch:
        from ..batch import process_batch
        from .cropping import crop_frames
        from .._dependencies import paths
        from ..frame_identity import read_manifest

        source = paths.canonicalize_root(source_path)
        if not source.is_dir():
            raise errors.StorageError("SOURCE_NOT_FOUND")
        identified = read_manifest(source) is not None
        if identified:
            if image_type != "Normal":
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "CFA position planes require Normal image type")

        def prepare(_frame, info):
            _check_cfa(info, image_type)
            return ()

        (path,), report = process_batch(
            runtime, software, source, scope_id, interrupted,
            f"seq{operation} src {thresholds} -prefix=cc_", (("folder_result", "cc_"),),
            frames=crop_frames(source) if identified else None, propagate_cfa_identity=identified,
            prepare_frame=prepare, validate_output=_validate_output, validate_file=check_finite,
            group_key=lambda _path, info: (info.width, info.height, info.channels, info.cfa_period),
        )
        return path, report
    _, source = locations.resolve_input(runtime, source_path)
    original, _ = fits.inspect_fits(source)
    _check_cfa(original, image_type)
    cli, checkpoint = processing.script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with processing.prepare_result(scope) as directory:
        work = Path(directory)
        processing.run_script(cli, work, work, (f"load {quote(source.as_posix())}", f"{operation} {thresholds}", "save result"),
                              checkpoint, timeout=3600)
        result = work / "result.fit"
        output, _ = fits.inspect_fits(result)
        _validate_output(original, output)
        check_finite(result)
        return processing.publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode, StorageError

    class SirilBadPixelRepairNode(SirilNode):
        command = COMMANDS["find_cosme"]

        @classmethod
        def define_schema(cls):
            fields = [
                io.Float.Input(
                    p.name,
                    display_name=p.label,
                    default=p.default,
                    min=p.minimum,
                    max=float_info.max,
                    step=0.01,
                    round=False,
                    tooltip=p.help,
                )
                for p in CFA_COSMETIC_PARAMETERS
            ]
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Repair Bad Pixels",
                category=COMMANDS["find_cosme"].category,
                description="Detect and repair bad pixels in a single image or batch.",
                search_aliases=["bad pixels", "cosmetic correction", "坏像素修复", "坏点修复"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To repair · File path", optional=True, tooltip='Connect one image to repair; use either this input or a folder.'),
                    FolderPath.Input("folder_path", display_name="To repair · Folder path", optional=True, tooltip='Connect a folder to repair a group of images; use either this input or a single file.'),
                    io.Combo.Input("image_type", options=["Normal", "CFA"], default="Normal", display_name="Image type", tooltip='Choose the current image data type:\n\nNormal: Monochrome images or color images that have already been demosaiced.\nCFA: Camera CFA images that have not yet been demosaiced. Repair takes the color filter array pattern into account.'),
                    *fields,
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="image_result", display_name="Repaired · File path", tooltip="Path of the repaired image; available for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Repaired · Folder path", tooltip="Folder containing repaired images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_type, cold_sigma, hot_sigma, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one single file or batch folder")
            owner = cls.result_scope(astrophoto_result_scope, "bad-pixel")
            storage = cls.storage()
            with storage.formal_processing:
                result = repair_pixels(
                    storage,
                    cls.runtime.processing_bundle.software,
                    image_path or folder_path,
                    owner,
                    bool(folder_path),
                    throw_exception_if_processing_interrupted,
                    image_type=image_type,
                    cold_sigma=cold_sigma,
                    hot_sigma=hot_sigma,
                )
            if folder_path:
                path, report = result
                return cls.path_output(None, path, ui={"astrophoto_batch": [report]})
            return cls.path_output(result, None)

    return SirilBadPixelRepairNode


DEFINITION = NodeDefinition(
    "find_cosme",
    "AstroPhotoSirilBadPixelRepair",
    {
        "display_name": "坏像素修复",
        "description": "检测并修复单张或批量图像中的坏像素。",
        "inputs": {
            "image_path": {"name": "待修复 · 文件路径", "tooltip": "只修复一张图像时连接这里；与文件夹路径二选一。"},
            "folder_path": {"name": "待修复 · 文件夹路径", "tooltip": "修复一组图像时连接这里；与文件路径二选一。"},
            "image_type": {"name": "图像类型", "tooltip": "选择图像当前的数据类型：\n\n普通：单通道图像，或已经去马赛克的彩色图像。\nCFA：尚未去马赛克的相机原始 CFA 图像。修复时会考虑滤镜阵列排列。"},
            "cold_sigma": {"name": "暗坏像素阈值 (σ)", "tooltip": "控制异常暗点的检测灵敏度。\n\n仍有暗点时，可尝试降低阈值；暗部细节被误修时，可尝试提高阈值。\n\n阈值越小，通常检测到的暗点越多，也更容易误修细节；阈值越大则更保守，但可能遗漏坏像素。这里的 0 仍会检测，不同于校准暗场修复中表示关闭的 0。"},
            "hot_sigma": {"name": "亮坏像素阈值 (σ)", "tooltip": "控制异常亮点的检测灵敏度。\n\n仍有亮点时，可尝试降低阈值；星点或亮部细节被误修时，可尝试提高阈值。\n\n阈值越小，通常检测到的亮点越多，也更容易误修星点和细节；阈值越大则更保守，但可能遗漏坏像素。这里的 0 仍会检测，不同于校准暗场修复中表示关闭的 0。"},
        },
        "outputs": {"0": {"name": "修复结果 · 文件路径", "tooltip": "修复后图像的文件路径；输入文件时可用。"}, "1": {"name": "修复结果 · 文件夹路径", "tooltip": "包含修复后图像的文件夹路径；输入文件夹时可用。"}},
    },
    load_node,
    {
        "id": "bad_pixel_repair",
        "title": "Repair Bad Pixels",
        "title_zh": "坏像素修复",
        "description": "Detect and repair bad pixels in a single image or batch.",
        "description_zh": "检测并修复单张或批量图像中的坏像素。",
        "usage": "",
        "requires": [],
        "search_aliases": ["bad pixels", "cosmetic correction", "坏像素修复", "坏点修复"],
    },
)
