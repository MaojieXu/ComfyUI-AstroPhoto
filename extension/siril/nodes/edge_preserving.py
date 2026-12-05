"""Siril edge-preserving bilateral and guided filters."""

import math
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite

MODES = ("bilateral", "guided")
MIN_POSITIVE = 5e-324


def epf_command(mode="bilateral", diameter=0, intensity=11.0, spatial=11.0, modulation=1.0, guide=None):
    try:
        finite = all(type(value) in (int, float) and math.isfinite(value) for value in (intensity, spatial, modulation))
    except OverflowError:
        finite = False
    if (mode not in MODES or type(diameter) is not int or not 0 <= diameter <= 20 or not finite
            or not 0 < intensity <= 65535 or not 0 < spatial <= 32 or not 0 < modulation <= 1
            or (guide and mode != "guided")):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid edge-preserving filter parameters")
    args = ["epf"]
    if mode == "guided":
        args.append("-guided")
    args.extend((f"-d={diameter}", f"-si={intensity:.17g}"))
    if mode == "bilateral":
        args.append(f"-ss={spatial:.17g}")
    args.append(f"-mod={modulation:.17g}")
    if guide:
        args.append(quote("-guideimage=" + Path(guide).as_posix()))
    return " ".join(args)


def inspect_inputs(source, guide=None, mode="bilateral"):
    """Reject incompatible guidance before it can crash the Siril process."""
    info, _ = fits.inspect_fits(Path(source))
    if guide:
        if mode != "guided":
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "A guide image requires guided mode")
        other, _ = fits.inspect_fits(Path(guide))
        if (info.width, info.height) != (other.width, other.height):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "The guide image dimensions must match the input")
        if info.channels == 1 and other.channels == 3:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "An RGB guide cannot be used with a mono input")
    return info


def filter_image(runtime, software, image_path, guide_path, scope_id, interrupted, **values):
    _, source = locations.resolve_input(runtime, image_path)
    guide = locations.resolve_input(runtime, guide_path)[1] if guide_path and values.get("mode", "bilateral") == "guided" else None
    info = inspect_inputs(source, guide, values.get("mode", "bilateral"))
    command = epf_command(**values, guide=guide)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command, "save result"),
                   checkpoint, timeout=3600)
        result = work / "result.fit"
        output, _ = fits.inspect_fits(result)
        check_output(info, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Reduce noise using a bilateral or guided edge-preserving filter."
DESCRIPTION_ZH = "使用双边或引导滤波减少噪声，同时尽可能保留边缘。"
ALIASES = ["epf", "edge preserving filter", "保边滤波"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class EdgePreservingNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Edge-Preserving Filter",
                category=COMMANDS["epf"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To filter · File path", tooltip="Connect the image to filter."),
                    ImagePath.Input("guide_path", display_name="Guide image · File path", optional=True,
                        tooltip="Connect an optional image with matching dimensions for Guided mode. An RGB guide cannot be used with a mono input. Leave unconnected to use the input itself. Bilateral mode ignores this connection."),
                    io.Combo.Input("mode", options=list(MODES), default="bilateral", display_name="Filter type",
                        tooltip="Choose an edge-preserving filter.\n\nBilateral: smooth using spatial and intensity differences.\nGuided: use the input or a guide image to determine local structure."),
                    io.Int.Input("diameter", default=0, min=0, max=20, display_name="Diameter",
                        tooltip="Control the neighborhood size.\n\nIncrease to smooth over a wider area; decrease to retain local detail. Larger values may be slower.\n\n0 selects an automatic diameter for Bilateral; Siril uses 5 for Guided."),
                    io.Float.Input("intensity", default=11.0, min=MIN_POSITIVE, max=65535.0, step=.1, round=False,
                        display_name="Intensity sigma", tooltip="Control how strongly intensity differences affect filtering.\n\nIncrease when noise remains; decrease if edges or detail soften. Higher values generally smooth across larger intensity differences and may lose detail."),
                    io.Float.Input("spatial", default=11.0, min=MIN_POSITIVE, max=32.0, step=.1, round=False,
                        display_name="Spatial sigma", tooltip="Control the spatial range of the Bilateral filter.\n\nIncrease for a wider smoothing range; decrease to retain smaller structures. Larger values may take longer.\n\nOnly used in Bilateral mode."),
                    io.Float.Input("modulation", default=1.0, min=MIN_POSITIVE, max=1.0, step=.01, round=False,
                        display_name="Filter amount", tooltip="Control how much filtered result is mixed into the original.\n\nIncrease if noise remains; decrease if details are softened. Lower values retain more of the original; 1 applies the full result. Siril requires a value greater than 0."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Filtered · File path", tooltip="Path of the filtered image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, guide_path="", mode="bilateral", diameter=0, intensity=11.0,
                    spatial=11.0, modulation=1.0, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = filter_image(storage, cls.runtime.processing_bundle.software, image_path, guide_path,
                    cls.result_scope(astrophoto_result_scope, "edge-preserving"), throw_exception_if_processing_interrupted,
                    mode=mode, diameter=diameter, intensity=intensity, spatial=spatial, modulation=modulation)
            return cls.path_output(result)

    return EdgePreservingNode


DEFINITION = NodeDefinition("epf", "AstroPhotoSiril_epf", {
    "display_name": "保边滤波", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待滤波 · 文件路径", "tooltip": "连接需要滤波的图像。"},
        "guide_path": {"name": "引导图 · 文件路径", "tooltip": "引导模式下可选连接尺寸相同的引导图。单通道输入不能使用 RGB 引导图。不连接时使用输入图自身引导。双边模式忽略此连线。"},
        "mode": {"name": "滤波方式", "tooltip": "选择保边滤波方式。\n\n双边：根据空间距离和强度差异平滑。\n引导：使用输入图或引导图确定局部结构。"},
        "diameter": {"name": "滤波直径", "tooltip": "控制邻域大小。\n\n需要更大范围平滑时可提高，细节变模糊时可降低。值越大通常需要更多计算，也可能损失细节。\n\n0 在双边模式自动确定直径；在引导模式 Siril 使用 5。"},
        "intensity": {"name": "强度 Sigma", "tooltip": "控制强度差异对滤波的影响。\n\n噪声仍明显时可提高；边缘或细节变软时可降低。值越大通常平滑更大的强度差，但可能损失细节。"},
        "spatial": {"name": "空间 Sigma", "tooltip": "控制双边滤波的空间范围。\n\n需要更大范围平滑时可提高；需要保留小尺度结构时可降低。较大值可能需要更多计算。\n\n仅双边模式使用。"},
        "modulation": {"name": "滤波比例", "tooltip": "控制滤波结果混入原图的比例。\n\n噪声仍明显时可提高；细节变软时可降低。值越小保留更多原图，1 使用完整滤波结果。Siril 要求该值大于 0。"},
    },
    "outputs": {"0": {"name": "滤波结果 · 文件路径", "tooltip": "滤波后图像的文件路径。"}},
}, load_node, {"title": "Edge-Preserving Filter", "title_zh": "保边滤波", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
