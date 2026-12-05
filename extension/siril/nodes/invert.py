"""Invert pixel values of a single FITS image using Siril."""

from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


def invert_image(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", "neg", "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce an inverted image")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class InvertImageNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Invert Image", category=COMMANDS["neg"].category,
                description="Invert image pixel values. This changes the FITS result, not just its display.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To invert · File path",
                        tooltip="Connect a FITS image whose pixel values should be inverted."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Inverted · File path",
                        tooltip="Path of the image with inverted pixel values.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = invert_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "neg"), throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return InvertImageNode


DEFINITION = NodeDefinition("neg", "AstroPhotoSiril_neg", {
    "display_name": "图像反相", "description": "反转图像像素值，生成反相 FITS，而非仅切换显示模式。",
    "inputs": {"image_path": {"name": "待反相 · 文件路径", "tooltip": "连接需要反转像素值的 FITS 图像。"}},
    "outputs": {"0": {"name": "反相结果 · 文件路径", "tooltip": "像素反相后的图像文件路径。"}},
}, load_node, {"id": "neg", "title": "Invert Image", "title_zh": "图像反相",
               "description": "Invert image pixel values.", "description_zh": "反转图像像素值。",
               "search_aliases": ["neg", "negative", "invert", "图像反相"]})
