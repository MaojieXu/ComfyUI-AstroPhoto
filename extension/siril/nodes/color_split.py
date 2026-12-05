"""Split one RGB image into three color-model components."""

from pathlib import Path

from .._dependencies import errors, fits as frame_io, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote


MODELS = ("rgb", "hsl", "hsv", "lab")
DEFAULT_MODEL = "rgb"
PORTS = ("component_1", "component_2", "component_3")
DESCRIPTION = "Split one RGB image into three components of the selected color model."
DESCRIPTION_ZH = "将一张 RGB 彩色图像拆分为所选色彩模型的三个分量。"
MODEL_HELP = (
    "Choose the color model used to split the image.\n\n"
    "RGB: output red, green and blue; use these for separate processing or RGB composition.\n"
    "HSL: output hue, saturation and lightness.\n"
    "HSV: output hue, saturation and value.\n"
    "CieLAB: output L*, a* and b*. Siril 1.4.5 assumes sRGB for this conversion. "
    "Integer and floating-point outputs use different encodings.\n\n"
    "The three outputs follow the selected model's component order. "
    "Non-RGB components cannot be used directly as RGB channels. The input must be RGB."
)
MODEL_HELP_ZH = (
    "选择拆分图像使用的色彩模型。\n\n"
    "RGB：输出红、绿、蓝分量，可分别处理或用于 RGB 合成。\n"
    "HSL：输出色相、饱和度和亮度分量。\n"
    "HSV：输出色相、饱和度和明度分量。\n"
    "CieLAB：输出 L*、a*、b* 分量。Siril 1.4.5 按 sRGB 假设进行转换；整数与浮点输出的编码不同。\n\n"
    "三个输出依次对应所选模型的分量；非 RGB 分量不能直接作为 RGB 通道合成。输入必须是 RGB 图像。"
)


def split_color(runtime, software, source_path, scope_id, interrupted, *, model=DEFAULT_MODEL):
    if model not in MODELS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a supported color model.")
    _, source = locations.resolve_input(runtime, source_path)
    source_info, _ = frame_io.inspect_fits(source)
    if source_info.channels != 3:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect a three-channel RGB image.")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        command = "split component_1 component_2 component_3"
        if model != "rgb":
            command += f" -{model}"
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command), checkpoint, timeout=3600)
        targets = []
        for port in PORTS:
            produced = work / f"{port}.fit"
            if not produced.is_file():
                raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce every color component.")
            info, _ = frame_io.inspect_fits(produced)
            if info.channels != 1 or (info.width, info.height) != (source_info.width, source_info.height):
                raise errors.StorageError("SIRIL_OUTPUT_INVALID", "A color component has an unexpected image layout.")
            target = scope.output(work, port, "result.fit")
            target.parent.mkdir(parents=True, exist_ok=True)
            produced.replace(target)
            targets.append(target)
        checkpoint()
        scope.publish(work, files=tuple(targets))
        return tuple(scope.output(scope.root, port, "result.fit") for port in PORTS)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class ColorSplitNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Split Color Channels", category=COMMANDS["split"].category,
                description=DESCRIPTION, search_aliases=["split", "color channel extraction", "色彩通道拆分"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To split · File path", tooltip="Connect one demosaiced three-channel RGB image."),
                    io.Combo.Input("model", options=list(MODELS), default=DEFAULT_MODEL, display_name="Color model", tooltip=MODEL_HELP),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id=port, display_name=f"Component {index} · File path", tooltip=f"The selected color model's component {index} as a single-channel FITS image.")
                    for index, port in enumerate(PORTS, 1)
                ],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, model=DEFAULT_MODEL, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                outputs = split_color(storage, cls.runtime.processing_bundle.software, image_path,
                                      cls.result_scope(astrophoto_result_scope, "color-split"),
                                      throw_exception_if_processing_interrupted, model=model)
            return cls.path_output(*outputs)

    return ColorSplitNode


DEFINITION = NodeDefinition(
    "split", "AstroPhotoSiril_split",
    {
        "display_name": "色彩通道拆分", "description": DESCRIPTION_ZH,
        "inputs": {
            "image_path": {"name": "待拆分 · 文件路径", "tooltip": "连接一张已去马赛克的三通道 RGB 图像。"},
            "model": {"name": "色彩模型", "tooltip": MODEL_HELP_ZH},
        },
        "outputs": {str(i - 1): {"name": f"分量 {i} · 文件路径", "tooltip": f"所选色彩模型的第 {i} 个分量，保存为单通道 FITS 图像。"} for i in range(1, 4)},
    },
    load_node,
    {"id": "split", "title": "Split Color Channels", "title_zh": "色彩通道拆分", "description": DESCRIPTION,
     "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [], "search_aliases": ["split", "color channel extraction", "色彩通道拆分"]},
)
