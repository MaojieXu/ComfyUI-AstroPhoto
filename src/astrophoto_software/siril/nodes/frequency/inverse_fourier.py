"""Reconstruct from matched Fourier magnitude and phase."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_inverse_fourier_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for inverse fourier transform.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("ffti", "modulus.fit", "phase.fit")


SIRIL_INVERSE_FOURIER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilInverseFourier",
    title={"en": "Siril Inverse Fourier Transform", "zh": "Siril 逆傅里叶变换"},
    category={"en": "Wavelets and Frequency", "zh": "小波与频域"},
    description={"en": "Reconstruct from matched Fourier magnitude and phase.", "zh": "用匹配的幅度和相位图重建图像。"},
    search_aliases=["ffti"],
    inputs={
        "modulus": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Modulus Path", "zh": "幅度谱路径"},
            port_description_text={"en": "Inverse Fourier Transform source (Modulus).", "zh": "逆傅里叶变换的幅度谱。"},
        ),
        "phase": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Phase Path", "zh": "相位谱路径"},
            port_description_text={"en": "Inverse Fourier Transform source (Phase).", "zh": "逆傅里叶变换的相位谱。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Inverse Fourier Transform result (Output Image).", "zh": "逆傅里叶变换的输出图像。"},
        ),
    },
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_inverse_fourier_node,
)
