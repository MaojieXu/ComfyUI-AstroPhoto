"""Assemble uniform FITS controls and publish generated products for basic nodes."""

from astrophoto.workflow import Batch, Input, NodeDefinition, NumberField, Output, Parameter, PointsSelector, Preview, Slider, Toggle


def number(name, default, low, high, step, label, help_en, help_zh):
    """Describe a numeric control and its effect in both languages."""
    field = Parameter(
        name,
        "Int" if isinstance(default, int) else "Float",
        default,
        low,
        high,
        step,
        display_name=name.replace("_", " ").title(),
        description=help_en,
        tuning=(help_en,),
    )
    return field, {name: label, name + ".description": help_zh, name + ".tuning": (help_zh,)}


def image_node(title, chinese, operation, controls=(), *, auxiliary=None, unit=False, align=False, samples=False,
               stack=False, preserve_gaps=False):
    """Bind one frame, a fixed reference or a complete sequence to the declared algorithm."""
    import numpy as np

    source = Input("frames", "FOLDER_PATH", preview=True) if stack else Input("image", "IMAGE_PATH", preview=True)
    reference = Input("reference", "IMAGE_PATH", preview=True)
    inputs = (source, reference) if align else (source,)
    result = Output("result", "IMAGE_PATH", generated=True, preview=True, description=f"FITS image produced by {title}.",
                    display_range=(0.0, 1.0) if unit else None)
    outputs = [result]
    locale = {"title": chinese, "description": chinese, source.id: "序列" if stack else "图像", "result": "结果"}
    locale["result.description"] = f"{chinese}输出的 FITS 图像。"
    if align:
        locale["reference"] = "参考图"
    if auxiliary:
        name, label = auxiliary
        outputs.append(Output(name, "IMAGE_PATH", generated=True, preview=True,
                              description=f"{title} {name.replace('_', ' ')}.", display_range=None if samples else (0.0, 1.0)))
        locale[name] = label
        locale[name + ".description"] = f"{chinese}生成的{label}。"

    parameters = []
    components = []
    for field, labels in controls:
        parameters.append(field)
        locale.update(labels)
        if field.type == "Boolean":
            components.append(Toggle(field))
        else:
            components.append(NumberField(field) if field.min is None else Slider(field))
    viewer = Preview(*inputs, *outputs, default=source if samples else result)
    components.append(viewer)
    if samples:
        points = Parameter(
            "sample_points",
            "Points",
            relative_to=source,
            description="Empty selects automatic sampling.",
            tuning=("Avoid stars and nebulosity.",),
        )
        parameters.append(points)
        components.append(PointsSelector(viewer, points))
        locale.update(
            {"sample_points": "采样点", "sample_points.description": "清空后自动采样。", "sample_points.tuning": ("避开恒星和星云。",)}
        )

    def run(ctx):
        kwargs = {field.id: ctx[field] for field in parameters}
        if stack:
            data, header = operation(ctx.env, ctx[source], ctx.checkpoint, **kwargs)
        else:
            pixels, header = ctx.env.load(ctx[source])
            if align:
                target, target_header = ctx.env.load(ctx[reference])
                data = operation(pixels, header, target, target_header, ctx.preview_scale, **kwargs)
                # The reference supplies the coordinate grid, not the exposure metadata.
                for key in ("EXPTIME", "EXPOSURE", "DATE-OBS", "FILTER", "GAIN", "BUNIT", "INSTRUME"):
                    if key in header:
                        target_header[key] = header[key]
                    else:
                        target_header.pop(key, None)
                header = target_header
            else:
                if samples and str(header.get("ROWORDER", "")).upper() != "TOP-DOWN":
                    kwargs["sample_points"] = [(x, pixels.shape[-2] - 1 - y) for x, y in kwargs["sample_points"] or ()]
                # Fill missing samples only while filtering, then restore the original gaps.
                missing = None
                if preserve_gaps:
                    missing = ~np.isfinite(pixels)
                    if missing.any():
                        from scipy.ndimage import distance_transform_edt

                        h, w = pixels.shape[-2:]
                        for plane, gaps in zip(pixels.reshape(-1, h, w), missing.reshape(-1, h, w), strict=True):
                            if gaps.any() and not gaps.all():
                                nearest = distance_transform_edt(gaps, return_distances=False, return_indices=True)
                                plane[gaps] = plane[tuple(nearest[:, gaps])]
                data = operation(pixels, ctx.preview_scale, **kwargs)
                if missing is not None:
                    data[missing] = np.nan
        for port, array in zip(outputs, data if auxiliary else (data,), strict=True):
            ctx.checkpoint()
            metadata = header.copy()
            if port.id in ("mask", "rejection_map"):
                metadata.pop("BUNIT", None)
                if array.ndim == 2:
                    metadata.pop("CTYPE3", None)
            ctx.env.save(np.asarray(array, dtype=np.float32), metadata, ctx.output_path(port))

    return NodeDefinition(
        node_id="AstroPhoto" + title.replace(" ", ""),
        display_name=title,
        description=title + " on FITS data",
        inputs=inputs,
        outputs=tuple(outputs),
        parameters=tuple(parameters),
        components=tuple(components),
        translations={"zh-CN": locale},
        backend=run,
        execution=None if stack else Batch(source, require_same_size=samples),
        require_same_size=stack,
        output_size=(lambda port, sizes, params: sizes["reference"]) if align else None,
    )
