"""Exercise two rectangle meanings and point sampling in the isolated FITS bundle."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Parameter, PointsSelector, Preview, RectSelector

from . import CATEGORY


def spatial_node(name, title, field, kind, operation, *, crop_result=False):
    """Bind the same viewer to independent geometry parameters."""
    image = Input("image", "IMAGE_PATH", preview=True)
    result = Output("result", "IMAGE_PATH", generated=True, preview=True)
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

    return NodeDefinition(category=CATEGORY, node_id=name, display_name=title, inputs=(image,), outputs=(result,),
                          parameters=(parameter,), components=(view, editor),
                          translations={"zh-CN": {"title": "裁剪", "area": "裁剪区域", "image": "输入", "result": "结果"}} if crop_result else {},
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


NODES = (
    spatial_node("TestCrop", "Crop", "area", "Rect", crop, crop_result=True),
    spatial_node("TestSubtractPointMean", "Subtract Point Mean", "sample_points", "Points", subtract_points),
    spatial_node("TestSubtractRegionMean", "Subtract Region Mean", "background_reference", "Rect",
                 lambda pixels, area: pixels - crop(pixels, area).mean(axis=(-2, -1), keepdims=True)),
)
