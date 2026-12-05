"""Generate a synthetic star mask using Siril's automatic detection."""

import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite

STAR_COUNT = re.compile(r"\bSynthesizing\s+(\d+)\s+stars?\b", re.IGNORECASE)


def synthesize(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}",
                                            "synthstar", "save result"), checkpoint, timeout=3600)
        match = STAR_COUNT.search(log)
        if not match or int(match.group(1)) < 1:
            raise errors.StorageError("SIRIL_RUN_FAILED", "No successful synthetic star detection was reported")
        result = work / "result.fit"
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        if dict(output.metadata).get("FILTER", "").strip().casefold() != "starmask":
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce a synthetic star mask")
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Detect stars and create a synthetic round-star mask from a single image."
DESCRIPTION_ZH = "检测单张图像中的星点，生成理想化圆形星点蒙版。"
ALIASES = ["synthstar", "synthetic star mask", "合成星点蒙版"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SynthStarNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Synthetic Star Mask",
                category=COMMANDS["synthstar"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[ImagePath.Input("image_path", display_name="Stars · File path",
                    tooltip="Connect an image containing stars, preferably before stretching. Siril detects stars automatically."),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Synthetic stars · File path",
                    tooltip="A synthetic star mask for combining with a corresponding starless image; this is not the final combined image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = synthesize(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "synthstar"), throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SynthStarNode


DEFINITION = NodeDefinition("synthstar", "AstroPhotoSiril_synthstar", {
    "display_name": "合成星点蒙版", "description": DESCRIPTION_ZH,
    "inputs": {"image_path": {"name": "含星图像 · 文件路径", "tooltip": "连接含星图像，建议使用未拉伸图像。Siril 会自动检测星点。"}},
    "outputs": {"0": {"name": "合成星点蒙版 · 文件路径", "tooltip": "用于与对应无星图组合的合成星点蒙版，并非最终合成图像。"}},
}, load_node, {"title": "Synthetic Star Mask", "title_zh": "合成星点蒙版", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
