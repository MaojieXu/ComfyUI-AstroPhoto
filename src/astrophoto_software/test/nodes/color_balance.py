"""Color Balance for FITS test workflows."""

from .imaging import image_node, number


def process(x, scale, red_gain, green_gain, blue_gain):
    """Color Balance with spatial arguments in original pixels."""
    import numpy as np

    if x.ndim != 3 or x.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {x.shape}")
    return x * np.asarray([red_gain, green_gain, blue_gain], dtype=x.dtype)[:, None, None]


NODE = image_node(
    "Color Balance",
    "色彩平衡",
    "Color",
    process,
    (
        number("red_gain", 1.0, 0, 4, 0.01, "红增益", "Increase red gain to correct a weak channel.", "增大以补偿通道偏弱。"),
        number("green_gain", 1.0, 0, 4, 0.01, "绿增益", "Increase green gain to correct a weak channel.", "增大以补偿通道偏弱。"),
        number("blue_gain", 1.0, 0, 4, 0.01, "蓝增益", "Increase blue gain to correct a weak channel.", "增大以补偿通道偏弱。"),
    ),
)
