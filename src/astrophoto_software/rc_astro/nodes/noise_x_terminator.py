"""Denoise small and large structures together or separately."""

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

from ..adapter.driver import RcAstroFrameAdapter

SEPARATION_MODE_CONTROL = NodeParameterFactory.create_choice_parameter(
    id="separation_mode",
    title={"en": "Separation", "zh": "分离模式"},
    default="Combined",
    options=("Combined", "Color", "Frequency", "ColorFrequency"),
    description={
        "en": "Combined, intensity/color, high/low frequencies, or both.",
        "zh": "Combined 统一处理，Color 分离亮度与色度，Frequency 分离高低频，ColorFrequency 同时分离。",
    },
)


def run_rc_astro_noise_x_terminator_node(
    frame_operation_adapter: RcAstroFrameAdapter,
    selected_model_version: Annotated[float, "model_version"],
    separation_mode_name: Annotated[str, "separation_mode"],
    combined_denoise_strength: Annotated[float, "denoise"],
    denoise_intensity_value: Annotated[float, "denoise_intensity"],
    denoise_color_value: Annotated[float, "denoise_color"],
    denoise_high_freq_value: Annotated[float, "denoise_high_freq"],
    denoise_low_freq_value: Annotated[float, "denoise_low_freq"],
    denoise_intensity_high_freq_value: Annotated[float, "denoise_intensity_high_freq"],
    denoise_intensity_low_freq_value: Annotated[float, "denoise_intensity_low_freq"],
    denoise_color_high_freq_value: Annotated[float, "denoise_color_high_freq"],
    denoise_color_low_freq_value: Annotated[float, "denoise_color_low_freq"],
    frequency_scale_value: Annotated[float, "frequency_scale"],
    denoise_iteration_count: Annotated[int, "iterations"],
    tile_overlap_fraction: Annotated[float, "overlap"],
) -> None:
    """Bind the native NoiseXTerminator operation.

    Args:
        frame_operation_adapter: Current RC Astro frame.
        selected_model_version: Licensed version or zero for automatic selection.
        separation_mode_name: Selected channel and frequency controls.
        combined_denoise_strength: Strength when separation is off.
        denoise_intensity_value: Denoise Intensity.
        denoise_color_value: Denoise Color.
        denoise_high_freq_value: Denoise HF.
        denoise_low_freq_value: Denoise LF.
        denoise_intensity_high_freq_value: Denoise HF Intensity.
        denoise_intensity_low_freq_value: Denoise LF Intensity.
        denoise_color_high_freq_value: Denoise HF Color.
        denoise_color_low_freq_value: Denoise LF Color.
        frequency_scale_value: HF/LF Scale.
        denoise_iteration_count: Number of passes.
        tile_overlap_fraction: Shared tile fraction.
    """
    strengths_by_mode = {
        "Combined": {"dn": combined_denoise_strength},
        "Color": {"di": denoise_intensity_value, "dc": denoise_color_value},
        "Frequency": {"dhf": denoise_high_freq_value, "dlf": denoise_low_freq_value, "fs": frequency_scale_value},
        "ColorFrequency": {
            "dihf": denoise_intensity_high_freq_value,
            "dilf": denoise_intensity_low_freq_value,
            "dchf": denoise_color_high_freq_value,
            "dclf": denoise_color_low_freq_value,
            "fs": frequency_scale_value,
        },
    }
    frame_operation_adapter.bind_product_request(
        "nxt", selected_model_version, it=denoise_iteration_count, overlap=tile_overlap_fraction, **strengths_by_mode[separation_mode_name]
    )


RC_ASTRO_NOISE_X_TERMINATOR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoRcAstroNoiseXTerminator",
    title={"en": "RC Astro NoiseXTerminator", "zh": "RC Astro NoiseXTerminator 降噪"},
    category={"en": "RC Astro", "zh": "RC Astro"},
    description={"en": "Denoise small and large structures together or separately.", "zh": "统一降噪，或按亮度、色度和空间频率分别调整。"},
    search_aliases=["NXT", "NoiseXTerminator", "降噪"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "图像路径"})},
    outputs={"image": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "图像路径"})},
    parameters=(
        NodeParameterFactory.create_float_parameter(
            id="model_version",
            title={"en": "Model version", "zh": "模型版本"},
            description={"en": "Use 0 for the default. Check licensed versions in Software.", "zh": "0 使用默认模型。可用版本见软件管理。"},
            default=0.0,
            min=0.0,
            step=0.1,
            ui="number",
            advanced=True,
        ),
        SEPARATION_MODE_CONTROL,
        NodeParameterFactory.create_float_parameter(
            id="denoise",
            title={"en": "Denoise", "zh": "降噪强度"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("Combined",)),
            description={"en": "Denoise strength.", "zh": "降噪强度，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_intensity",
            title={"en": "Denoise Intensity", "zh": "亮度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("Color",)),
            description={"en": "Intensity denoise strength.", "zh": "亮度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_color",
            title={"en": "Denoise Color", "zh": "色度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("Color",)),
            description={"en": "Chrominance denoise strength.", "zh": "色度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_high_freq",
            title={"en": "Denoise HF", "zh": "高频降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("Frequency",)),
            description={"en": "High-frequency (small scale) denoise strength.", "zh": "高频降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_low_freq",
            title={"en": "Denoise LF", "zh": "低频降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("Frequency",)),
            description={"en": "Low-frequency (large scale) denoise strength.", "zh": "低频降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_intensity_high_freq",
            title={"en": "Denoise HF Intensity", "zh": "高频亮度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("ColorFrequency",)),
            description={"en": "High-frequency (small scale) intensity denoise strength.", "zh": "高频亮度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_intensity_low_freq",
            title={"en": "Denoise LF Intensity", "zh": "低频亮度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("ColorFrequency",)),
            description={"en": "Low-frequency (large scale) intensity denoise strength.", "zh": "低频亮度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_color_high_freq",
            title={"en": "Denoise HF Color", "zh": "高频色度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("ColorFrequency",)),
            description={"en": "High-frequency (small scale) color denoise strength.", "zh": "高频色度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="denoise_color_low_freq",
            title={"en": "Denoise LF Color", "zh": "低频色度降噪"},
            default=0.9,
            min=0,
            max=1,
            step=0.01,
            visible_when=(SEPARATION_MODE_CONTROL, ("ColorFrequency",)),
            description={"en": "Low-frequency (large scale) color denoise strength.", "zh": "低频色度降噪，细节损失时降低强度。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="frequency_scale",
            title={"en": "HF/LF Scale", "zh": "频率分离尺度"},
            default=5,
            min=1,
            max=100,
            step=0.1,
            visible_when=(
                SEPARATION_MODE_CONTROL,
                (
                    "Frequency",
                    "ColorFrequency",
                ),
            ),
            description={"en": "Pixel scale of the low/high frequency transition band.", "zh": "高低频分界尺度，单位为像素。"},
        ),
        NodeParameterFactory.create_integer_parameter(
            id="iterations",
            title={"en": "Iterations", "zh": "迭代次数"},
            default=2,
            min=1,
            max=5,
            step=1,
            description={"en": "Number of denoising iterations to perform.", "zh": "迭代次数越多，处理耗时越长。"},
        ),
        NodeParameterFactory.create_float_parameter(
            id="overlap",
            title={"en": "Tile Overlap", "zh": "图块重叠比例"},
            default=0.2,
            min=0,
            max=0.5,
            step=0.01,
            advanced=True,
            description={"en": "Fractional overlap between adjacent tiles.", "zh": "增大图块重叠范围可减轻拼接痕迹，但耗时增加。"},
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_rc_astro_noise_x_terminator_node,
)
