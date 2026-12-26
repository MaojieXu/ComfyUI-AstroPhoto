# Siril 自动拉伸节点模板

[node模板化设计](plan.md) · [原始样板 auto_stretch.py](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py)

以下是目标写法，供评审。节点在一个 Python 文件中声明端口、双语文案、参数和执行函数。示例中的字典端口和按名称取路径需要 SDK 支持。

```python
"""Apply Siril auto-stretch to a single image or each frame of a sequence."""

from astrophoto.nodes import (
    IMAGE_PATH,
    BatchExecutionPolicy,
    NodeDefinition,
    NodeExecutionContext,
    Parameter,
    Preview,
)


SHADOWS_CLIPPING_PARAMETER = Parameter.float(
    id="shadowsclip",
    title={"en": "Shadows Clip", "zh": "暗部截断"},
    description={
        "en": "Set the black point relative to the main histogram peak in units of σ. "
              "Raising it from -2.8 to -2.5 clips more shadows to black. "
              "If faint edges of a nebula disappear, try -3.1 on the original input. "
              "More background noise may become visible.",
        "zh": "以直方图主峰为基准，用标准差（σ）表示黑场偏移。"
              "从 -2.8 调高到 -2.5，会让更多暗部变成纯黑。"
              "若星云边缘消失，可用原图尝试 -3.1，保留更多暗部细节，但背景噪声也可能更明显。",
    },
    default=-2.8,
    min=-10.0,
    max=10.0,
    step=0.1,
)

TARGET_BACKGROUND_PARAMETER = Parameter.float(
    id="targetbg",
    title={"en": "Target Background", "zh": "目标背景"},
    description={
        "en": "Set the target sky brightness after stretching on a scale from 0 to 1. "
              "Raise it to reveal faint structures or lower it if the sky looks washed out. "
              "Compare the same patch of empty sky each time. Raising this value cannot "
              "recover detail already clipped to black.",
        "zh": "设置拉伸后天空背景的目标亮度，取值为 0 到 1。"
              "微弱结构太暗时可调高，背景发灰时可调低。每次对比同一块无星背景。"
              "若细节已被截成纯黑，调高目标背景也无法恢复。",
    },
    default=0.25,
    min=0.0,
    max=1.0,
    step=0.01,
)

LINKED_CHANNELS_PARAMETER = Parameter.boolean(
    id="linked",
    title={"en": "Linked Channels", "zh": "联动通道"},
    description={
        "en": "Enable to stretch red, green and blue with the same curve. "
              "Disable to stretch each channel independently, which can change star colors "
              "and white balance. Keep enabled after color calibration. "
              "This setting has no effect on grayscale images.",
        "zh": "开启时，红、绿、蓝三个通道共用一条拉伸曲线。"
              "关闭时，各通道独立拉伸，可能改变恒星颜色和白平衡。"
              "完成颜色校准后请保持开启。此设置对单通道灰度图无影响。",
    },
    default=True,
)


def run_siril_auto_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Stretch one frame into the output directory assigned by the SDK.

    Args:
        node_execution_context: Paths, parameters and cancellation check for this frame.
    """
    node_execution_context.software_environment_context.run_autostretch_operation(
        node_execution_context["image"],
        node_execution_context.get_output_path("image"),
        shadows_clipping_value=node_execution_context[SHADOWS_CLIPPING_PARAMETER],
        target_background_value=node_execution_context[TARGET_BACKGROUND_PARAMETER],
        is_linked_channels=node_execution_context[LINKED_CHANNELS_PARAMETER],
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


SIRIL_AUTO_STRETCH_NODE_DEFINITION = NodeDefinition(
    id="AstroPhotoSirilAutoStretch",
    title={"en": "Siril Auto Stretch", "zh": "Siril 自动拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={
        "en": "Use Siril to stretch a linear image and reveal faint nebulosity or the "
              "outer regions of a galaxy. Siril automatically adjusts the black point "
              "and midtones. Downstream nodes receive a nonlinear image. "
              "To inspect the image while keeping the data linear, use preview stretch only.",
        "zh": "用 Siril 拉伸线性图像，显现暗淡的星云和星系外围结构。"
              "Siril 自动调整黑场和中间调，向下游节点输出非线性图像。"
              "若只想查看细节并保留线性数据，请仅开启预览拉伸。",
    },
    search_aliases=[
        "AutoStretch", "Histogram Stretch", "Nonlinear Stretch",
        "直方图拉伸", "非线性拉伸", "暗部增强",
    ],
    inputs={"image": IMAGE_PATH},
    outputs={"image": IMAGE_PATH},
    parameters=(
        SHADOWS_CLIPPING_PARAMETER,
        TARGET_BACKGROUND_PARAMETER,
        LINKED_CHANNELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=Preview(stretch="none"),
    execute=run_siril_auto_stretch_node,
)
```

## 端口与执行

输入和输出都叫 `image`，分别指向两个独立的 Zarr 目录。`node_execution_context["image"]` 返回只读输入路径，`get_output_path("image")` 返回 SDK 分配的输出路径。批量执行时，SDK 按输入序列逐帧调用同一函数。

Siril 适配器将输入解压为临时 TIFF32，调用 Siril 自动拉伸，将输出 TIFF32 压缩写入指定的 Zarr 目录，最后清理临时文件。预览默认直接显示输出，避免二次拉伸。

## 搜索与调参

SDK 合并中英文标题和可选的 `search_aliases`，供前端与 MCP 的 `list_node` 搜索。界面按当前语言展示文案。Agent 通过 `get_node_definition` 读取功能、端口和参数帮助，通过 `add_node` 或 `update_node` 按参数 ID 设置值，例如 `{"parameters":{"targetbg":0.3,"linked":true}}`。
