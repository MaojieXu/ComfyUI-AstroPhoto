"""Remove horizontal or vertical banding from one image or a native sequence."""

import math

from .. import stretch_common
from .._dependencies import errors, paths
from ..node_definition import NodeDefinition

DIRECTIONS = ("horizontal", "vertical")
MIN_POSITIVE = 5e-324


def banding_command(amount=1.0, sigma=1.0, direction="horizontal", *, batch=False):
    try:
        valid = all(type(value) in (float, int) and math.isfinite(value) for value in (amount, sigma))
    except OverflowError:
        valid = False
    if not valid or not 0 < amount <= 4 or not 0 <= sigma <= 5 or direction not in DIRECTIONS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid banding correction parameters")
    command = "seqfixbanding src" if batch else "fixbanding"
    return f"{command} {amount:.17g} {sigma:.17g}" + (" -vert" if direction == "vertical" else "")


def correct_image(runtime, software, image_path, scope_id, interrupted, *, amount=1.0, sigma=1.0, direction="horizontal"):
    command = banding_command(amount, sigma, direction)
    return stretch_common.stretch_image(runtime, software, image_path, scope_id, interrupted, command, "independent")


def correct_batch(runtime, software, folder_path, scope_id, interrupted, *, amount=1.0, sigma=1.0, direction="horizontal"):
    from ..batch import process_batch
    from .cropping import crop_frames

    command = banding_command(amount, sigma, direction, batch=True)
    source = paths.canonicalize_root(folder_path)
    frames = crop_frames(source)

    def validate(original, result):
        if (original.width, original.height, original.channels) != (result.width, result.height, result.channels):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected output geometry")

    (output,), report = process_batch(runtime, software, source, scope_id, interrupted, command,
        (("folder_result", "unband_"),), frames=frames, validate_output=validate,
        validate_file=stretch_common.check_finite, propagate_cfa_identity=True,
        group_key=lambda _path, info: (info.width, info.height, info.channels))
    return output, report


DESCRIPTION = "Reduce horizontal or vertical banding in one image or a folder of images."
DESCRIPTION_ZH = "修正单张图像或文件夹中图像的水平或垂直条纹。"
ALIASES = ["fixbanding", "seqfixbanding", "Banding Reduction", "条纹修正"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class BandingNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Banding Reduction",
                category=COMMANDS["fixbanding"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To correct · File path", optional=True,
                                    tooltip="Connect one image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To correct · Folder path", optional=True,
                                     tooltip="Connect a folder of FITS images; use either a folder or a file."),
                    io.Combo.Input("direction", options=list(DIRECTIONS), default="horizontal", display_name="Band direction",
                        tooltip="Choose the direction of the visible bands.\n\nHorizontal: correct bands running from left to right.\nVertical: correct bands running from top to bottom."),
                    io.Float.Input("amount", default=1.0, min=MIN_POSITIVE, max=4.0, step=.01, round=False,
                        display_name="Correction amount", tooltip="Control correction strength.\n\nIncrease if bands remain; decrease if correction alters real structures. Higher values apply a stronger correction and may affect detail.\n\n1 is the AstroPhoto initial value."),
                    io.Float.Input("sigma", default=1.0, min=0.0, max=5.0, step=.01, round=False,
                        display_name="Highlight protection", tooltip="Control highlight protection.\n\nFor nonzero values, decrease if stars or highlights are affected; increase if bright bands remain. Larger nonzero values protect highlights less.\n\n0 disables protection. 1 is the AstroPhoto initial value."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Corrected · File path", tooltip="Corrected image for a file input."),
                         FolderPath.Output(id="folder_result", display_name="Corrected · Folder path", tooltip="Successfully corrected images for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", amount=1.0, sigma=1.0, direction="horizontal",
                    astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            values = {"amount": amount, "sigma": sigma, "direction": direction}
            storage = cls.storage()
            owner = cls.result_scope(astrophoto_result_scope, "banding")
            with storage.formal_processing:
                if folder_path:
                    result, report = correct_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        owner, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = correct_image(storage, cls.runtime.processing_bundle.software, image_path,
                    owner, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(result, None)

    return BandingNode


DEFINITION = NodeDefinition("fixbanding", "AstroPhotoSiril_fixbanding", {
    "display_name": "条纹修正", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待修正 · 文件路径", "tooltip": "连接单张图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待修正 · 文件夹路径", "tooltip": "连接 FITS 图像文件夹，与文件输入二选一。"},
        "direction": {"name": "条纹方向", "tooltip": "选择图像中条纹的方向。\n\n水平：修正从左至右的条纹。\n垂直：修正从上至下的条纹。"},
        "amount": {"name": "修正强度", "tooltip": "控制条纹修正强度。\n\n仍有条纹时可提高；真实结构受到影响时可降低。值越大修正越强，也可能影响细节。\n\n1 是 AstroPhoto 初始值。"},
        "sigma": {"name": "高光保护", "tooltip": "控制高光保护。\n\n数值非零时，亮星或高光受影响可降低；仍有高亮条纹可提高。非零值越大，高光保护越弱。\n\n0 关闭保护；1 是 AstroPhoto 初始值。"},
    },
    "outputs": {"0": {"name": "修正结果 · 文件路径", "tooltip": "单张输入的修正结果。"},
                "1": {"name": "修正结果 · 文件夹路径", "tooltip": "批量输入的成功结果文件夹。"}},
}, load_node, {"title": "Banding Reduction", "title_zh": "条纹修正", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
