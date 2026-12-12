"""Transport for Siril preview preparation, status and image reads."""

from base64 import b64encode
from functools import partial

from aiohttp import web

from ._dependencies import config, errors, fits, locations
from .commands import command_for
from .nodes.cropping import crop_frames
from .schemas import (AsinhPreview, AutoStretchPreview, CommandPreview, CropPreview, ResultPreview, SingleImagePreview,
                      command_parameters, parse_request, preview_id)


def crop_preview(service, _runtime, _request, body):
    preview = parse_request(CropPreview, body)
    source, kind, frame = preview.source, preview.kind, preview.frame
    names = []
    if kind == "folder":
        files = crop_frames(source)
        names = [file.name for file in files]
        path = next((file for file in files if file.name == frame), None) if frame else files[0]
        if path is None:
            raise errors.StorageError("SOURCE_NOT_FOUND", "The selected preview frame is no longer available")
    elif kind == "file" and frame is None:
        _, path = locations.resolve_input(service, source)
    else:
        raise errors.StorageError("INVALID_REQUEST")
    longest_edge = config.DEFAULT_PREVIEW_LONGEST_EDGE
    info, png = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge)
    return {"width": info.width, "height": info.height, "cfa_period": info.cfa_period,
            "frames": names, "frame": path.name, "path": str(path), "png": b64encode(png).decode("ascii")}


def start_preview(bundle, _service, _runtime, request, body):
    command = command_for(request.match_info["command_id"])
    if not command.fits_preview:
        raise errors.StorageError("PREVIEW_NOT_FOUND")
    pilot = command.name == "autostretch"
    preview = parse_request(AutoStretchPreview if pilot else CommandPreview, body)
    if pilot and preview.formal_id is not None:
        raise errors.StorageError("INVALID_REQUEST")
    values = command_parameters(preview.parameters, (parameter.name for parameter in command.parameters))
    if pilot:
        return bundle.start_preview(preview.owner, preview.asset_id or preview.image_path, values, command=command,
                                     display_factor=preview.display_factor, display_linked=preview.display_linked)
    return bundle.start_preview(preview.owner, preview.asset_id or preview.image_path, values, preview.formal_id,
                                 command=command, input_factor=preview.input_factor)


def start_result_preview(bundle, _service, _runtime, _request, body):
    preview = parse_request(ResultPreview, body)
    command = command_for("autostretch")
    values = {parameter.name: parameter.default for parameter in command.parameters}
    return bundle.start_preview(preview.owner, preview.image_path, values, command=command, display_only=True,
                                 input_factor=preview.input_factor, display_auto_stretch=preview.display_auto_stretch,
                                 display_linked=preview.display_linked)


def start_single_image_preview(bundle, _service, _runtime, request, body):
    from .nodes.background import background_command
    from .nodes.flip import flip_command
    from .nodes.rotate import rotate_command
    from .nodes.resampling import resample_command
    from .nodes.green_reduction import green_reduction_command
    from .nodes.saturation import saturation_command
    from .nodes.ccm import MATRIX_KEYS, ccm_command
    from .nodes.asinh import asinh_command
    from .nodes.auto_ghs import autoghs_command
    from .nodes.clahe import clahe_command
    from .nodes.ght import ght_command
    from .nodes.midtones import mtf_command
    from .nodes.linear_matching import linear_match_command
    from .nodes.linear_stretch import linear_command
    from .nodes.modasinh import modasinh_command
    from .nodes.denoise import denoise_command
    from .nodes.edge_preserving import epf_command
    from .nodes.banding import banding_command
    from .nodes.median_filter import median_command
    from .nodes.purple_reduction import purple_command
    from .nodes.gaussian_blur import gaussian_command
    from .nodes.rgradient import gradient_command
    from .nodes.unsharp import unsharp_command
    from .nodes.pixel_limits import limit_command

    kind = request.match_info["kind"]
    preview = parse_request(AsinhPreview if kind == "asinh" else SingleImagePreview, body)

    def start(values, operation):
        if kind == "asinh":
            return bundle.start_preview(preview.owner, preview.image_path, values, display_only=True,
                                         operation=operation, display_factor=preview.display_factor,
                                         display_linked=preview.display_linked)
        return bundle.start_preview(preview.owner, preview.image_path, values, display_only=True,
                                     operation=operation, input_factor=preview.input_factor)

    if kind == "linear_match":
        reference = preview.reference_path
        if not isinstance(reference, str) or not reference:
            raise errors.StorageError("INVALID_REQUEST")
        _, path = locations.resolve_input(_service, reference)
        values = command_parameters(preview.parameters, ("low", "high"))
        operation = linear_match_command(path.as_posix(), **values)
        return start({**values, "reference_path": str(path)}, operation)
    if kind == "epf":
        values = command_parameters(preview.parameters, ("mode", "diameter", "intensity", "spatial", "modulation"))
        reference = preview.reference_path if values["mode"] == "guided" else None
        if reference is not None and (not isinstance(reference, str) or not reference):
            raise errors.StorageError("INVALID_REQUEST")
        path = locations.resolve_input(_service, reference)[1] if reference else None
        operation = epf_command(**values, guide=path)
        return start({**values, **({"reference_path": str(path)} if path else {})}, operation)
    if kind in {"sb", "wiener", "rl"}:
        reference = preview.reference_path
        if kind == "rl" and not reference:
            raise errors.StorageError("INVALID_REQUEST")
        if reference is not None and (not isinstance(reference, str) or not reference):
            raise errors.StorageError("INVALID_REQUEST")
        path = locations.resolve_input(_service, reference)[1] if reference else None
        fields = ("alpha", "iters") if kind == "sb" else ("iterations", "method", "step", "regularization", "alpha", "stop_enabled", "stop") if kind == "rl" else ("alpha",)
        values = command_parameters(preview.parameters, fields)
        return start({**values, **({"reference_path": str(path)} if path else {})}, kind)
    if kind == "wavelet":
        fields = ("layers", "method", *(f"weight{i}" for i in range(1, 7)))
        values = command_parameters(preview.parameters, fields)
        return start(values, "wavelet")
    if kind in {"fill", "threshold"}:
        fields = ("mode", "value", "rectangle") if kind == "fill" else ("mode", "low", "high")
        values = command_parameters(preview.parameters, fields)
        return start(values, kind)
    if kind == "arithmetic":
        from .nodes.arithmetic import IMAGE_OPERATIONS, arithmetic_command
        values = command_parameters(preview.parameters, ("operation", "scalar", "offset"))
        reference = preview.reference_path if values["operation"] in IMAGE_OPERATIONS else None
        path = locations.resolve_input(_service, reference)[1] if reference else None
        arithmetic_command(**values, second_path=path)
        return start({**values, **({"reference_path": str(path)} if path else {})}, "arithmetic")
    if "reference_path" in preview.model_fields_set:
        raise errors.StorageError("INVALID_REQUEST")
    adapter = {
        "background": (background_command, ("model", "degree", "samples", "tolerance", "smooth", "dither")),
        "flip": (flip_command, ("direction",)),
        "rotate": (rotate_command, ("angle", "expand", "interpolation", "clamp")),
        "resample": (resample_command, ("mode", "scale", "size", "interpolation", "clamp")),
        "rmgreen": (green_reduction_command, ("method", "amount", "preserve")),
        "satu": (saturation_command, ("amount", "background", "hue")),
        "ccm": (lambda **v: ccm_command(tuple(v[key] for key in MATRIX_KEYS), v["gamma"]), (*MATRIX_KEYS, "gamma")),
        "asinh": (asinh_command, ("strength", "offset", "human", "clip")),
        "autoghs": (autoghs_command, ("shadowsclip", "stretchamount", "b", "lp", "hp", "linked")),
        "clahe": (lambda clip_limit, grid_size: clahe_command(clip_limit, grid_size), ("clip_limit", "grid_size")),
        "ght": (ght_command, ("direction", "strength", "shape", "shadows", "pivot", "highlights", "color", "channels", "clip")),
        "mtf": (mtf_command, ("direction", "low", "mid", "high", "channels")),
        "linstretch": (linear_command, ("blackpoint", "channels", "saturation")),
        "modasinh": (modasinh_command, ("direction", "strength", "shadows", "pivot", "highlights", "color", "channels", "clip")),
        "denoise": (denoise_command, ("cosmetic", "modulation", "mode", "iterations", "rho", "independent")),
        "fixbanding": (banding_command, ("amount", "sigma", "direction")),
        "fmedian": (median_command, ("size", "amount")),
        "unpurple": (purple_command, ("blue", "threshold")),
        "gauss": (gaussian_command, ("sigma",)),
        "rgradient": (gradient_command, ("x", "y", "radial", "angle")),
        "unsharp": (unsharp_command, ("sigma", "amount")),
        "limit": (limit_command, ("mode",)),
    }.get(kind)
    if adapter is None:
        raise errors.StorageError("PREVIEW_NOT_FOUND")
    command, fields = adapter
    values = command_parameters(preview.parameters, fields)
    operation = command(**values)
    return start(values, operation)


def preview_status(bundle, _service, _runtime, request, _body):
    job_id = preview_id(request.match_info["id"])
    previews = bundle.require_previews()
    result = (previews.wait_status(job_id, display=request.query.get("display") == "1") if request.query.get("wait") == "1"
              else previews.status(job_id))
    result.pop("cache_key", None)
    return result


def cancel_preview(bundle, _service, _runtime, request, _body):
    return bundle.require_previews().cancel(preview_id(request.match_info["id"]))


def validate_preview(bundle, _service, _runtime, request, _body):
    return bundle.require_previews().validate(preview_id(request.match_info["id"]))


def image(bundle, _service, _runtime, request, _body):
    side = request.match_info["side"]
    if side not in {"before", "after"}:
        raise errors.StorageError("PREVIEW_NOT_FOUND")
    data = bundle.require_previews().read(preview_id(request.match_info["id"]), side)
    return web.Response(body=data, content_type="image/png",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def preview_routes(bundle):
    return [
        ("POST", "/siril/crop-preview", crop_preview, 200),
        ("POST", "/siril/result-preview", partial(start_result_preview, bundle), 202),
        ("POST", "/siril/single-image-preview/{kind}", partial(start_single_image_preview, bundle), 202),
        ("POST", "/previews/siril/{command_id}", partial(start_preview, bundle), 202),
        ("GET", "/previews/jobs/{id}", partial(preview_status, bundle), 200),
        ("POST", "/previews/jobs/{id}/cancel", partial(cancel_preview, bundle), 200),
        ("GET", "/previews/jobs/{id}/validate", partial(validate_preview, bundle), 200),
        ("GET", "/previews/jobs/{id}/{side}", partial(image, bundle), 200),
    ]
