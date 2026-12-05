"""Rotate one image with the Siril 1.4.5 rotate command."""

import math
from sys import float_info

from .._dependencies import errors
from ..node_definition import NodeDefinition
from ..processing import edit_single_frame

DEFAULT_ANGLE = 90.0
DEFAULT_EXPAND = False
DEFAULT_INTERPOLATION = "default"
DEFAULT_CLAMP = True
INTERPOLATIONS = (DEFAULT_INTERPOLATION, "none", "nearest", "cubic", "lanczos4", "linear", "area")


def rotate_command(angle, expand, interpolation, clamp):
    if type(angle) not in (int, float) or not math.isfinite(angle) or interpolation not in INTERPOLATIONS:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS")
    if type(expand) is not bool or type(clamp) is not bool:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS")
    args = ["rotate", format(angle, ".17g")]
    if expand:
        args.append("-nocrop")
    if interpolation != "default":
        args.append("-interp=" + interpolation)
    if not clamp and interpolation in {"default", "cubic", "lanczos4"}:
        args.append("-noclamp")
    return " ".join(args)


def rotate_image(runtime, software, image_path, scope, angle, expand, interpolation, clamp, interrupted):
    return edit_single_frame(runtime, software, image_path, scope, rotate_command(angle, expand, interpolation, clamp), interrupted)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilRotateNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Rotate Image",
                category=COMMANDS["rotate"].category,
                description="Rotate a single image by the chosen angle.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[
                    ImagePath.Input("image_path", display_name="Input · File path"),
                    io.Float.Input("angle", default=DEFAULT_ANGLE, min=-float_info.max, max=float_info.max, step=0.01,
                                   round=False, display_name="Angle (°)", tooltip="Set the rotation angle in degrees.\n\nAdjust the angle to change the image orientation; 90° is the AstroPhoto initial value, not a Siril command default."),
                    io.Boolean.Input("expand", default=DEFAULT_EXPAND, display_name="Expand canvas",
                                     tooltip="Control whether the canvas expands to retain the rotated image.\n\nOn: retain the corners by expanding the canvas and adding black borders.\nOff: keep the original dimensions; parts of the edges may be cropped."),
                    io.Combo.Input("interpolation", options=list(INTERPOLATIONS), default=DEFAULT_INTERPOLATION, display_name="Interpolation",
                                   tooltip="Choose how pixels are calculated during rotation.\n\nSiril default: omit the interpolation option and use Siril's settings.\nNone: no interpolation; Siril documents a pixel-wise shift.\nNearest neighbor: fast, but may look blocky.\nBicubic: may retain detail, but can produce ringing.\nLanczos4: may retain detail, but can produce ringing.\nLinear: generally smoother, but may lose detail.\nArea: use area interpolation."),
                    io.Boolean.Input("clamp", default=DEFAULT_CLAMP, display_name="Clamp interpolation",
                                     tooltip="Control whether interpolation overshoot is limited.\n\nOn: limit overshoot to help reduce artifacts.\nOff: allow overshoot, which may produce artifacts.\n\nApplies to Bicubic and Lanczos4; with Siril default it depends on the selected Siril interpolation method. Other methods ignore this option."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Rotated · File path", tooltip="Path of the rotated image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, angle=DEFAULT_ANGLE, expand=DEFAULT_EXPAND, interpolation=DEFAULT_INTERPOLATION,
                    clamp=DEFAULT_CLAMP, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = rotate_image(storage, cls.runtime.processing_bundle.software, image_path,
                                      cls.result_scope(astrophoto_result_scope, "rotate"), angle, expand,
                                      interpolation, clamp, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilRotateNode


DEFINITION = NodeDefinition(
    "rotate", "AstroPhotoSiril_rotate",
    {
        "display_name": "旋转图像", "description": "按指定角度旋转单张图像。",
        "inputs": {
            "image_path": {"name": "待旋转 · 文件路径"},
            "angle": {"name": "旋转角度（°）", "tooltip": "控制旋转角度，单位为度。\n\n调整角度可改变图像朝向；90° 是 AstroPhoto 初始值，不是 Siril 命令的默认值。"},
            "expand": {"name": "扩展画布", "tooltip": "控制是否扩展画布以保留旋转后的图像。\n\n开启：扩展画布并添加黑边，保留图像边角。\n关闭：保持原尺寸，边缘可能被裁切。"},
            "interpolation": {"name": "插值方法", "tooltip": "选择旋转时计算像素的方法。\n\nSiril 默认：不传入插值选项，使用 Siril 设置。\n无：不插值；Siril 文档描述为按整像素平移。\n最近邻：速度较快，但图像可能呈块状。\n双三次：可能保留细节，但可能产生振铃。\nLanczos4：可能保留细节，但可能产生振铃。\n线性：通常较平滑，但可能损失细节。\n区域：使用区域插值。"},
            "clamp": {"name": "限制插值范围", "tooltip": "控制是否限制插值过冲。\n\n开启：限制过冲，有助于减少伪影。\n关闭：允许过冲，可能产生伪影。\n\n适用于双三次和 Lanczos4；选择 Siril 默认时取决于 Siril 实际使用的插值方法。其他方法忽略此选项。"},
        },
        "outputs": {"0": {"name": "旋转结果 · 文件路径", "tooltip": "旋转后图像的文件路径。"}},
    },
    load_node,
    {"id": "rotate", "title": "Rotate Image", "title_zh": "旋转图像",
     "description": "Rotate a single image by the chosen angle.", "description_zh": "按指定角度旋转单张图像。",
     "search_aliases": ["rotate", "Rotate Image", "旋转图像"]},
)
