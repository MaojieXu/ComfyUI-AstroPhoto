"""Exercise two rectangle meanings and point sampling in the isolated FITS bundle."""

from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Parameter, PointsSelector, Preview, RectSelector

from . import CATEGORY


def spatial_node(name, title, field, kind, operation, *, output_size=None):
    """Bind the same viewer to independent geometry parameters."""
    image = Input("image", "IMAGE_PATH", preview=True)
    result = Output("result", "IMAGE_PATH", generated=True, preview=True)
    parameter = Parameter(field, kind, relative_to=image)
    view = Preview(image, result, default=image)
    editor = RectSelector if kind == "Rect" else PointsSelector

    def run(ctx):
        pixels, header = ctx.env.load(ctx[image])
        # Selectors use the displayed top-left origin, even for bottom-up FITS.
        reverse = str(header.get("ROWORDER", "")).strip().upper() != "TOP-DOWN"
        data = pixels[..., ::-1, :] if reverse else pixels
        output = operation(data, ctx[parameter])
        ctx.env.save(output[..., ::-1, :] if reverse else output, header, ctx.output_path(result))

    return NodeDefinition(category=CATEGORY, node_id=name, display_name=title, inputs=(image,), outputs=(result,),
                          parameters=(parameter,), components=(view, editor(view=view, bind=parameter)),
                          execution=Batch(source=image, require_same_size=True), backend=run, output_size=output_size)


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
    spatial_node("TestCrop", "Crop", "area", "Rect", crop,
                 output_size=lambda port, sizes, params: params["area"][2:] if params["area"] else sizes["image"]),
    spatial_node("TestSubtractPointMean", "Subtract Point Mean", "sample_points", "Points", subtract_points),
    spatial_node("TestSubtractRegionMean", "Subtract Region Mean", "background_reference", "Rect",
                 lambda pixels, area: pixels - crop(pixels, area).mean(axis=(-2, -1), keepdims=True)),
)
