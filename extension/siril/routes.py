"""Native storage-authenticated Siril software and candidate-preview routes."""

from base64 import b64encode
from functools import partial

from aiohttp import web

from ._dependencies import config, errors, fits, storage_api
from .commands import catalogue, command_for
from .cropping import crop_frames


def status(bundle, _service, _runtime, _request, _body):
    return bundle.software.status()


def discover(bundle, _service, _runtime, _request, _body):
    return bundle.software.discover()


def save(bundle, _service, _runtime, _request, body):
    return bundle.software.save(storage_api.fields(body, ("path",))["path"])


def clear(bundle, _service, _runtime, _request, _body):
    return bundle.software.clear()


def set_enabled(bundle, _service, _runtime, _request, body):
    return bundle.software.set_enabled(storage_api.fields(body, ("enabled",))["enabled"])


def commands(_service, _runtime, _request, _body):
    return catalogue()


def spcc_references(bundle, service, _runtime, _request, _body):
    from .spcc import list_spcc_references
    return list_spcc_references(service, bundle.software, lambda: None)


def crop_preview(service, _runtime, _request, body):
    storage_api.fields(body, ("source", "kind"), ("frame",))
    source, kind, frame = body["source"], body["kind"], body.get("frame")
    if not isinstance(source, str) or not source or (frame is not None and not isinstance(frame, str)):
        raise errors.StorageError("INVALID_REQUEST")
    names = []
    if kind == "folder":
        files = crop_frames(source)
        names = [file.name for file in files]
        path = next((file for file in files if file.name == frame), None) if frame else files[0]
        if path is None:
            raise errors.StorageError("SOURCE_NOT_FOUND", "The selected preview frame is no longer available")
    elif kind == "file" and frame is None:
        _, path = fits.resolve_input(service, source)
    else:
        raise errors.StorageError("INVALID_REQUEST")
    longest_edge = config.preview_longest_edge(config.load_storage_settings(service.root))
    info, png = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge)
    return {"width": info.width, "height": info.height, "cfa_period": info.cfa_period,
            "frames": names, "frame": path.name, "path": str(path), "png": b64encode(png).decode("ascii")}


def start_preview(bundle, _service, _runtime, request, body):
    command = command_for(request.match_info["command_id"])
    if not command.fits_preview:
        raise errors.StorageError("PREVIEW_NOT_FOUND")
    storage_api.fields(body, ("owner", "parameters"), ("asset_id", "image_path", "formal_id"))
    if ("asset_id" in body) == ("image_path" in body):
        raise errors.StorageError("INVALID_REQUEST")
    source = storage_api.uuid_value(body["asset_id"]) if "asset_id" in body else body["image_path"]
    if not isinstance(source, str) or not source:
        raise errors.StorageError("INVALID_REQUEST")
    values = storage_api.fields(body["parameters"], tuple(parameter.name for parameter in command.parameters))
    owner = storage_api.uuid_value(body["owner"])
    formal = storage_api.uuid_value(body["formal_id"]) if "formal_id" in body else None
    if command.name == "autostretch" and formal is not None:
        raise errors.StorageError("INVALID_REQUEST")
    return bundle.previews.start(owner, source, values, formal, command=command)


def start_result_preview(bundle, _service, _runtime, _request, body):
    storage_api.fields(body, ("owner", "image_path"))
    owner = storage_api.uuid_value(body["owner"])
    source = body["image_path"]
    if not isinstance(source, str) or not source:
        raise errors.StorageError("INVALID_REQUEST")
    command = command_for("autostretch")
    values = {parameter.name: parameter.default for parameter in command.parameters}
    return bundle.previews.start(owner, source, values, command=command, display_only=True)


def start_single_image_preview(bundle, _service, _runtime, request, body):
    from .background import background_command
    from .flip import flip_command
    from .rotate import rotate_command
    from .resampling import resample_command
    from .green_reduction import green_reduction_command
    from .saturation import saturation_command
    from .ccm import MATRIX_KEYS, ccm_command
    from .asinh import asinh_command
    from .auto_ghs import autoghs_command
    from .clahe import clahe_command
    from .ght import ght_command
    from .midtones import mtf_command
    from .linear_matching import linear_match_command
    from .linear_stretch import linear_command
    from .modasinh import modasinh_command
    from .denoise import denoise_command
    from .edge_preserving import epf_command
    from .banding import banding_command
    from .median_filter import median_command
    from .purple_reduction import purple_command
    from .gaussian_blur import gaussian_command
    from .rgradient import gradient_command
    from .unsharp import unsharp_command
    from .pixel_limits import limit_command

    storage_api.fields(body, ("owner", "image_path", "parameters"), ("reference_path",))
    owner = storage_api.uuid_value(body["owner"])
    source = body["image_path"]
    if not isinstance(source, str) or not source:
        raise errors.StorageError("INVALID_REQUEST")
    kind = request.match_info["kind"]
    if kind == "linear_match":
        reference = body.get("reference_path")
        if not isinstance(reference, str) or not reference:
            raise errors.StorageError("INVALID_REQUEST")
        _, path = fits.resolve_input(_service, reference)
        values = storage_api.fields(body["parameters"], ("low", "high"))
        operation = linear_match_command(path.as_posix(), **values)
        return bundle.previews.start(owner, source, {**values, "reference_path": str(path)}, display_only=True, operation=operation)
    if kind == "epf":
        values = storage_api.fields(body["parameters"], ("mode", "diameter", "intensity", "spatial", "modulation"))
        reference = body.get("reference_path") if values["mode"] == "guided" else None
        if reference is not None and (not isinstance(reference, str) or not reference):
            raise errors.StorageError("INVALID_REQUEST")
        path = fits.resolve_input(_service, reference)[1] if reference else None
        operation = epf_command(**values, guide=path)
        return bundle.previews.start(owner, source, {**values, **({"reference_path": str(path)} if path else {})}, display_only=True, operation=operation)
    if kind in {"sb", "wiener", "rl"}:
        reference = body.get("reference_path")
        if kind == "rl" and not reference:
            raise errors.StorageError("INVALID_REQUEST")
        if reference is not None and (not isinstance(reference, str) or not reference):
            raise errors.StorageError("INVALID_REQUEST")
        path = fits.resolve_input(_service, reference)[1] if reference else None
        fields = ("alpha", "iters") if kind == "sb" else ("iterations", "method", "step", "regularization", "alpha", "stop_enabled", "stop") if kind == "rl" else ("alpha",)
        values = storage_api.fields(body["parameters"], fields)
        return bundle.previews.start(owner, source, {**values, **({"reference_path": str(path)} if path else {})}, display_only=True, operation=kind)
    if kind == "wavelet":
        fields = ("layers", "method", *(f"weight{i}" for i in range(1, 7)))
        values = storage_api.fields(body["parameters"], fields)
        return bundle.previews.start(owner, source, values, display_only=True, operation="wavelet")
    if kind in {"fill", "threshold"}:
        fields = ("mode", "value", "rectangle") if kind == "fill" else ("mode", "low", "high")
        values = storage_api.fields(body["parameters"], fields)
        return bundle.previews.start(owner, source, values, display_only=True, operation=kind)
    if kind == "arithmetic":
        from .arithmetic import IMAGE_OPERATIONS, arithmetic_command
        values = storage_api.fields(body["parameters"], ("operation", "scalar", "offset"))
        reference = body.get("reference_path") if values["operation"] in IMAGE_OPERATIONS else None
        path = fits.resolve_input(_service, reference)[1] if reference else None
        arithmetic_command(**values, second_path=path)
        return bundle.previews.start(owner, source, {**values, **({"reference_path": str(path)} if path else {})}, display_only=True, operation="arithmetic")
    if "reference_path" in body:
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
    values = storage_api.fields(body["parameters"], fields)
    operation = command(**values)
    return bundle.previews.start(owner, source, values, display_only=True, operation=operation)


def preview_status(bundle, _service, _runtime, request, _body):
    result = bundle.previews.status(storage_api.uuid_value(request.match_info["id"]))
    result.pop("cache_key", None)
    return result


def cancel_preview(bundle, _service, _runtime, request, _body):
    return bundle.previews.cancel(storage_api.uuid_value(request.match_info["id"]))


def validate_preview(bundle, _service, _runtime, request, _body):
    return bundle.previews.validate(storage_api.uuid_value(request.match_info["id"]))


def image(bundle, _service, _runtime, request, _body):
    side = request.match_info["side"]
    if side not in {"before", "after"}:
        raise errors.StorageError("PREVIEW_NOT_FOUND")
    data = bundle.previews.read(storage_api.uuid_value(request.match_info["id"]), side)
    return web.Response(body=data, content_type="image/png",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def siril_routes(bundle):
    return [
        ("GET", "/software/siril", partial(status, bundle), 200),
        ("POST", "/software/siril/discover", partial(discover, bundle), 200),
        ("PUT", "/software/siril", partial(save, bundle), 200),
        ("DELETE", "/software/siril", partial(clear, bundle), 200),
        ("PUT", "/software/siril/enabled", partial(set_enabled, bundle), 200),
        ("GET", "/software/siril/commands", commands, 200),
        ("GET", "/siril/spcc-references", partial(spcc_references, bundle), 200),
        ("POST", "/siril/crop-preview", crop_preview, 200),
        ("POST", "/siril/result-preview", partial(start_result_preview, bundle), 202),
        ("POST", "/siril/single-image-preview/{kind}", partial(start_single_image_preview, bundle), 202),
        ("POST", "/previews/siril/{command_id}", partial(start_preview, bundle), 202),
        ("GET", "/previews/jobs/{id}", partial(preview_status, bundle), 200),
        ("POST", "/previews/jobs/{id}/cancel", partial(cancel_preview, bundle), 200),
        ("GET", "/previews/jobs/{id}/validate", partial(validate_preview, bundle), 200),
        ("GET", "/previews/jobs/{id}/{side}", partial(image, bundle), 200),
    ]
