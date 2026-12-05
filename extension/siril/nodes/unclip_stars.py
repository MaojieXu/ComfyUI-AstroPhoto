"""Re-profile saturated stars in one image using Siril."""

import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite

CHANNEL = re.compile(r"Star synthesis: desaturating stars in channel\s+(\d+)", re.IGNORECASE)
COUNT = re.compile(r"Star synthesis:\s+(\d+)\s+stars? desaturated", re.IGNORECASE)
FAILURE = re.compile(r"Star detection failed for channel\s+(\d+)", re.IGNORECASE)


def validate_detection(log, channels):
    """Siril can report successful script execution after skipping a channel."""
    detected = [int(value) for value in CHANNEL.findall(log)]
    counts = [int(value) for value in COUNT.findall(log)]
    if FAILURE.search(log) or sorted(detected) != list(range(channels)) or len(counts) != channels:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Star detection did not complete for every image channel")
    return counts


def repair(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}",
                                            "unclipstars", "save result"), checkpoint, timeout=3600)
        validate_detection(log, original.channels)
        result = work / "result.fit"
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Re-profile saturated stars in one image; Siril may rescale the entire image."
DESCRIPTION_ZH = "重建单张图像中饱和星点的轮廓；Siril 可能缩放整张图像的亮度。"
ALIASES = ["unclipstars", "saturated star repair", "饱和星点修复"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class UnclipStarsNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Repair Saturated Stars",
                category=COMMANDS["unclipstars"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[ImagePath.Input("image_path", display_name="To repair · File path",
                    tooltip="Connect one image containing saturated stars. Siril detects stars automatically and may rescale all pixels."),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Repaired · File path",
                    tooltip="Complete image with saturated-star profiles re-estimated; the entire image may be rescaled.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = repair(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "unclip-stars"), throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return UnclipStarsNode


DEFINITION = NodeDefinition("unclipstars", "AstroPhotoSiril_unclipstars", {
    "display_name": "饱和星点修复", "description": DESCRIPTION_ZH,
    "inputs": {"image_path": {"name": "待修复 · 文件路径", "tooltip": "连接包含饱和星点的单张图像。Siril 会自动检测星点，处理后可能缩放全部像素。"}},
    "outputs": {"0": {"name": "修复结果 · 文件路径", "tooltip": "饱和星点轮廓经估计修复的完整图像；整幅图像可能被缩放。"}},
}, load_node, {"title": "Repair Saturated Stars", "title_zh": "饱和星点修复", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
