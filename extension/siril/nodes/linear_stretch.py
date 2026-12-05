"""Siril linear black-point stretch for one image or a native sequence."""

import math

from .. import stretch_common
from .._dependencies import errors, paths, locations
from ..node_definition import NodeDefinition

CHANNELS = stretch_common.CHANNELS


def linear_command(blackpoint=0.0, channels="all", saturation=False, *, batch=False):
    if (type(blackpoint) not in (int, float) or not math.isfinite(blackpoint) or not 0 <= blackpoint <= 1
            or channels not in CHANNELS or type(saturation) is not bool or (saturation and channels != "all")):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid linear stretch parameters")
    args = ["seqlinstretch src" if batch else "linstretch", f"-BP={blackpoint:.17g}"]
    if saturation:
        args.append("-sat")
    if channels != "all":
        args.append(channels)
    return " ".join(args)


def _check_input(info, channels, saturation):
    if info.channels != 3 and (saturation or channels != "all"):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Channel selection and saturation require an RGB image")


def stretch_image(runtime, software, image_path, scope_id, interrupted, *, blackpoint=0.0, channels="all", saturation=False):
    from .._dependencies import fits

    command = linear_command(blackpoint, channels, saturation)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    _check_input(info, channels, saturation)
    return stretch_common.stretch_image(runtime, software, image_path, scope_id, interrupted, command,
                                        "saturation" if saturation else "independent")


def stretch_batch(runtime, software, folder_path, scope_id, interrupted, *, blackpoint=0.0, channels="all", saturation=False):
    from ..batch import process_batch
    from .cropping import crop_frames

    command = linear_command(blackpoint, channels, saturation, batch=True)
    source = paths.canonicalize_root(folder_path)
    frames = crop_frames(source)

    def prepare(_frame, info):
        _check_input(info, channels, saturation)
        return ()

    def validate(original, result):
        if (original.width, original.height, original.channels) != (result.width, result.height, result.channels):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected output geometry")

    (result,), report = process_batch(runtime, software, source, scope_id, interrupted, command,
        (("folder_result", "stretch_"),), frames=frames, prepare_frame=prepare, validate_output=validate,
        validate_file=stretch_common.check_finite, propagate_cfa_identity=True,
        group_key=lambda _path, info: (info.width, info.height, info.channels))
    return result, report


DESCRIPTION = "Apply a linear black-point stretch to one image or a folder of images."
DESCRIPTION_ZH = "对单张图像或文件夹中的图像应用线性黑点拉伸。"
ALIASES = ["linstretch", "seqlinstretch", "Linear Stretch", "线性拉伸"]
BP_HELP = ("Set the brightness mapped to black on a normalized 0–1 scale.\n\n"
           "Increase it when the background is too bright; lower it if dark detail is lost. "
           "Higher values remove more shadow detail. At 1, normal channel processing can produce a black image.\n\n"
           "0 is the AstroPhoto initial value.")
CHANNEL_HELP = ("Choose the color channels affected by the stretch.\n\n"
                "All: process every channel; use for monochrome images.\n"
                "R, G, B: process only the selected red, green, or blue channel.\n"
                "RG, RB, GB: process the selected pair.\n\nSaturation mode requires All and an RGB image.")
SAT_HELP = ("Control whether to stretch RGB saturation instead of image channels.\n\n"
            "On: change HSL saturation; requires an RGB image and All channels.\n"
            "Off: stretch the selected image channels.")


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class LinearStretchNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Linear Stretch",
                category=COMMANDS["linstretch"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To stretch · File path", optional=True,
                                    tooltip="Connect a mono or RGB image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To stretch · Folder path", optional=True,
                                     tooltip="Connect a folder of FITS images; use either a file or a folder."),
                    io.Float.Input("blackpoint", default=0.0, min=0.0, max=1.0, step=0.01, round=False,
                                   display_name="Black point (BP)", tooltip=BP_HELP),
                    io.Combo.Input("channels", options=list(CHANNELS), default="all", display_name="Channels", tooltip=CHANNEL_HELP),
                    io.Boolean.Input("saturation", default=False, display_name="Stretch saturation", tooltip=SAT_HELP),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Stretch result · File path", tooltip="Stretched image for a file input."),
                         FolderPath.Output(id="folder_result", display_name="Stretch result · Folder path", tooltip="Successful stretched images for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", blackpoint=0.0, channels="all", saturation=False,
                    astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            values = {"blackpoint": blackpoint, "channels": channels, "saturation": saturation}
            storage = cls.storage()
            owner = cls.result_scope(astrophoto_result_scope, "linear-stretch")
            with storage.formal_processing:
                if folder_path:
                    result, report = stretch_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        owner, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = stretch_image(storage, cls.runtime.processing_bundle.software, image_path,
                    owner, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(result, None)

    return LinearStretchNode


DEFINITION = NodeDefinition("linstretch", "AstroPhotoSiril_linstretch", {
    "display_name": "线性拉伸", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待拉伸 · 文件路径", "tooltip": "连接单张单通道或 RGB 图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待拉伸 · 文件夹路径", "tooltip": "连接 FITS 图像文件夹，与文件输入二选一。"},
        "blackpoint": {"name": "黑点（BP）", "tooltip": "设置映射为黑色的归一化亮度，范围为 0–1。\n\n背景太亮时可提高；暗部细节丢失时可降低。值越大通常压黑更多暗部细节；设为 1 时普通通道处理可能使图像全黑。\n\n0 是 AstroPhoto 初始值。"},
        "channels": {"name": "处理通道", "tooltip": "选择拉伸作用的颜色通道。\n\n全部：处理全部通道；单通道图像使用此项。\nR、G、B：仅处理所选的红、绿、蓝通道。\nRG、RB、GB：处理所选的两个通道。\n\n饱和度模式需要 RGB 图像并选择全部通道。"},
        "saturation": {"name": "拉伸饱和度", "tooltip": "控制是否对 RGB 饱和度而非图像通道进行拉伸。\n\n开启：调整 HSL 饱和度，需要 RGB 图像并选择全部通道。\n关闭：拉伸所选图像通道。"},
    },
    "outputs": {"0": {"name": "拉伸结果 · 文件路径", "tooltip": "单张输入的拉伸结果。"},
                "1": {"name": "拉伸结果 · 文件夹路径", "tooltip": "批量输入的成功结果文件夹。"}},
}, load_node, {"title": "Linear Stretch", "title_zh": "线性拉伸", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
