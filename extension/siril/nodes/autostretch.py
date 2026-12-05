"""Siril business node for autostretch."""

from sys import float_info

from ..commands import Parameter
from ..node_definition import NodeDefinition

PARAMETERS = (
    Parameter("shadowsclip", "Shadows clip (σ)", -2.8, "Controls the clipping point relative to the background peak, in standard deviations.\n\nFor a typical dark-background image, if faint shadows are lost, try a smaller value (more negative); if the background remains too prominent, try a larger value.\n\nA smaller value usually preserves more shadow detail but may leave more background; a larger value clips more dark pixels and can lose faint detail."),
    Parameter("targetbg", "Target background", 0.25, "Controls the target normalized background brightness after stretching.\n\nIf the image appears too dark, try increasing it; if the background is too bright, try decreasing it.\n\nA smaller value produces a darker background; a larger value produces a brighter background and may make noise more visible. The range is 0–1.", 0, 1),
    Parameter("linked", "Link RGB channels", True, "Controls whether RGB channels use linked stretch parameters.\n\nOn: preserve the relative color balance, especially after color calibration.\nOff: calculate parameters separately for each channel; this can change the white balance.\n\nIgnored for monochrome images.", rgb_only=True),
)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode
    from ....astrophoto.workflow.results import publish_formal_result

    FormalResult = io.Custom("ASTROPHOTO_FORMAL_RESULT")

    class SirilAutoStretchNode(SirilNode):
        command = COMMANDS["autostretch"]

        @classmethod
        def define_schema(cls):
            command = cls.command
            fields = []
            for parameter in command.parameters:
                options = dict(display_name=parameter.label, default=parameter.default, tooltip=parameter.help, socketless=True)
                if type(parameter.default) is bool:
                    fields.append(io.Boolean.Input(parameter.name, **options))
                else:
                    if parameter.name == "shadowsclip":
                        # ComfyUI defaults omitted bounds to 0 and 2048. These bounds
                        # describe float representation, not Siril parameter limits.
                        options.update(min=-float_info.max, max=float_info.max)
                    if parameter.minimum is not None:
                        options["min"] = parameter.minimum
                    if parameter.maximum is not None:
                        options["max"] = parameter.maximum
                    fields.append(io.Float.Input(parameter.name, step=0.01, round=False, **options))
            fields.append(cls.scope_input())
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name=command.title,
                category=command.category,
                search_aliases=command.search_aliases,
                description=command.description,
                inputs=[
                    ImagePath.Input("image_path", display_name="To stretch · File path", tooltip="Connect a FITS image file (.fit, .fits or .fts) to stretch."),
                    *fields,
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Stretched · File path", tooltip="Path of the stretched image."),
                         FormalResult.Output(id="formal_result", display_name="Formal result", tooltip="Connect to Collect Result to add this run's result to the library.")],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope="", **values):
            from comfy.model_management import throw_exception_if_processing_interrupted

            owner = cls.result_scope(astrophoto_result_scope)
            values = {**{parameter.name: parameter.default for parameter in cls.command.parameters}, **values}
            storage = cls.storage()
            output, revision, result = cls.runtime.processing_bundle.previews.execute_current(
                owner,
                image_path,
                values,
                throw_exception_if_processing_interrupted,
                publish_formal=lambda scope, version, relative_key: publish_formal_result(
                    storage, scope=scope, version=version, relative_key=relative_key),
            )
            return io.NodeOutput(str(output), result, ui={"astrophoto_node_result": [revision],
                                                         "astrophoto_paths": [str(output), None]})

    return SirilAutoStretchNode


DEFINITION = NodeDefinition(
    "autostretch",
    "AstroPhotoSirilAutoStretch",
    {
        "display_name": "自动拉伸",
        "description": "根据背景自动计算非线性拉伸，显示暗弱细节。",
        "inputs": {
            "image_path": {"name": "待拉伸 · 文件路径", "tooltip": "连接需要拉伸的 FITS 图像文件（.fit、.fits、.fts）。"},
            "shadowsclip": {"name": "阴影裁剪 (σ)", "tooltip": "控制裁剪点相对于背景峰值的位置，单位为标准差。\n\n对于常见的暗背景图像，暗弱细节丢失时可尝试减小数值（更负）；背景过于明显时可尝试增大数值。\n\n数值较小通常能保留更多暗部细节，但可能保留更多背景；数值较大会裁剪更多暗像素，可能丢失暗弱细节。"},
            "targetbg": {"name": "目标背景", "tooltip": "控制拉伸后的归一化目标背景亮度。\n\n图像过暗时可尝试增大；背景过亮时可尝试减小。\n\n数值较小会使背景更暗；数值较大会使背景更亮，也可能让噪声更明显。范围为 0–1。"},
            "linked": {"name": "联动 RGB 通道", "tooltip": "控制 RGB 通道是否使用联动的拉伸参数。\n\n开启：保持通道间的相对色彩平衡，尤其适用于颜色校准之后。\n关闭：分别计算各通道参数，可能改变白平衡。\n\n单色图像忽略此开关。"},
        },
        "outputs": {"0": {"name": "拉伸结果 · 文件路径", "tooltip": "拉伸后图像的文件路径。"},
                    "1": {"name": "正式结果", "tooltip": "连接结果入库节点，将本次运行的结果添加到素材库。"}},
    },
    load_node,
)
