"""Extract four separate wavelet planes."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_wavelet_extraction_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for wavelet layers.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("extract", 4)


SIRIL_WAVELET_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilWaveletExtraction",
    title={"en": "Siril Wavelet Layers", "zh": "Siril 小波层提取"},
    category={"en": "Wavelets and Frequency", "zh": "小波与频域"},
    description={"en": "Extract four separate wavelet planes.", "zh": "分别输出四个小波分量。"},
    search_aliases=["extract"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Wavelet Layers source (Input Image).", "zh": "小波层提取的输入图像。"},
        ),
    },
    outputs={
        "layer1": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Layer1 Path", "zh": "小波层 1路径"},
            port_description_text={"en": "Wavelet Layers result (Layer1).", "zh": "小波层提取的小波层 1。"},
        ),
        "layer2": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Layer2 Path", "zh": "小波层 2路径"},
            port_description_text={"en": "Wavelet Layers result (Layer2).", "zh": "小波层提取的小波层 2。"},
        ),
        "layer3": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Layer3 Path", "zh": "小波层 3路径"},
            port_description_text={"en": "Wavelet Layers result (Layer3).", "zh": "小波层提取的小波层 3。"},
        ),
        "layer4": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Layer4 Path", "zh": "小波层 4路径"},
            port_description_text={"en": "Wavelet Layers result (Layer4).", "zh": "小波层提取的小波层 4。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_wavelet_extraction_node,
)
