"""Match a single image to an aligned reference using Siril linear regression."""

import math
import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote

DEFAULT_LOW = 0.0
DEFAULT_HIGH = 0.92
COEFFICIENT = re.compile(r"(?m)^log: y_0 = (\S+) \+ (\S+)\*x_0 \(\d+\)\s*$")


def linear_match_command(reference_path, low=DEFAULT_LOW, high=DEFAULT_HIGH):
    if (not isinstance(reference_path, str) or not reference_path
            or any(ord(char) < 32 or ord(char) == 127 for char in reference_path)
            or any(type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1 for value in (low, high))
            or low > high):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Reference thresholds must be in [0, 1] and low cannot exceed high.")
    return f"linear_match {quote(reference_path)} {low:.17g} {high:.17g}"


def validate_linear_log(log, channels):
    coefficients = COEFFICIENT.findall(log)
    if len(coefficients) != channels:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not calculate a linear fit for every channel.")
    try:
        if not all(math.isfinite(float(value)) for pair in coefficients for value in pair):
            raise ValueError("Non-finite coefficient")
    except ValueError as exc:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril returned invalid linear fit coefficients.") from exc


def match_image(runtime, software, image_path, reference_path, scope_id, low, high, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    _, reference = locations.resolve_input(runtime, reference_path)
    target_info, _ = fits.inspect_fits(source)
    reference_info, _ = fits.inspect_fits(reference)
    if (target_info.width, target_info.height, target_info.channels) != (reference_info.width, reference_info.height, reference_info.channels):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Target and reference must have matching dimensions and channels.")
    command = linear_match_command(reference.as_posix(), low, high)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        validate_linear_log(log, target_info.channels)
        return publish_frame(scope, work, work / "result.fit", checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilLinearMatchNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Linear Match",
                category=COMMANDS["linear_match"].category,
                description="Match an image's pixel intensities to an aligned reference using a linear fit.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To match · File path", tooltip="Connect the image to match. It must have the same dimensions and channels as the reference and corresponding pixels."),
                        ImagePath.Input("reference_path", display_name="Reference image · File path", tooltip="Connect an aligned reference image with the same dimensions and channels. Its pixels determine the fitted intensity relation."),
                        io.Float.Input("low", default=DEFAULT_LOW, min=0.0, max=1.0, step=0.01, display_name="Reference lower limit", tooltip="Control the lower reference intensity included in the fit.\n\nRaise it to exclude more dark reference pixels; lower it to include more background. Too few usable samples can prevent fitting. The limit is between 0 and 1 and cannot exceed the upper limit."),
                        io.Float.Input("high", default=DEFAULT_HIGH, min=0.0, max=1.0, step=0.01, display_name="Reference upper limit", tooltip="Control the upper reference intensity included in the fit.\n\nLower it to exclude more bright reference pixels; raise it to include more highlights. Too few usable samples can prevent fitting. The limit is between 0 and 1 and cannot be below the lower limit."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Matched · File path", tooltip="Path of the image matched to the reference.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, reference_path, low=DEFAULT_LOW, high=DEFAULT_HIGH, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = match_image(storage, cls.runtime.processing_bundle.software, image_path, reference_path,
                                     cls.result_scope(astrophoto_result_scope, "linear_match"), low, high, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilLinearMatchNode


DEFINITION = NodeDefinition("linear_match", "AstroPhotoSiril_linear_match", {
    "display_name": "线性匹配", "description": "根据已对齐的参考图拟合线性亮度变换。",
    "inputs": {
        "image_path": {"name": "待匹配 · 文件路径", "tooltip": "连接待匹配图像。图像与参考图的尺寸和通道数须相同，且像素位置应对应。"},
        "reference_path": {"name": "参考图像 · 文件路径", "tooltip": "连接已对齐的参考图，尺寸和通道数须与待匹配图像相同。参考图像素决定拟合的亮度关系。"},
        "low": {"name": "参考低值", "tooltip": "控制参与拟合的参考图最低亮度。\n\n提高可排除更多暗部像素；降低可纳入更多背景。有效样本过少可能无法拟合。范围为 0–1，不得高于参考高值。"},
        "high": {"name": "参考高值", "tooltip": "控制参与拟合的参考图最高亮度。\n\n降低可排除更多亮部像素；提高可纳入更多高亮信号。有效样本过少可能无法拟合。范围为 0–1，不得低于参考低值。"},
    },
    "outputs": {"0": {"name": "匹配结果 · 文件路径", "tooltip": "匹配参考图亮度后的图像文件路径。"}},
}, load_node, {"id": "linear_match", "title": "Linear Match", "title_zh": "线性匹配", "description": "Match an image's pixel intensities to an aligned reference using a linear fit.", "description_zh": "根据已对齐的参考图拟合线性亮度变换。", "search_aliases": ["linear_match", "Linear Match", "线性匹配"]})
