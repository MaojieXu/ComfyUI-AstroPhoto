"""Extract paired H-alpha and O III signals from Bayer images."""

from .._dependencies import errors
from ..cfa_extraction import extract_channels
from ..node_definition import NodeDefinition

RESAMPLE_OPTIONS = ("none", "ha", "oiii")
DEFAULT_RESAMPLE = "none"


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilExtractHaOiiiNode(SirilNode):
        command = COMMANDS["extract_HaOIII"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Extract Hα / OIII Signals",
                category=cls.command.category,
                description="Extract paired Hα and OIII signals from undemosaiced Bayer CFA images captured with suitable filters.",
                search_aliases=["extract_HaOIII", "Hα / OIII 信号提取", "dual-band extraction"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To extract · File path", optional=True, tooltip="Connect one undemosaiced Bayer CFA image. Use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To extract · Folder path", optional=True, tooltip="Connect a folder of undemosaiced Bayer CFA images. Use either a folder or a file."),
                    io.Combo.Input("resample", options=list(RESAMPLE_OPTIONS), default=DEFAULT_RESAMPLE,
                                   display_name="Output size matching", tooltip="Choose how to match the output sizes.\n\nNone: retain the original extraction sizes; Hα has half the width and height of the input, while OIII is larger.\nUpscale Hα: enlarge Hα to match OIII; this does not recover unsampled detail.\nDownscale OIII: reduce OIII to match Hα; this may lose spatial detail.\n\nChoose a matching size when combining the results pixel by pixel."),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="ha_image_result", display_name="Hα signal · File path", tooltip="Extracted Hα image; available for a file input."),
                    ImagePath.Output(id="oiii_image_result", display_name="OIII signal · File path", tooltip="Extracted OIII image; available for a file input."),
                    FolderPath.Output(id="ha_folder_result", display_name="Hα signal · Folder path", tooltip="Folder of extracted Hα images; available for a folder input."),
                    FolderPath.Output(id="oiii_folder_result", display_name="OIII signal · Folder path", tooltip="Folder of extracted OIII images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, resample=DEFAULT_RESAMPLE, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            if resample not in RESAMPLE_OPTIONS:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid output size matching option")
            owner = cls.result_scope(astrophoto_result_scope, "extract-haoiii")
            storage = cls.storage()
            with storage.formal_processing:
                result = extract_channels(
                    storage, cls.runtime.processing_bundle.software, image_path or folder_path,
                    owner, bool(folder_path), throw_exception_if_processing_interrupted,
                    kind="haoiii", option=resample,
                )
            if folder_path:
                paths, report = result
                return cls.path_output(None, None, *paths, ui={"astrophoto_batch": [report]})
            return cls.path_output(*result, None, None)

    return SirilExtractHaOiiiNode


DEFINITION = NodeDefinition(
    "extract_HaOIII",
    "AstroPhotoSiril_extract_HaOIII",
    {
        "display_name": "Hα / OIII 信号提取",
        "description": "从使用适合滤镜拍摄、尚未去马赛克的 Bayer CFA 图像分别提取 Hα 和 OIII 信号。",
        "inputs": {
            "image_path": {"name": "待提取 · 文件路径", "tooltip": "连接一张尚未去马赛克的 Bayer CFA 图像；与文件夹路径二选一。"},
            "folder_path": {"name": "待提取 · 文件夹路径", "tooltip": "连接包含尚未去马赛克的 Bayer CFA 图像的文件夹；与文件路径二选一。"},
            "resample": {"name": "输出尺寸匹配方式", "tooltip": "选择是否调整 Hα 和 OIII 输出的尺寸。\n\n不调整：保留各自的提取尺寸；Hα 的宽、高为输入的一半，OIII 尺寸较大。\n放大 Hα：将 Hα 放大以匹配 OIII；放大不会恢复未采集的真实细节。\n缩小 OIII：将 OIII 缩小以匹配 Hα；缩小可能损失空间细节。\n\n需要将两种结果进行像素级合成时，可选择一种尺寸匹配方式。"},
        },
        "outputs": {
            "0": {"name": "Hα 信号 · 文件路径", "tooltip": "提取的 Hα 图像；输入文件时可用。"},
            "1": {"name": "OIII 信号 · 文件路径", "tooltip": "提取的 OIII 图像；输入文件时可用。"},
            "2": {"name": "Hα 信号 · 文件夹路径", "tooltip": "包含提取的 Hα 图像的文件夹；输入文件夹时可用。"},
            "3": {"name": "OIII 信号 · 文件夹路径", "tooltip": "包含提取的 OIII 图像的文件夹；输入文件夹时可用。"},
        },
    },
    load_node,
    {"id": "extract_haoiii", "title": "Extract Hα / OIII Signals", "title_zh": "Hα / OIII 信号提取",
     "description": "Extract paired Hα and OIII signals from undemosaiced Bayer CFA images captured with suitable filters.",
     "description_zh": "从使用适合滤镜拍摄、尚未去马赛克的 Bayer CFA 图像分别提取 Hα 和 OIII 信号。",
     "usage": "", "requires": [], "search_aliases": ["extract_HaOIII", "Hα / OIII 信号提取", "dual-band extraction"]},
)
