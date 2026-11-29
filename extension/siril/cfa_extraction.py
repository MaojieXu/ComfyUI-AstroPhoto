"""Run Siril CFA extraction and publish complete signal sets for successful frames."""

from pathlib import Path

from ._dependencies import errors, fits as frame_io, paths
from .processing import prepare_result, run_script, script_target
from .session import quote


_KIND = {
    "green": ("extract_Green", ("Green_",)),
    "ha": ("extract_Ha", ("Ha_",)),
    "haoiii": ("extract_HaOIII", ("Ha_", "OIII_")),
}


def extract_channels(runtime, software, source_path, scope_id, batch, interrupted, *, kind, option=None):
    if kind not in _KIND or (kind == "ha" and type(option) is not bool) or (
        kind == "haoiii" and option not in {"none", "ha", "oiii"}
    ) or (kind == "green" and option is not None):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    command, prefixes = _KIND[kind]
    if kind == "ha" and option:
        argument = " -upscale"
    elif kind == "haoiii" and option != "none":
        argument = f" -resample={option}"
    else:
        argument = ""
    if batch:
        from .batch import process_batch

        source = paths.canonicalize_root(source_path)
        if not source.is_dir():
            raise errors.StorageError("SOURCE_NOT_FOUND")
        names = ("ha_folder_result", "oiii_folder_result") if kind == "haoiii" else ("folder_result",)

        def prepare_frame(_frame, info):
            if info.channels != 1 or info.cfa_period != 2:
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Expected an undemosaiced Bayer FITS frame")
            return ()

        return process_batch(runtime, software, source, scope_id, interrupted, f"seq{command} src{argument}",
                             tuple(zip(names, prefixes, strict=True)), prepare_frame=prepare_frame,
                             group_key=lambda _, info: (info.width, info.height))

    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        _, source = frame_io.resolve_input(runtime, source_path)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", f"{command}{argument}"),
                   checkpoint, timeout=3600)
        produced = [work / f"{prefix}{source.stem}.fit" for prefix in prefixes]
        if any(not result.is_file() for result in produced):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce every extracted signal")
        targets = []
        for prefix, result in zip(prefixes, produced, strict=True):
            port = ("ha_image_result" if prefix == "Ha_" else "oiii_image_result") if kind == "haoiii" else "image_result"
            target = scope.output(work, port, "result.fit")
            target.parent.mkdir(parents=True, exist_ok=True)
            result.replace(target)
            targets.append((port, target))
        checkpoint()
        scope.publish(work, files=tuple(path for _, path in targets))
        return tuple(scope.output(scope.root, port, "result.fit") for port, _ in targets)
