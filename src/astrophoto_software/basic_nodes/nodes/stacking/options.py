"""Shared normalization parameters for stacking nodes."""

from astrophoto.node_sdk import NumberField, Parameter, Select, Text

NORMALIZATION = Parameter.choice(
    "normalization",
    label=Text("Normalization", "归一化"),
    default="none",
    options=("none", "additive", "multiplicative", "additive_scaling", "multiplicative_scaling"),
    description=Text(
        "Match each frame or plane to a reference frame using additive or multiplicative levels and optional dispersion scaling.",
        "使用加性、乘性或附带离散度缩放的匹配方式，将各帧或通道匹配到参考帧。",
    ),
)
REFERENCE_FRAME = Parameter.integer(
    "reference_frame",
    label=Text("Reference Frame", "参考帧"),
    default=0,
    min=0,
    step=1,
    description=Text(
        "Zero-based index of the frame used as the normalization reference.",
        "作为归一化参考的帧索引，从 0 开始。",
    ),
)
ACTIVE_NORMALIZATIONS = ("additive", "multiplicative", "additive_scaling", "multiplicative_scaling")
NORMALIZATION_PARAMETERS = (NORMALIZATION, REFERENCE_FRAME)
NORMALIZATION_CONTROLS = (
    Select(NORMALIZATION, advanced=True, labels=(Text("None", "无"), Text("Additive", "加法"), Text("Multiplicative", "乘法"), Text("Additive + scaling", "加法与缩放"), Text("Multiplicative + scaling", "乘法与缩放"))),
    NumberField(REFERENCE_FRAME, advanced=True, visible_when=(NORMALIZATION, ACTIVE_NORMALIZATIONS)),
)
