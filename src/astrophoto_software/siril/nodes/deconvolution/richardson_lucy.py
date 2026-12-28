"""Estimate or define a point-spread function and restore image detail."""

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

from ...adapter.driver import SirilFrameAdapter

POINT_SPREAD_MODEL_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="model",
    title={"en": "PSF model", "zh": "点扩散函数"},
    description={
        "en": "Use a measured width for Gaussian or Moffat models. Star estimation requires detectable stars.",
        "zh": "高斯和莫法特使用星点宽度，stars 需要足够星点，盲估计较慢。",
    },
    default="gaussian",
    options=("gaussian", "moffat", "stars", "blind", "disc", "airy"),
)

STAR_WIDTH_PIXELS_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="fwhm",
    title={"en": "FWHM (px)", "zh": "半高全宽（像素）"},
    description={
        "en": "Enter the measured stellar full width at half maximum in pixels.",
        "zh": "高斯和莫法特采用实测星点宽度。",
    },
    default=3.0,
    min=0.1,
    max=100,
    step=0.1,
)

MOFFAT_SHAPE_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="beta",
    title={"en": "Moffat beta", "zh": "莫法特形状"},
    description={"en": "Control the decay of the Moffat profile wings.", "zh": "控制星点尾部的衰减。"},
    default=3.0,
    min=1.01,
    max=20,
    step=0.01,
)

APERTURE_DIAMETER_MM_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="diameter",
    title={"en": "Aperture (mm)", "zh": "口径（毫米）"},
    description={"en": "Set the clear aperture for the Airy model.", "zh": "用于 Airy 模型。"},
    default=100,
    min=1,
    max=10000,
    step=1,
)

FOCAL_LENGTH_MM_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="focal",
    title={"en": "Focal length (mm)", "zh": "焦距（毫米）"},
    description={"en": "Set the optical focal length for the Airy model.", "zh": "用于 Airy 模型。"},
    default=500,
    min=1,
    max=100000,
    step=1,
)

LIGHT_WAVELENGTH_NM_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="wavelength",
    title={"en": "Wavelength (nm)", "zh": "波长（纳米）"},
    description={"en": "Set the imaging wavelength for the Airy model.", "zh": "用于 Airy 模型。"},
    default=550,
    min=100,
    max=2000,
    step=1,
)

SENSOR_PIXEL_MICRONS_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="pixelsize",
    title={"en": "Pixel size (µm)", "zh": "像元尺寸（微米）"},
    description={"en": "Set the sensor pixel pitch for the Airy model.", "zh": "用于 Airy 模型。"},
    default=3.76,
    min=0.1,
    max=100,
    step=0.01,
)

REGULARIZATION_STRENGTH_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="alpha",
    title={"en": "Alpha", "zh": "正则化参数"},
    description={"en": "Tune for noise and inspect bright edges for ringing.", "zh": "按噪声水平调节，留意振铃。"},
    default=3000.0,
    min=0.001,
    max=100000,
    step=0.1,
)

DECONVOLUTION_ITERATION_COUNT_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="iterations",
    title={"en": "Iterations", "zh": "迭代次数"},
    description={"en": "Too many iterations can amplify noise.", "zh": "次数过多可能放大噪声。"},
    default=10,
    min=1,
    max=1000,
    step=1,
)

REGULARIZATION_METHOD_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="regularization",
    title={"en": "Regularization", "zh": "正则化"},
    description={
        "en": "Choose total variation, Hessian regularization or no regularization.",
        "zh": "选择总变分或海森矩阵正则化。",
    },
    default="none",
    options=("none", "tv", "fh"),
)

USE_MULTIPLICATIVE_UPDATE_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="multiplicative",
    title={"en": "Multiplicative update", "zh": "乘法迭代"},
    description={"en": "Disable to use gradient descent.", "zh": "关闭时使用梯度下降。"},
    default=False,
)


def run_siril_richardson_lucy_node(
    siril_frame_adapter: SirilFrameAdapter,
    point_spread_model: Annotated[str, "model"],
    star_width_pixels: Annotated[float, "fwhm"],
    moffat_shape_value: Annotated[float, "beta"],
    aperture_diameter_mm: Annotated[int, "diameter"],
    focal_length_mm: Annotated[int, "focal"],
    light_wavelength_nm: Annotated[int, "wavelength"],
    sensor_pixel_microns: Annotated[float, "pixelsize"],
    regularization_strength_value: Annotated[float, "alpha"],
    deconvolution_iteration_count: Annotated[int, "iterations"],
    regularization_method_name: Annotated[str, "regularization"],
    use_multiplicative_update: Annotated[bool, "multiplicative"],
) -> None:
    """Build the Siril commands for richardson-lucy deconvolution.

    Args:
        siril_frame_adapter: Commands for the current operation.
        point_spread_model: PSF model.
        star_width_pixels: FWHM (px).
        moffat_shape_value: Moffat beta.
        aperture_diameter_mm: Aperture (mm).
        focal_length_mm: Optical focal length used to calculate the Airy disk.
        light_wavelength_nm: Wavelength (nm).
        sensor_pixel_microns: Pixel size (µm).
        regularization_strength_value: Alpha.
        deconvolution_iteration_count: Iterations.
        regularization_method_name: Regularization.
        use_multiplicative_update: Multiplicative update.
    """
    if point_spread_model in ("stars", "blind"):
        siril_frame_adapter.run_frame_command("makepsf", point_spread_model)
    elif point_spread_model == "airy":
        siril_frame_adapter.run_frame_command(
            "makepsf",
            "manual",
            "-airy",
            f"-dia={aperture_diameter_mm}",
            f"-fl={focal_length_mm}",
            f"-wl={light_wavelength_nm}",
            f"-pixelsize={sensor_pixel_microns}",
        )
    else:
        siril_frame_adapter.run_frame_command(
            "makepsf",
            "manual",
            f"-{point_spread_model}",
            f"-fwhm={star_width_pixels}",
            f"-beta={moffat_shape_value}" if point_spread_model == "moffat" else None,
        )
    siril_frame_adapter.run_frame_command(
        "rl",
        f"-alpha={regularization_strength_value}",
        f"-iters={deconvolution_iteration_count}",
        None if regularization_method_name == "none" else f"-{regularization_method_name}",
        "-mul" if use_multiplicative_update else None,
    )
    siril_frame_adapter.run_frame_command("makepsf", "clear")


SIRIL_RICHARDSON_LUCY_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRichardsonLucy",
    title={"en": "Siril Richardson-Lucy Deconvolution", "zh": "Siril Richardson-Lucy 反卷积"},
    category={"en": "Deconvolution", "zh": "反卷积"},
    description={
        "en": "Estimate or define a point-spread function and restore image detail.",
        "zh": "用星点估计、盲估计或手动设置的点扩散函数恢复细节。",
    },
    search_aliases=["rl", "makepsf"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={
                "en": "Richardson-Lucy Deconvolution source (Input Image).",
                "zh": "Richardson-Lucy 反卷积的输入图像。",
            },
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={
                "en": "Richardson-Lucy Deconvolution result (Output Image).",
                "zh": "Richardson-Lucy 反卷积的输出图像。",
            },
        ),
    },
    parameters=(
        POINT_SPREAD_MODEL_PARAMETER,
        STAR_WIDTH_PIXELS_PARAMETER,
        MOFFAT_SHAPE_VALUE_PARAMETER,
        APERTURE_DIAMETER_MM_PARAMETER,
        FOCAL_LENGTH_MM_PARAMETER,
        LIGHT_WAVELENGTH_NM_PARAMETER,
        SENSOR_PIXEL_MICRONS_PARAMETER,
        REGULARIZATION_STRENGTH_VALUE_PARAMETER,
        DECONVOLUTION_ITERATION_COUNT_PARAMETER,
        REGULARIZATION_METHOD_NAME_PARAMETER,
        USE_MULTIPLICATIVE_UPDATE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_richardson_lucy_node,
)
