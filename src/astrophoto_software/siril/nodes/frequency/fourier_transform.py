"""Extract Fourier magnitude and phase."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_fourier_transform_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for fourier transform.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("fftd", "modulus.fit", "phase.fit")


SIRIL_FOURIER_TRANSFORM_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilFourierTransform",
    title={"en": "Siril Fourier Transform", "zh": "Siril 傅里叶变换"},
    category={"en": "Wavelets and Frequency", "zh": "小波与频域"},
    description={"en": "Extract Fourier magnitude and phase.", "zh": "分别输出频谱幅度和相位。"},
    search_aliases=["fftd"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Fourier Transform source (Input Image).", "zh": "傅里叶变换的输入图像。"},
        ),
    },
    outputs={
        "modulus": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Modulus Path", "zh": "幅度谱路径"},
            port_description_text={"en": "Fourier Transform result (Modulus).", "zh": "傅里叶变换的幅度谱。"},
        ),
        "phase": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Phase Path", "zh": "相位谱路径"},
            port_description_text={"en": "Fourier Transform result (Phase).", "zh": "傅里叶变换的相位谱。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_fourier_transform_node,
)
