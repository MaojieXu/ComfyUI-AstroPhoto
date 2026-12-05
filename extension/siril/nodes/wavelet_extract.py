"""Extract B-spline wavelet planes from a single floating-point FITS image."""

import math
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite


def extract_command(layers, width, height):
    if type(layers) is not int or layers < 1:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Choose at least one wavelet layer")
    maximum = math.floor(math.log2(min(width, height)) - 2)
    if layers > maximum:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"The image supports at most {max(maximum, 0)} wavelet layers")
    return f"extract {layers}"


def extract_layers(runtime, software, image_path, scope_id, layers, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    if original.bitpix != -32:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Wavelet plane extraction requires a 32-bit floating-point FITS image")
    command = extract_command(layers, original.width, original.height)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command), checkpoint, timeout=3600)
        result = scope.output(work, "folder_result")
        result.mkdir(parents=True)
        for index in range(layers):
            checkpoint()
            image = work / f"layer{index:02d}.fit"
            info, _ = fits.inspect_fits(image)
            if (info.width, info.height, info.channels, info.bitpix) != (
                original.width, original.height, original.channels, -32
            ):
                raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Wavelet layer does not match the input image")
            check_finite(image)
            image.replace(result / image.name)
        checkpoint()
        scope.publish(work, folders=(result,))
        return scope.output(scope.root, "folder_result")


DESCRIPTION = "Extract B-spline wavelet planes from one 32-bit floating-point FITS image."
DESCRIPTION_ZH = "从单张 32 位浮点 FITS 图像提取 B 样条小波层。"
ALIASES = ["extract", "wavelet planes", "小波分层提取"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class WaveletExtractNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Extract Wavelet Layers",
                category=COMMANDS["extract"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To extract · File path",
                        tooltip="Connect one 32-bit floating-point FITS image. Integer layers can lose negative detail coefficients."),
                    io.Int.Input("layers", default=3, min=1, max=2147483647, display_name="Layer count",
                        tooltip="Control the number of wavelet scales to extract.\n\nIncrease to separate broader structures; decrease when the image is too small. More layers require more calculation and output files.\n\nThe maximum depends on the input image dimensions; 3 is the AstroPhoto initial value."),
                    cls.scope_input(),
                ],
                outputs=[FolderPath.Output(id="folder_result", display_name="Wavelet layers · Folder path",
                    tooltip="Folder containing one FITS image for each extracted wavelet layer; detail values can be negative.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, layers=3, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                output = extract_layers(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "wavelet-extract"), layers,
                    throw_exception_if_processing_interrupted)
            return cls.path_output(output)

    return WaveletExtractNode


DEFINITION = NodeDefinition("extract", "AstroPhotoSiril_extract", {
    "display_name": "小波分层提取", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待分层 · 文件路径", "tooltip": "连接单张 32 位浮点 FITS 图像；整数格式的小波层可能丢失负的细节系数。"},
        "layers": {"name": "分层数量", "tooltip": "控制提取的小波尺度层数。\n\n需要区分更大尺度结构时可提高；图像较小时可降低。层数越多需要更多计算和输出文件。\n\n最大层数取决于输入图像尺寸；3 是 AstroPhoto 初始值。"},
    },
    "outputs": {"0": {"name": "小波分层 · 文件夹路径", "tooltip": "包含各层 FITS 图像的文件夹；细节层可能含负值。"}},
}, load_node, {"title": "Extract Wavelet Layers", "title_zh": "小波分层提取", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
