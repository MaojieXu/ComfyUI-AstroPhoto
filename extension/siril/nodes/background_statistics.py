"""Measure Siril's per-channel background level and noise."""

import math
import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

LINE = re.compile(r"(?m)^log: Background (value|noise value) \(channel: #(\d+)\): [^\r\n]*?\(([^()\r\n]+)\)\s*$")


def parse_statistics(log, channels):
    if channels not in (1, 3):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Unsupported image channel count.")
    values = {"value": {}, "noise value": {}}
    for kind, channel_text, value_text in LINE.findall(log):
        channel = int(channel_text)
        try:
            value = float(value_text)
        except ValueError as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid background statistic.") from exc
        if channel not in range(channels) or channel in values[kind] or not math.isfinite(value):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Incomplete or invalid background statistics.")
        values[kind][channel] = value
    if any(set(row) != set(range(channels)) for row in values.values()):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not provide all background statistics.")
    return tuple(values[kind].get(channel) for kind in ("value", "noise value") for channel in range(3))


def measure(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", "bg", "bgnoise"), checkpoint, timeout=3600)
        result = parse_statistics(log, info.channels)
        checkpoint()
        return result


def load_node():
    from comfy_api.latest import io
    from comfy_execution.graph_utils import ExecutionBlocker
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class BackgroundStatisticsNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Background Statistics", category=COMMANDS["bg"].category,
                description="Measure approximate per-channel background level and noise over the whole image.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To measure · File path", tooltip="Connect a monochrome or RGB FITS image. A raw CFA image is measured as one channel."), cls.scope_input()],
                outputs=[io.Float.Output(id=key, display_name=label, tooltip=tooltip) for key, label, tooltip in OUTPUTS],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                values = measure(storage, cls.runtime.processing_bundle.software, image_path,
                                 cls.result_scope(astrophoto_result_scope, "background_statistics"), throw_exception_if_processing_interrupted)
            return io.NodeOutput(*(value if value is not None else ExecutionBlocker(None) for value in values))

    return BackgroundStatisticsNode


OUTPUTS = [(f"{kind}_{channel}", f"{label} · {channel_label}",
            f"Approximate normalized {label.lower()} for {channel_label}. Siril CLI prints about four significant digits." +
            (" This image-background estimate is not sensor read noise." if kind == "noise" else "") +
            (" Unavailable for a single-channel image." if channel else ""))
           for kind, label in (("background", "Background"), ("noise", "Background noise"))
           for channel, channel_label in ((0, "Mono / Red"), (1, "Green"), (2, "Blue"))]
_OUTPUTS_ZH = {
    str(index): {"name": f"{'背景亮度' if index < 3 else '背景噪声'} · {('单通道 / 红', '绿', '蓝')[index % 3]}",
                 "tooltip": "整图该通道的归一化近似值；Siril CLI 保留约四位有效数字。" +
                    ("这是图像背景噪声估计值，并非传感器读出噪声。" if index >= 3 else "") +
                    ("单通道图像没有此通道。" if index % 3 else "")}
    for index in range(6)
}
DEFINITION = NodeDefinition("bg", "AstroPhotoSiril_background_statistics", {
    "display_name": "背景统计", "description": "测量整幅图像各通道的背景亮度和背景噪声近似值。",
    "inputs": {"image_path": {"name": "待测量 · 文件路径", "tooltip": "连接单通道或 RGB FITS 图像。原始 CFA 图像按单通道整体测量。"}},
    "outputs": _OUTPUTS_ZH,
}, load_node, {"id": "background_statistics", "title": "Background Statistics", "title_zh": "背景统计",
    "description": "Measure approximate per-channel background level and noise over the whole image.",
    "description_zh": "测量整幅图像各通道的背景亮度和背景噪声近似值。", "search_aliases": ["bg", "bgnoise", "background statistics", "背景统计"]})
