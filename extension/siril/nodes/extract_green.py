"""Extract green signal from a Bayer CFA image or native sequence."""

from ..cfa_extraction import extract_channels
from ..node_definition import NodeDefinition


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode, StorageError

    class SirilExtractGreenNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Extract Green Signal",
                category=COMMANDS["extract_Green"].category,
                search_aliases=["extract_Green", "green signal", "绿色信号提取"],
                description="Extract averaged green-filter signal from undebayered Bayer CFA images.",
                inputs=[
                    ImagePath.Input("image_path", display_name="To extract · File path", optional=True,
                                    tooltip="Connect an undebayered Bayer CFA image to extract green signal. Use either this input or a folder."),
                    FolderPath.Input("folder_path", display_name="To extract · Folder path", optional=True,
                                     tooltip="Connect a folder of undebayered Bayer CFA images to extract green signal. Use either this input or a file."),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="image_result", display_name="Green signal · File path", tooltip="Path of the extracted green image; available for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Green signal · Folder path", tooltip="Folder of extracted green images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one single file or batch folder")
            storage = cls.storage()
            with storage.formal_processing:
                result = extract_channels(storage, cls.runtime.processing_bundle.software,
                                             image_path or folder_path,
                                             cls.result_scope(astrophoto_result_scope, "extract-green"),
                                             bool(folder_path), throw_exception_if_processing_interrupted,
                                             kind="green")
            if folder_path:
                paths, report = result
                return cls.path_output(None, *paths, ui={"astrophoto_batch": [report]})
            return cls.path_output(*result, None)

    return SirilExtractGreenNode


DEFINITION = NodeDefinition(
    "extract_Green", "AstroPhotoSiril_extract_Green",
    {
        "display_name": "绿色信号提取",
        "description": "从未去马赛克的 Bayer CFA 图像提取绿色信号，对绿色滤镜像素求平均。",
        "inputs": {
            "image_path": {"name": "待提取 · 文件路径", "tooltip": "连接尚未去马赛克的 Bayer CFA 图像以提取绿色信号；与文件夹输入二选一。"},
            "folder_path": {"name": "待提取 · 文件夹路径", "tooltip": "连接一组尚未去马赛克的 Bayer CFA 图像以提取绿色信号；与文件输入二选一。"},
        },
        "outputs": {
            "0": {"name": "绿色信号 · 文件路径", "tooltip": "提取后的绿色图像文件路径；输入文件时可用。"},
            "1": {"name": "绿色信号 · 文件夹路径", "tooltip": "包含绿色信号图像的文件夹路径；输入文件夹时可用。"},
        },
    },
    load_node,
    {"id": "extract_green", "title": "Extract Green Signal", "title_zh": "绿色信号提取",
     "description": "Extract averaged green-filter signal from undebayered Bayer CFA images.",
     "description_zh": "从未去马赛克的 Bayer CFA 图像提取绿色信号，对绿色滤镜像素求平均。",
     "usage": "", "requires": [], "search_aliases": ["extract_Green", "green signal", "绿色信号提取"]},
)
