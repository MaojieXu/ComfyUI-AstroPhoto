"""Multiply FITS pixel values without clipping."""

from .transform import image_node, number

NODE = image_node(
    "Multiply Pixels",
    "像素乘法",
    lambda x, factor: x * factor,
    (number("factor", 2.0, 0.0, 10.0, 0.1, "乘法系数", "Scale each pixel value by this factor.", "设置像素值的缩放系数。"),),
)
