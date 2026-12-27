# Siril 自动拉伸节点模板

[node模板化设计](plan.md) · [原始样板 auto_stretch.py](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py)

这是供评审的目标写法。开发者在节点文件中维护端口、参数和双语文案。前端和 [MCP](mcp.md) 共用这份声明。节点介绍的首句独立说明用途，供搜索结果直接展示。

```python
"""Apply Siril auto-stretch to a single image or each frame of a sequence."""

from astrophoto.nodes import (
    IMAGE_PATH,
    BatchExecutionPolicy,
    Input,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
)

from ...adapter.driver import Siril


SHADOWS_CLIPPING_PARAMETER = Parameter.float(
    id="shadowsclip",
    title={"en": "Shadows Clip", "zh": "暗部截断"},
    description={
        "en": "Offset the black point from the histogram peak in units of σ. "
              "Raising the value clips more shadows to black. If faint edges disappear, "
              "keep Target Background fixed and try a more negative value on the original input.",
        "zh": "以直方图主峰为基准，用标准差（σ）表示黑场偏移。调高会截去更多暗部细节。"
              "若星云边缘消失，先保持目标背景不变，用原图尝试更负的值。",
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
        "en": "Set the sky brightness after adjusting Shadows Clip. Raise it to reveal "
              "faint structures or lower it if the sky looks washed out. "
              "This cannot restore clipped detail.",
        "zh": "确定暗部截断后，再调整拉伸后的天空亮度。微弱结构太暗时调高，背景发灰时调低。"
              "调高亮度无法恢复已截掉的细节。",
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
        "en": "Keep RGB channels linked after color calibration. Stretching each channel "
              "independently can change white balance. No effect on grayscale images.",
        "zh": "校色后请保持开启，让 RGB 通道共用拉伸曲线。关闭后各通道独立拉伸，可能改变白平衡。"
              "对灰度图无影响。",
    },
    default=True,
)


def run_siril_auto_stretch_node(
    siril: Siril,
    shadowsclip: float,
    targetbg: float,
    linked: bool,
) -> None:
    """Build the auto-stretch command for the current frame.

    Args:
        siril: Adapter bound to the current frame by the SDK.
        shadowsclip: Black point offset in units of sigma.
        targetbg: Target background brightness after stretching.
        linked: Whether RGB channels share one stretch curve.
    """
    siril.execute(
        "autostretch",
        "-linked" if linked else None,
        shadowsclip,
        targetbg,
    )


SIRIL_AUTO_STRETCH_NODE_DEFINITION = NodeDefinition(
    id="AstroPhotoSirilAutoStretch",
    title={"en": "Siril Auto Stretch", "zh": "Siril 自动拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={
        "en": "Stretch linear images to reveal faint nebulae and galaxy outskirts. "
              "Siril adjusts the black point and midtones. Use preview stretch only "
              "if downstream processing still requires linear data.",
        "zh": "拉伸线性图像，显现暗淡的星云和星系外围结构。"
              "Siril 自动调整黑场和中间调。若下游仍需线性数据且只想查看细节，请仅开启预览拉伸。",
    },
    search_aliases=[
        "AutoStretch", "Histogram Stretch", "Nonlinear Stretch",
        "直方图拉伸", "非线性拉伸", "暗部增强",
    ],
    inputs={
        "image": Input(
            type=IMAGE_PATH,
            title={"en": "Input Image Path", "zh": "输入图像路径"},
            description={
                "en": "Connect a linear grayscale or RGB image.",
                "zh": "连接待拉伸的线性灰度或 RGB 图像。",
            },
        ),
    },
    outputs={
        "image": Output(
            type=IMAGE_PATH,
            title={"en": "Output Image Path", "zh": "输出图像路径"},
            description={
                "en": "Nonlinear image after stretching.",
                "zh": "拉伸后的非线性图像。",
            },
        ),
    },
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

`Input` 和 `Output` 的 `type` 必填，`title` 和 `description` 各自可选。只有输入声明 `required`，默认值为 `True`。必接输入和输出省略文案时可简写为 `inputs={"image": IMAGE_PATH}` 和 `outputs={"image": IMAGE_PATH}`。可选输入显式写 `required=False`。

`BatchExecutionPolicy("image")` 让 SDK 派生批量节点，按序列逐帧调用同一函数。`Preview(stretch="none")` 直接显示拉伸结果，避免二次拉伸。

## parameters 与 UI 自动适配

SDK 按 `parameters` 的声明顺序生成控件。省略 `ui` 时，由参数类型和取值范围决定默认控件。前端复用现有控件，直接读取参数声明中的默认值、上下限、步长和选项。

| 参数声明 | 默认控件 | 可手动指定 |
|---|---|---|
| `float`、`int` 同时有 `min` 和 `max` | 滑块和数值输入框 | `UI.slider()`、`UI.number()` |
| `float`、`int` 缺少任一边界 | 数值输入框 | `UI.number()` |
| `boolean` | 开关 | `UI.toggle()` |
| `choice` | 下拉选择器 | `UI.select()`、`UI.segmented()` |
| `string` 普通文本 | 文本输入框 | 沿用默认控件 |

本例无需指定控件。「暗部截断」和「目标背景」显示为可输入数值的滑块，步长分别为 `0.1` 和 `0.01`。「联动通道」显示为开关。重置时恢复各参数的 `default`。

### 手动指定控件

若希望「目标背景」只显示数值输入框，在显式导入列表中加入 `UI`，并在原有的 `TARGET_BACKGROUND_PARAMETER` 声明中增加一行 `ui=UI.number(),`。删除这一行即可恢复自动选择。

显式指定的控件优先。SDK 在注册时检查兼容性，例如给缺少上限的参数指定滑块时，报错指出参数 ID 和缺失的边界。控件选择不改变参数类型、取值范围或执行函数收到的值。

可用 `advanced=True` 将参数放入高级设置，用 `visible_when` 根据其他参数的值控制显示。折叠或隐藏控件时保留已有值。

### 标签与帮助

控件标签取当前语言的 `title`。提示优先显示 `summary`，缺省时取 `description` 首句。只提供 `description` 也能查看完整说明，无需另写摘要或提示。前端只在有额外内容时展示可展开的详情。MCP 返回参数定义和调节说明，省略控件及布局配置。

## 前端与 MCP 调参

前端控件和 MCP 的 `update_node` 按参数 ID 修改同一画布实例的值。沿用 [MCP 第二轮预览](mcp.md) 的设置，将 `targetbg` 调到 `0.35`，保持 `shadowsclip=-2.8`。节点根据 `linked` 组合命令。

| 联动通道 | 交给 Siril 执行的命令 |
|---|---|
| 开启 | `autostretch -linked -2.8 0.35` |
| 关闭 | `autostretch -2.8 0.35` |

关闭联动时，节点用 `None` 表示省略该开关。适配器按 `arg is not None` 过滤参数，保留其余参数的顺序和合法零值（`0`、`0.0`）。

## 执行分工

- **SDK** 注册时核对参数 ID 与函数形参。试算和正式执行时，SDK 把当前帧的只读输入路径、独立输出路径和取消检查交给适配器，向节点函数注入 `siril` 及按参数 ID 绑定的同名关键字参数。
- **节点** 决定算法、选项和参数顺序。命令名由节点代码指定，前端和 MCP 只能设置已声明的参数。
- **Siril 适配器** 管理 CLI 会话，接收 SDK 提供的输入和输出位置。目标方案从节点 NPY 工作缓存准备临时 FITS，执行节点声明的命令，再将结果写入输出 NPY。适配器负责超时、取消和临时文件清理；素材库仍使用 Zarr。缓存方案见[节点缓存设计](../2026-12-20_AstroPhoto节点SDK/cache.md)，当前源码仍需迁移。
