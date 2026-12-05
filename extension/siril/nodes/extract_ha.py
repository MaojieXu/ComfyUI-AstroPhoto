"""Extract H-alpha signal from Bayer CFA frames."""

from ..node_definition import NodeDefinition


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode, StorageError

    class SirilExtractHaNode(SirilNode):
        command = COMMANDS["extract_Ha"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Extract H-alpha Signal",
                category=cls.command.category,
                search_aliases=["H-alpha", "Ha", "extract_Ha", "Hα 信号提取"],
                description=(
                    "Extract red-filter data from an undemosaiced Bayer CFA image. "
                    "Its suitability as H-alpha signal depends on the capture filter."
                ),
                inputs=[
                    ImagePath.Input(
                        "image_path", display_name="To extract · File path", optional=True,
                        tooltip="Connect one undemosaiced Bayer CFA image. Connect either this input or a folder.",
                    ),
                    FolderPath.Input(
                        "folder_path", display_name="To extract · Folder path", optional=True,
                        tooltip="Connect a folder of undemosaiced Bayer CFA images. Connect either this input or a file.",
                    ),
                    io.Boolean.Input(
                        "upscale", default=False, display_name="Upscale to original size",
                        tooltip=(
                            "Controls whether the extracted H-alpha image is enlarged by a factor of two.\n\n"
                            "On: use when the result needs to match or approach the original image size. "
                            "Resampling adds pixels but cannot recover unrecorded detail.\n"
                            "Off: keep the half-sized extraction."
                        ),
                    ),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="image_result", display_name="H-alpha · File path", tooltip="Path of the extracted H-alpha image; available for a file input."),
                    FolderPath.Output(id="folder_result", display_name="H-alpha · Folder path", tooltip="Folder containing extracted H-alpha images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, upscale=False, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            from ..cfa_extraction import extract_channels

            if bool(image_path) == bool(folder_path):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            owner = cls.result_scope(astrophoto_result_scope, "extract-ha")
            storage = cls.storage()
            with storage.formal_processing:
                result = extract_channels(
                    storage, cls.runtime.processing_bundle.software, image_path or folder_path,
                    owner, bool(folder_path), throw_exception_if_processing_interrupted,
                    kind="ha", option=upscale,
                )
            if folder_path:
                paths, report = result
                return cls.path_output(None, *paths, ui={"astrophoto_batch": [report]})
            return cls.path_output(*result, None)

    return SirilExtractHaNode


DEFINITION = NodeDefinition(
    "extract_Ha",
    "AstroPhotoSirilExtractHa",
    {
        "display_name": "Hα 信号提取",
        "description": "从未去马赛克的 Bayer CFA 图像提取红色滤镜信号。输入是否适合 Hα 处理取决于拍摄滤镜。",
        "inputs": {
            "image_path": {"name": "待提取 · 文件路径", "tooltip": "连接一张尚未去马赛克的 Bayer CFA 图像；与文件夹路径二选一。"},
            "folder_path": {"name": "待提取 · 文件夹路径", "tooltip": "连接包含尚未去马赛克的 Bayer CFA 图像的文件夹；与文件路径二选一。"},
            "upscale": {"name": "放大至原始尺寸", "tooltip": "控制是否将提取出的 Hα 图像放大 2 倍。\n\n开启：需要让结果尺寸与原始图像接近或匹配时使用。重采样增加像素数量，但不会恢复未采集的真实细节。\n关闭：保留提取后的半尺寸结果。"},
        },
        "outputs": {
            "0": {"name": "Hα 信号 · 文件路径", "tooltip": "提取出的 Hα 图像文件路径；输入文件时可用。"},
            "1": {"name": "Hα 信号 · 文件夹路径", "tooltip": "包含提取出的 Hα 图像的文件夹路径；输入文件夹时可用。"},
        },
    },
    load_node,
    {
        "id": "extract_ha", "title": "Extract H-alpha Signal", "title_zh": "Hα 信号提取",
        "description": "Extract red-filter data from undemosaiced Bayer CFA images.",
        "description_zh": "从尚未去马赛克的 Bayer CFA 图像中提取红色滤镜数据。",
        "usage": "", "requires": [],
        "search_aliases": ["H-alpha", "Ha", "extract_Ha", "Hα 信号提取"],
    },
)
