"""Siril business node for autostretch."""

from datetime import UTC, datetime
from sys import float_info

from ..commands import AUTOSTRETCH, Parameter

from .._dependencies import Input, LocalizedText, NodeDefinition, Output, PreviewConfig

PARAMETERS = (
    Parameter(
        "shadowsclip",
        "Shadows clip (σ)",
        -2.8,
        "Controls the clipping point relative to the background peak, in standard deviations.\n\nFor a typical dark-background image, if faint shadows are lost, try a smaller value (more negative); if the background remains too prominent, try a larger value.\n\nA smaller value usually preserves more shadow detail but may leave more background; a larger value clips more dark pixels and can lose faint detail.",
    ),
    Parameter(
        "targetbg",
        "Target background",
        0.25,
        "Controls the target normalized background brightness after stretching.\n\nIf the image appears too dark, try increasing it; if the background is too bright, try decreasing it.\n\nA smaller value produces a darker background; a larger value produces a brighter background and may make noise more visible. The range is 0–1.",
        0,
        1,
    ),
    Parameter(
        "linked",
        "Link RGB channels",
        True,
        "Controls whether RGB channels use linked stretch parameters.\n\nOn: preserve the relative color balance, especially after color calibration.\nOff: calculate parameters separately for each channel; this can change the white balance.\n\nIgnored for monochrome images.",
        rgb_only=True,
    ),
)


PARAMETER_TEXT_ZH = {
    "shadowsclip": (
        "阴影裁剪 (σ)",
        "控制裁剪点相对于背景峰值的位置，单位为标准差。\n\n对于常见的暗背景图像，暗弱细节丢失时可尝试减小数值（更负）；背景过于明显时可尝试增大数值。\n\n数值较小通常能保留更多暗部细节，但可能保留更多背景；数值较大会裁剪更多暗像素，可能丢失暗弱细节。",
    ),
    "targetbg": (
        "目标背景",
        "控制拉伸后的归一化目标背景亮度。\n\n图像过暗时可尝试增大；背景过亮时可尝试减小。\n\n数值较小会使背景更暗；数值较大会使背景更亮，也可能让噪声更明显。范围为 0–1。",
    ),
    "linked": (
        "联动 RGB 通道",
        "控制 RGB 通道是否使用联动的拉伸参数。\n\n开启：保持通道间的相对色彩平衡，尤其适用于颜色校准之后。\n关闭：分别计算各通道参数，可能改变白平衡。\n\n单色图像忽略此开关。",
    ),
}


def parameter_input(parameter):
    name, tooltip = PARAMETER_TEXT_ZH[parameter.name]
    options = {
        "default": parameter.default,
        "display_name": LocalizedText(parameter.label, name),
        "tooltip": LocalizedText(parameter.help, tooltip),
        "socketless": True,
    }
    if type(parameter.default) is bool:
        return Input(parameter.name, "Boolean", **options)
    # ComfyUI defaults omitted bounds to 0 and 2048. For unbounded
    # parameters show the full float range without imposing a Siril limit.
    return Input(
        parameter.name,
        "Float",
        step=0.01,
        round=False,
        min=parameter.minimum if parameter.minimum is not None else -float_info.max,
        max=parameter.maximum if parameter.maximum is not None else float_info.max,
        **options,
    )


def execute(cls, image_path, astrophoto_result_scope="", **values):
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import io

    from ....astrophoto.assets.library import locations
    from ....astrophoto.core.errors import StorageError
    from ....astrophoto.storage import manager
    from ....astrophoto.workflow.results import publish_formal_result

    owner = cls.result_scope(astrophoto_result_scope)
    values = {
        **{parameter.name: parameter.default for parameter in PARAMETERS},
        **values,
    }
    storage = cls.storage()
    source = {"kind": "external"}
    try:
        source_id, source_path = locations.resolve_input(storage, image_path)
        if source_id != str(source_path):
            source["asset_id"] = source_id
            source["kind"] = "asset"
        source["sha256"] = manager.file_hash(
            source_path, throw_exception_if_processing_interrupted
        )
    except StorageError:
        pass
    software = cls.runtime.processing_bundle.software
    try:
        siril = software.current()
        version = {
            "siril_version": siril.get("version"),
            "software_verified_at": siril.get("verified_at"),
        }
    except StorageError:
        version = {}
    workflow = (
        cls.hidden.extra_pnginfo.get("workflow")
        if isinstance(cls.hidden.extra_pnginfo, dict)
        else None
    )
    provenance = {
        "command_id": AUTOSTRETCH.name,
        "parameters": values,
        "source": source,
        **version,
        "node_id": str(cls.hidden.unique_id),
        "workflow_id": workflow.get("id") if isinstance(workflow, dict) else None,
        "created_at": datetime.now(UTC).isoformat(),
    }
    output, revision, result = cls.runtime.processing_bundle.previews.execute_current(
        owner,
        image_path,
        values,
        throw_exception_if_processing_interrupted,
        publish_formal=lambda scope, version, relative_key: publish_formal_result(
            storage,
            scope=scope,
            version=version,
            relative_key=relative_key,
            provenance=provenance,
        ),
    )
    return io.NodeOutput(
        str(output),
        result,
        ui={
            "astrophoto_node_result": [revision],
            "astrophoto_paths": [str(output), None],
        },
    )


def hidden_inputs():
    from comfy_api.latest import io

    return (io.Hidden.unique_id,)


DECLARATION = NodeDefinition(
    node_id="AstroPhotoSirilAutoStretch",
    display_name=LocalizedText(AUTOSTRETCH.title, "自动拉伸"),
    description=LocalizedText(
        AUTOSTRETCH.description, "根据背景自动计算非线性拉伸，显示暗弱细节。"
    ),
    category=AUTOSTRETCH.category,
    search_aliases=AUTOSTRETCH.search_aliases,
    inputs=(
        Input(
            "image_path",
            "IMAGE_PATH",
            display_name=LocalizedText("To stretch · File path", "待拉伸 · 文件路径"),
            tooltip=LocalizedText(
                "Connect a FITS image file (.fit, .fits or .fts) to stretch.",
                "连接需要拉伸的 FITS 图像文件（.fit、.fits、.fts）。",
            ),
        ),
    ),
    parameters=tuple(parameter_input(parameter) for parameter in PARAMETERS),
    extra_inputs=(
        Input(
            "astrophoto_result_scope",
            "String",
            default="",
            optional=True,
            socketless=True,
        ),
    ),
    outputs=(
        Output(
            "output_path",
            "IMAGE_PATH",
            display_name=LocalizedText("Stretched · File path", "拉伸结果 · 文件路径"),
            tooltip=LocalizedText(
                "Path of the stretched image.", "拉伸后图像的文件路径。"
            ),
        ),
        Output(
            "formal_result",
            "ASTROPHOTO_FORMAL_RESULT",
            display_name=LocalizedText("Formal result", "正式结果"),
            tooltip=LocalizedText(
                "Connect to Collect Result to add this run's result to the library.",
                "连接结果入库节点，将本次运行的结果添加到素材库。",
            ),
        ),
    ),
    preview=PreviewConfig(trigger="parameter_change"),
    backend=execute,
    with_node_context=True,
    hidden=hidden_inputs,
    is_output_node=True,
)
