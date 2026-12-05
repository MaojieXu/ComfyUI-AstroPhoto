"""Generalized hyperbolic stretch for a single image or native sequence."""

from .. import stretch_common
from .._dependencies import errors
from ..node_definition import NodeDefinition

DIRECTIONS = stretch_common.DIRECTIONS
COLORS = stretch_common.COLORS
CHANNELS = stretch_common.CHANNELS
CLIPS = stretch_common.CLIPS
MIN_STRENGTH = stretch_common.MIN_STRENGTH
check_input = stretch_common.check_input
check_finite = stretch_common.check_finite


def ght_command(direction="forward", strength=1.0, shape=0.0, shadows=0.0, pivot=0.0,
                highlights=1.0, color="independent", channels="all", clip="rgbblend", *, batch=False):
    return stretch_common.stretch_command("ght", direction, strength, shadows, pivot, highlights,
                                          color, channels, clip, shape=shape, batch=batch)


def stretch_image(runtime, software, image_path, scope_id, interrupted, **values):
    return stretch_common.stretch_image(runtime, software, image_path, scope_id, interrupted,
                                        ght_command(**values), values["color"])


def stretch_batch(runtime, software, folder_path, scope_id, interrupted, **values):
    return stretch_common.stretch_batch(runtime, software, folder_path, scope_id, interrupted,
                                        ght_command(**values, batch=True), values["color"])


DESCRIPTION = "Apply a generalized hyperbolic stretch or its inverse to one image or a folder."
DESCRIPTION_ZH = "对单张图像或文件夹应用广义双曲拉伸或逆变换。"
ALIASES = ["ght", "invght", "Generalized Hyperbolic Stretch", "广义双曲拉伸"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilGhtNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Generalized Hyperbolic Stretch",
                category=COMMANDS["ght"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To stretch · File path", optional=True,
                        tooltip="Connect a single mono or RGB FITS image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To stretch · Folder path", optional=True,
                        tooltip="Connect a folder of images; use either a folder or a file."),
                    io.Combo.Input("direction", options=list(DIRECTIONS), default="forward", display_name="Direction",
                        tooltip="Choose the transformation.\n\nForward: apply a generalized hyperbolic stretch.\nInverse: approximately reverse a previous stretch with the same parameters; clipping or later edits may prevent recovery."),
                    io.Float.Input("strength", default=1.0, min=MIN_STRENGTH, max=10.0, step=.01, round=False,
                        display_name="Stretch strength (D)", tooltip="Control stretch strength.\n\nIncrease to reveal fainter detail; decrease if background or noise becomes too prominent. Larger values strengthen the effect near the symmetry point.\n\nSiril requires D > 0 and D ≤ 10; 1 is the AstroPhoto initial value."),
                    io.Float.Input("shape", default=0.0, min=0.0, max=15.0, step=.1, round=False,
                        display_name="Local shape (B)", tooltip="Control the shape of the stretch near the symmetry point.\n\nAdjust with D to change the distribution of contrast around that point. Siril accepts 0–15; its default is 0."),
                    io.Float.Input("shadows", default=0.0, min=0.0, max=1.0, step=.01, round=False,
                        display_name="Shadow protection (LP)", tooltip="Set the upper boundary of the linear shadow protection region.\n\nIncrease to protect more shadows; decrease to let the stretch affect more dark detail. LP must not exceed SP."),
                    io.Float.Input("pivot", default=0.0, min=0.0, max=1.0, step=.01, round=False,
                        display_name="Symmetry point (SP)", tooltip="Set the brightness where the stretch is strongest.\n\nIncrease to focus on brighter features; decrease to focus on darker features. SP must lie between LP and HP."),
                    io.Float.Input("highlights", default=1.0, min=0.0, max=1.0, step=.01, round=False,
                        display_name="Highlight protection (HP)", tooltip="Set the lower boundary of the linear highlight protection region.\n\nDecrease to protect more highlights; increase to stretch more bright detail. HP must be at least SP."),
                    io.Combo.Input("color", options=list(COLORS), default="independent", display_name="Color mode",
                        tooltip="Choose how RGB data is transformed.\n\nIndependent: process channels independently.\nHuman: use human-weighted luminance.\nEven: use equally weighted luminance.\nSaturation: stretch saturation; requires RGB and all channels.\n\nThe first three choices have no effect on single-channel data."),
                    io.Combo.Input("channels", options=list(CHANNELS), default="all", display_name="Channels",
                        tooltip="Choose which RGB channels to process. Saturation mode requires all channels."),
                    io.Combo.Input("clip", options=list(CLIPS), default="rgbblend", display_name="Highlight handling",
                        tooltip="Choose how out-of-range RGB values are handled.\n\nRGB blend: Siril's default blending.\nClip: limit values.\nRescale: scale affected pixels.\nGlobal rescale: use the image-wide maximum."), cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Stretch result · File path", tooltip="Stretched FITS image for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Stretch result · Folder path", tooltip="Folder of successful FITS outputs for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", direction="forward", strength=1.0, shape=0.0,
                    shadows=0.0, pivot=0.0, highlights=1.0, color="independent", channels="all",
                    clip="rgbblend", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            values = dict(direction=direction, strength=strength, shape=shape, shadows=shadows, pivot=pivot,
                          highlights=highlights, color=color, channels=channels, clip=clip)
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "ght")
            with storage.formal_processing:
                if folder_path:
                    result, report = stretch_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        scope, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = stretch_image(storage, cls.runtime.processing_bundle.software, image_path,
                    scope, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(result, None)

    return SirilGhtNode


DEFINITION = NodeDefinition("ght", "AstroPhotoSiril_ght", {
    "display_name": "广义双曲拉伸", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待拉伸 · 文件路径", "tooltip": "连接单张单通道或 RGB FITS 图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待拉伸 · 文件夹路径", "tooltip": "连接图像文件夹，与文件输入二选一。"},
        "direction": {"name": "变换方向", "tooltip": "选择变换方向。\n\n正向：应用广义双曲拉伸。\n逆向：使用相同参数近似撤销上一次拉伸；裁剪或后续编辑可能使结果无法恢复。"},
        "strength": {"name": "拉伸强度（D）", "tooltip": "控制拉伸强度。\n\n暗弱细节不明显时可提高；背景或噪声过于突出时可降低。数值越大，对称点附近的变化通常越强。\n\nSiril 要求 D 大于 0 且不大于 10；1 是 AstroPhoto 初始值。"},
        "shape": {"name": "局部形态（B）", "tooltip": "控制对称点附近的曲线形态。\n\n结合 D 调整对称点附近的对比度分布。Siril 接受 0–15，默认值为 0。"},
        "shadows": {"name": "阴影保护点（LP）", "tooltip": "设置阴影线性保护区的上界。\n\n提高可保护更多暗部；降低可让拉伸影响更多暗部细节。LP 不能大于 SP。"},
        "pivot": {"name": "对称点（SP）", "tooltip": "设置拉伸最强的亮度位置。\n\n提高可将作用重点移向较亮细节；降低可移向较暗细节。SP 必须介于 LP 和 HP 之间。"},
        "highlights": {"name": "高光保护点（HP）", "tooltip": "设置高光线性保护区的下界。\n\n降低可保护更多高光；提高可拉伸更多亮部细节。HP 不能小于 SP。"},
        "color": {"name": "色彩模式", "tooltip": "选择 RGB 图像的处理方式。\n\n独立通道：分别处理通道。\n人眼加权：按人眼亮度权重处理。\n均匀加权：按均等亮度权重处理。\n饱和度：拉伸饱和度；需要 RGB 图像和全部通道。\n\n前三种选择对单通道图像没有区别。"},
        "channels": {"name": "处理通道", "tooltip": "选择要处理的 RGB 通道。饱和度模式必须选择全部通道。"},
        "clip": {"name": "高光处理方式", "tooltip": "选择如何处理超出范围的 RGB 值。\n\nRGB 混合：Siril 默认混合方式。\n裁剪：限制数值。\n逐像素缩放：缩放受影响的像素。\n全局缩放：使用整幅图像的最大值。"},
    },
    "outputs": {"0": {"name": "拉伸结果 · 文件路径", "tooltip": "单张输入的拉伸结果。"},
                "1": {"name": "拉伸结果 · 文件夹路径", "tooltip": "批量输入的成功结果文件夹。"}},
}, load_node, {"title": "Generalized Hyperbolic Stretch", "title_zh": "广义双曲拉伸", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
