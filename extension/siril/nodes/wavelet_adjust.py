"""Adjust wavelet layers within one isolated Siril process."""

import math
import tempfile
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory
from ..stretch_common import check_finite

MAX_FLOAT32 = 3.4028234663852886e38
WAVE_NAMES = ("r_rawdata.wave", "g_rawdata.wave", "b_rawdata.wave")


def wavelet_commands(layers, method, weights, width, height):
    if (type(layers) is not int or not 1 <= layers <= 6 or method not in {"linear", "bspline"}
            or len(weights) != layers or any(type(value) not in (int, float) or not math.isfinite(value)
                                               or abs(value) > MAX_FLOAT32 for value in weights)):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid wavelet layers or weights")
    maximum = math.floor(math.log2(min(width, height)) - 2)
    if layers > maximum:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"The image supports at most {max(maximum, 0)} wavelet layers")
    return f"wavelet {layers} {1 if method == 'linear' else 2}", "wrecons " + " ".join(format(v, ".17g") for v in weights)


def check_temp_path(directory):
    # Siril 1.4.5 uses a char[80], including the terminating NUL.
    for name in WAVE_NAMES:
        if len(str(Path(directory) / name).encode("utf-8")) + 1 > 80:
            raise errors.StorageError("SIRIL_RUN_FAILED", "The system temporary path is too long for Siril wavelet files")


def run_wavelet(cli, work, source, layers, method, weights, checkpoint):
    """Produce a validated candidate, suitable for formal execution and preview."""
    info, _ = fits.inspect_fits(Path(source))
    commands = wavelet_commands(layers, method, weights, info.width, info.height)
    with SirilTemporaryDirectory(prefix="w", dir=tempfile.gettempdir()) as temporary:
        temporary = Path(temporary)
        check_temp_path(temporary)
        log = run_script(cli, work, work, ("setext fit", f"load {quote(Path(source).as_posix())}",
                         *commands, "save result"), checkpoint, timeout=3600, temporary_directory=temporary)
        if "wave_io_write: error" in log or "wave_io_read: error" in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril could not write or read wavelet data")
        for name in WAVE_NAMES[:info.channels]:
            path = temporary / name
            if not path.is_file() or path.stat().st_size == 0:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce wavelet data")
        result = Path(work) / "result.fit"
        output, _ = fits.inspect_fits(result)
        check_output(info, output)
        check_finite(result)
        return result


def adjust_image(runtime, software, image_path, scope_id, interrupted, *, layers=3, method="bspline", weights=None):
    _, source = locations.resolve_input(runtime, image_path)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        result = run_wavelet(cli, work, source, layers, method, [1.0] * layers if weights is None else weights, checkpoint)
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Adjust wavelet scales of a single image and reconstruct the result."
DESCRIPTION_ZH = "调整单张图像的小波尺度权重并重建结果。"
ALIASES = ["wavelet", "wrecons", "wavelet scales", "小波尺度调整"]
WEIGHT_HELP = ("Control this wavelet scale's contribution.\n\nIncrease to emphasize this scale, which may also amplify noise; "
               "decrease to reduce it. 0 removes the scale; 1 retains it. The last active scale is the coarse residual. "
               "Only weights up to the selected layer count are used.")
WEIGHT_HELP_ZH = ("控制该小波尺度对结果的贡献。\n\n提高可突出该尺度，也可能放大噪声；降低可减弱该尺度。"
                  "0 移除该层，1 保留该层。最后一个启用的尺度是粗尺度残差。仅使用所选层数以内的权重。")


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class WaveletAdjustNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Adjust Wavelet Scales",
                category=COMMANDS["wavelet"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[ImagePath.Input("image_path", display_name="To adjust · File path", tooltip="Connect one image to adjust."),
                    io.Int.Input("layers", default=3, min=1, max=6, display_name="Layer count",
                        tooltip="Control how many wavelet scales are reconstructed. Larger counts include broader scales and require more work. The image dimensions can impose a smaller maximum; 3 is the AstroPhoto initial value."),
                    io.Combo.Input("method", options=["linear", "bspline"], default="bspline", display_name="Wavelet method",
                        tooltip="Choose the à trous wavelet transform.\n\nLinear: use Siril's linear transform.\nB-spline: use Siril's B-spline transform."),
                    *(io.Float.Input(f"weight{i}", default=1.0, min=-MAX_FLOAT32, max=MAX_FLOAT32, step=.05,
                                     round=False, display_name=f"Scale {i} weight", tooltip=WEIGHT_HELP) for i in range(1, 7)),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Adjusted · File path", tooltip="Path of the wavelet-adjusted image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, layers=3, method="bspline", weight1=1.0, weight2=1.0, weight3=1.0,
                    weight4=1.0, weight5=1.0, weight6=1.0, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            weights = (weight1, weight2, weight3, weight4, weight5, weight6)[:layers]
            storage = cls.storage()
            with storage.formal_processing:
                result = adjust_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "wavelet-adjust"), throw_exception_if_processing_interrupted,
                    layers=layers, method=method, weights=weights)
            return cls.path_output(result)

    return WaveletAdjustNode


DEFINITION = NodeDefinition("wavelet", "AstroPhotoSiril_wavelet", {
    "display_name": "小波尺度调整", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待调整 · 文件路径", "tooltip": "连接需要调整小波尺度的单张图像。"},
        "layers": {"name": "分层数量", "tooltip": "控制参与重建的小波尺度数量。层数越多可涉及更大尺度，也需要更多计算。输入图像尺寸可能使上限低于 6；3 是 AstroPhoto 初始值。"},
        "method": {"name": "小波方法", "tooltip": "选择 à trous 小波变换方法。\n\n线性：使用 Siril 的线性变换。\nB 样条：使用 Siril 的 B 样条变换。"},
        **{f"weight{i}": {"name": f"尺度 {i} 权重", "tooltip": WEIGHT_HELP_ZH} for i in range(1, 7)},
    },
    "outputs": {"0": {"name": "调整结果 · 文件路径", "tooltip": "小波尺度调整后的图像文件路径。"}},
}, load_node, {"title": "Adjust Wavelet Scales", "title_zh": "小波尺度调整", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
