"""Fill an entire image or a selected rectangular region with an ADU value."""

import json
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


def fill_command(mode, value, rectangle, info):
    if mode not in ("whole", "region") or type(value) is not int or not 0 <= value <= (255 if info.bitpix == 8 else 65535):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Fill value is outside the ADU range of the input image.")
    if mode == "whole":
        return f"fill {value}"
    if not isinstance(rectangle, (tuple, list)) or len(rectangle) != 4 or any(type(v) is not int for v in rectangle):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a rectangular fill region.")
    x, y, width, height = rectangle
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > info.width or y + height > info.height:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The fill region must fit inside the image.")
    return f"fill {value} {x} {y} {width} {height}"


def fill_image(runtime, software, image_path, scope_id, mode, value, rectangle, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    command = fill_command(mode, value, rectangle, info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        orientation = ("mirrorx -bottomup",) if mode == "region" and dict(info.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN" else ()
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", *orientation, command, "save result"), checkpoint, timeout=3600)
        output = work / "result.fit"
        output_info, _ = fits.inspect_fits(output)
        check_output(info, output_info)
        return publish_frame(scope, work, output, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class FillRegionNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Fill Image Region", category=COMMANDS["fill"].category,
                description="Fill an image or selected rectangle with a specified value.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To fill · File path", tooltip="Connect a single FITS image. All image channels are filled."),
                        io.Custom("ASTRO_CROP_RECT").Input("rectangle", display_name="Fill region", optional=True, tooltip="Select the rectangle to fill. Only used in Region mode."),
                        io.Combo.Input("mode", options=["whole", "region"], default="region", display_name="Fill area", tooltip="Choose where to replace pixels.\n\nWhole image: replace every pixel.\nRegion: replace pixels inside the selected rectangle.\n\nFilled details cannot be recovered from the result."),
                        io.Int.Input("value", default=0, min=0, max=65535, display_name="Fill value (ADU)", tooltip="Set the value written to every channel.\n\nHigher values produce brighter filled pixels. 8-bit input accepts 0–255; 16-bit input accepts 0–65535. For float images Siril writes this integer divided by 65535. The AstroPhoto initial value is 0."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Filled · File path", tooltip="Path of the filled FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, mode="region", value=0, rectangle="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            region = None
            if mode == "region":
                try:
                    region = json.loads(rectangle)
                except (TypeError, ValueError) as exc:
                    raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a fill region.") from exc
            storage = cls.storage()
            with storage.formal_processing:
                result = fill_image(storage, cls.runtime.processing_bundle.software, image_path,
                                    cls.result_scope(astrophoto_result_scope, "fill"), mode, value, region, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return FillRegionNode


DEFINITION = NodeDefinition("fill", "AstroPhotoSiril_fill", {
    "display_name": "图像区域填充", "description": "将整张图像或选定矩形区域填充为指定数值。",
    "inputs": {"image_path": {"name": "待填充 · 文件路径", "tooltip": "连接单张 FITS 图像，填充作用于全部通道。"},
               "rectangle": {"name": "填充区域", "tooltip": "选择要填充的矩形；仅区域模式使用。"},
               "mode": {"name": "填充范围", "tooltip": "选择替换像素的范围。\n\n整图：替换全部像素。\n区域：替换选定矩形内的像素。\n\n填充后无法从结果中恢复被覆盖的细节。"},
               "value": {"name": "填充值（ADU）", "tooltip": "设置写入各通道的数值。\n\n数值越高，填充区域越亮。8 位输入接受 0–255，16 位输入接受 0–65535；浮点图像写入该整数除以 65535。AstroPhoto 初始值为 0。"}},
    "outputs": {"0": {"name": "填充结果 · 文件路径", "tooltip": "填充后的 FITS 图像路径。"}},
}, load_node, {"id": "fill", "title": "Fill Image Region", "title_zh": "图像区域填充", "description": "Fill an image or selected rectangle with a specified value.", "description_zh": "将整张图像或选定矩形区域填充为指定数值。", "search_aliases": ["fill", "image fill", "图像区域填充"]})
