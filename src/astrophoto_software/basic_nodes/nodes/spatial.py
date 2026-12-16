"""Crop images and subtract a background measured from a region or points."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Parameter, PointsSelector, Preview, RectSelector


def spatial_node(name, title, field, kind, operation, *, description, zh_title, zh_field, zh_description, crop_result=False):
    """Bind the same viewer to independent geometry parameters."""
    image = Input("image", "IMAGE_PATH", preview=True)
    result = Output("result", "IMAGE_PATH", generated=True, preview=True, description=description)
    parameter = Parameter(field, kind, relative_to=image, display_name="Crop area" if crop_result else None)
    view = Preview(image, result, default=image)
    editor = (RectSelector(view, parameter, crop_output=result if crop_result else None)
              if kind == "Rect" else PointsSelector(view, parameter))

    def run(ctx):
        pixels, header = ctx.env.load(ctx[image])
        # Selectors use the displayed top-left origin, even for bottom-up FITS.
        reverse = str(header.get("ROWORDER", "")).strip().upper() != "TOP-DOWN"
        data = pixels[..., ::-1, :] if reverse else pixels
        output = operation(data, ctx[parameter])
        ctx.env.save(output[..., ::-1, :] if reverse else output, header, ctx.output_path(result))

    return NodeDefinition(node_id=name, display_name=title, inputs=(image,), outputs=(result,),
                          parameters=(parameter,), components=(view, editor),
                          description=description,
                          translations={"zh-CN": {"title": zh_title, field: zh_field, "description": zh_description,
                                                  "image": "输入", "result": "结果", "result.description": zh_description}},
                          execution=Batch(source=image, require_same_size=True), backend=run, output_size=cropped_size if crop_result else None)


def cropped_size(port, sizes, params):
    """Describe the full-resolution output relative to this input."""
    return params["area"][2:] if params["area"] else sizes["image"]


def crop(pixels, area):
    """Extract an exact rectangle or keep the full input."""
    if area is None:
        return pixels
    x, y, w, h = area
    if x+w > pixels.shape[-1] or y+h > pixels.shape[-2]:
        raise ValueError(f"Rectangle {area} exceeds image shape {pixels.shape}")
    return pixels[..., y:y+h, x:x+w]


def subtract_points(pixels, points):
    """Subtract the selected per-channel sample mean."""
    if not points:
        raise ValueError("Point mean requires at least one sample point")
    xs, ys = zip(*points, strict=True)
    return pixels - pixels[..., ys, xs].mean(axis=-1)[..., None, None]


CROP = spatial_node(
    "AstroPhotoCrop", "Crop", "area", "Rect", crop, crop_result=True,
    description="Keep the selected rectangle or the full image if no area is selected.",
    zh_title="裁剪", zh_field="裁剪区域", zh_description="保留所选矩形区域，未选区域时保留整张图像。",
)
SUBTRACT_POINT_MEAN = spatial_node(
    "AstroPhotoSubtractPointMean", "Subtract Point Mean", "sample_points", "Points", subtract_points,
    description="Subtract the mean of the selected points from each channel.",
    zh_title="减去采样点均值", zh_field="采样点", zh_description="从每个通道减去该通道所选采样点的均值。",
)
SUBTRACT_REGION_MEAN = spatial_node(
    "AstroPhotoSubtractRegionMean", "Subtract Region Mean", "background_reference", "Rect",
    lambda pixels, area: pixels - crop(pixels, area).mean(axis=(-2, -1), keepdims=True),
    description="Subtract the mean of the reference region from each channel.",
    zh_title="减去区域均值", zh_field="参考区域", zh_description="从每个通道减去该通道参考区域的均值。",
)
