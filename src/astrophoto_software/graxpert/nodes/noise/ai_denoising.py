"""Use the user's GraXpert denoising model."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import GraXpertFrameAdapter


def run_ai_denoising_node(
    frame_operation_adapter: GraXpertFrameAdapter, image_denoising_strength: Annotated[float, "denoise_strength"]
) -> None:
    """Apply the requested native denoising strength.

    Args:
        frame_operation_adapter: Current frame.
        image_denoising_strength: Relative noise reduction.
    """
    frame_operation_adapter.run_frame_command("denoising", denoise_strength=image_denoising_strength)


AI_DENOISING_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoGraXpertAIDenoising",
    title={"en": "GraXpert AI Denoising", "zh": "GraXpert AI 降噪"},
    category={"en": "Noise reduction", "zh": "降噪"},
    description={"en": "Reduce noise with the installed GraXpert denoising model.", "zh": "使用已安装的 GraXpert 降噪模型抑制图像噪声。"},
    search_aliases=["Denoise", "Noise Reduction", "去噪"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "输入图像路径"})},
    outputs={"image": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Denoised image path", "zh": "降噪图像路径"})},
    parameters=(
        NodeParameterFactory.create_float_parameter(
            id="denoise_strength",
            title={"en": "Denoise strength", "zh": "降噪强度"},
            default=0.5,
            min=0.0,
            max=1.0,
            step=0.01,
            description={"en": "Lower if fine detail looks too smooth.", "zh": "调高可增强降噪效果。微弱纹理消失时适当调低。"},
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_ai_denoising_node,
)
