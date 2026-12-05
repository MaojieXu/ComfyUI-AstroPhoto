"""Replace Siril zero or nonpositive pixels with an explicit ADU value."""

from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


def nozero_command(value, info):
    if type(value) is not int or not 0 <= value <= (255 if info.bitpix == 8 else 65535):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Replacement value is outside the input image's ADU range.")
    return f"nozero {value}"


def replace_pixels(runtime, software, image_path, scope_id, value, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    command = nozero_command(value, info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        output = work / "result.fit"
        output_info, _ = fits.inspect_fits(output)
        check_output(info, output_info)
        return publish_frame(scope, work, output, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class ReplaceNonpositiveNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Replace Zero or Negative Pixels", category=COMMANDS["nozero"].category,
                description="Replace zero pixels in integer images or nonpositive pixels in floating-point images.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To replace · File path", tooltip="Connect a single FITS image. Float images also have negative pixels replaced."),
                        io.Int.Input("value", default=1, min=0, max=65535, display_name="Replacement value (ADU)", tooltip="Set the value used to replace zero or nonpositive pixels.\n\nA larger value can change dark regions in later division. Zero leaves replacement pixels at zero.\n\n8-bit images accept 0–255; 16-bit images accept 0–65535. For float images Siril uses this integer divided by 65535. AstroPhoto starts at 1."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Replaced · File path", tooltip="Path of the FITS image with zero or nonpositive pixels replaced.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, value=1, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = replace_pixels(storage, cls.runtime.processing_bundle.software, image_path,
                                        cls.result_scope(astrophoto_result_scope, "nozero"), value, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return ReplaceNonpositiveNode


DEFINITION = NodeDefinition("nozero", "AstroPhotoSiril_nozero", {
    "display_name": "零值或负值替换", "description": "替换整数图像中的零值，或浮点图像中的非正值。",
    "inputs": {"image_path": {"name": "待替换 · 文件路径", "tooltip": "连接单张 FITS 图像。浮点图像中的负值也会被替换。"},
               "value": {"name": "替代值（ADU）", "tooltip": "设置零值或非正值像素的替代值。\n\n数值较大可能改变后续除法的暗部结果；设为 0 时替代后的像素仍为零。\n\n8 位图像接受 0–255，16 位图像接受 0–65535；浮点图像使用该整数除以 65535。AstroPhoto 初始值为 1。"}},
    "outputs": {"0": {"name": "替换结果 · 文件路径", "tooltip": "替换零值或非正值后的 FITS 图像路径。"}},
}, load_node, {"id": "nozero", "title": "Replace Zero or Negative Pixels", "title_zh": "零值或负值替换", "description": "Replace zero or nonpositive pixels before later processing.", "description_zh": "替换零值或非正值，供后续处理使用。", "search_aliases": ["nozero", "replace zero", "零值或负值替换"]})
