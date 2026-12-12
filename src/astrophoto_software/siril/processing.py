"""Shared Siril script runner and single-frame FITS processing."""

import json
import os
import re
import logging
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from time import monotonic
from uuid import UUID, uuid4

from ._dependencies import FailureEvidence, config as core_config, errors, fits as frame_io, manager, paths, locations, runlog
from .commands import AUTOSTRETCH, command_for
from .command_table import VERSION
from .cli import FAILED_LINE, SirilTemporaryDirectory, executable, run_cli

SCRATCH_PREFIX = "siril-"
SCRATCH_FILES = ("input.fit", "result.fit", "input.prepared.fit", "result.prepared.fit",
                 "autostretch.ssf", "command.ssf", "siril.config")
logger = logging.getLogger(__name__)


def parameters(values, channels):
    """AutoStretch parameter contract."""
    return AUTOSTRETCH.values(values, channels)


def run_script(cli, work_directory, script_directory, commands, checkpoint, timeout=None, *, allow_conversion_partial=False, expected_diagnostics=(), temporary_directory=None, manage_process_tree=False):
    run_id = uuid4().hex
    started = monotonic()
    runlog.record("siril.run", "started", source="host.siril", siril_run_id=run_id,
                  attrs={"command": "script"})
    try:
        script = script_directory / "command.ssf"
        script.write_text("\n".join((f"requires {VERSION}", *commands, "")), encoding="utf-8")
        configuration = script_directory / "siril.config"
        configuration.touch(exist_ok=False)
        options = {"accepted_returncodes": (0, 1)} if allow_conversion_partial else {}
        if temporary_directory is not None:
            options["temporary_directory"] = temporary_directory
        if manage_process_tree:
            options["manage_process_tree"] = True
        log = run_cli(cli, ["--offline", "--initfile", str(configuration), "-d", str(work_directory),
                            "-s", str(script)], work_directory, checkpoint, timeout=timeout,
                      log_directory=script_directory, **options)
        partial = allow_conversion_partial and bool(re.search(
            r"Conversion (?:succeeded|aborted), [^\r\n]+\([1-9]\d* image\(s\) converted, [1-9]\d* failed\)", log))
        checked_log = "\n".join(line for line in log.splitlines() if line.strip() not in expected_diagnostics)
        if FAILED_LINE.search(checked_log) and not partial:
            raise errors.StorageError(
                "SIRIL_RUN_FAILED", "Siril reported an error while running this step.",
                details={"run_id": run_id},
                diagnostic=FailureEvidence("run_script", "siril_nonzero_exit"))
        runlog.record("siril.run", "finished",
                      outcome="partial" if partial else "succeeded",
                      stage="run_script" if partial else None,
                      reason_code="siril_conversion_items_failed" if partial else None,
                      failure_role="primary" if partial else None,
                      duration_ms=(monotonic() - started) * 1000,
                      source="host.siril", siril_run_id=run_id, attrs={"command": "script"})
        return log
    except errors.StorageError as exc:
        cancelled = exc.code == "OPERATION_CANCELLED"
        tail = exc.details.get("log_tail") if isinstance(exc.details, dict) else None
        attachment = None
        if isinstance(tail, str) and tail.strip():
            attachment = runlog.store_attachment("siril_output_tail", tail)
            exc.details = {key: value for key, value in exc.details.items() if key != "log_tail"}
        evidence = exc.diagnostic or FailureEvidence(
            "run_script", "siril_timeout" if exc.code == "SIRIL_RUN_TIMEOUT" else "siril_nonzero_exit")
        runlog.record("siril.run", "finished",
                      outcome="cancelled" if cancelled else "failed",
                      stage=evidence.stage, reason_code=evidence.reason_code,
                      error_code=exc.code, failure_role=None if cancelled else "primary",
                      duration_ms=(monotonic() - started) * 1000, attachment=attachment,
                      source="host.siril", siril_run_id=run_id, attrs={"command": "script"})
        raise
    except BaseException:
        runlog.record("siril.run", "finished", outcome="failed", error_code="SIRIL_RUN_FAILED",
                      stage="run_script", reason_code="siril_nonzero_exit", failure_role="primary",
                      duration_ms=(monotonic() - started) * 1000, source="host.siril",
                      siril_run_id=run_id, attrs={"command": "script"})
        raise


def script_target(runtime, software, interrupted):
    configuration = software.current()
    cli = Path(configuration["path"])

    def checkpoint():
        interrupted()
        if runtime.closing.is_set():
            raise errors.StorageError("OPERATION_CANCELLED")
        if executable(str(cli))[1] != configuration["fingerprint"]:
            raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED")

    return cli, checkpoint


def publish_frame(scope, work, result, checkpoint):
    if not result.is_file():
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a corrected image")
    image = scope.output(work, "image_result", "result.fit")
    image.parent.mkdir(parents=True, exist_ok=True)
    result.replace(image)
    checkpoint()
    scope.publish(work, files=(image,))
    return scope.output(scope.root, "image_result", "result.fit")


def prepare_result(scope):
    return scope.prepare(temporary_directory=SirilTemporaryDirectory)


def edit_single_frame(runtime, software, source_path, scope_id, command, interrupted, *, failure_messages=()):
    from .session import quote

    _, source = locations.resolve_input(runtime, source_path)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"),
                         checkpoint, timeout=3600)
        if any(message in log for message in failure_messages):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril reported an error while running this step.")
        return publish_frame(scope, work, work / "result.fit", checkpoint)


def edit_sequence(runtime, software, folder_path, scope_id, command, interrupted):
    from .batch import process_batch

    source = paths.canonicalize_root(folder_path)
    if not source.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    (path,), report = process_batch(runtime, software, source, scope_id, interrupted, command, (("folder_result", "cc_"),))
    return path, report


def process(working, cli, params, checkpoint, timeout=None, *, command=AUTOSTRETCH, source=None,
            resident=None, configuration=None):
    from .session import quote

    source = source or working / "input.fit"
    source_arg = source.as_posix()
    if any(ord(char) < 32 or ord(char) == 127 for char in source_arg):
        raise errors.StorageError("INVALID_STORAGE_PATH")
    arguments = " ".join(format(value, ".17g") if isinstance(value, float) else value
                         for value in command.arguments(params))
    operation = f"{command.name} {arguments}".rstrip()
    output = working / "result.fit"
    threads = resident.threads if resident is not None else 4
    commands = (f"setcpu {threads}", "setext fit", f"load {quote(source_arg)}", "set32bits", operation)
    if resident is None:
        run_script(cli, working, working, (*commands, "save result"), checkpoint, timeout)
    else:
        destination = output.with_suffix("").as_posix()
        if any(ord(char) < 32 or ord(char) == 127 for char in destination):
            raise errors.StorageError("INVALID_STORAGE_PATH")
        resident.run(configuration, (*commands, f"save {quote(destination)}", "close"), checkpoint, timeout=timeout)
    if not output.is_file():
        raise errors.StorageError("SIRIL_RUN_FAILED", f"Siril did not produce a complete {command.name} output")
    return output


def check_output(input_frame, output_frame):
    if (input_frame.width, input_frame.height, input_frame.channels) != (
        output_frame.width, output_frame.height, output_frame.channels
    ):
        raise errors.StorageError("SIRIL_OUTPUT_INVALID")


class _NeedsPreparation(Exception):
    """A FITS result needs editing before its preview can be used."""


def _preview_clean_fits(path, checkpoint, longest_edge, channel_executor):
    from math import isfinite
    from astropy.io import fits

    def invalid_pixels():
        raise _NeedsPreparation

    try:
        with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
            index, hdu = frame_io.image_hdu(hdus)
            header = hdu.header
            if index or any(not isfinite(float(header.get(key, default)))
                            for key, default in (("BSCALE", 1), ("BZERO", 0))):
                return None
            # At the default size, compression costs more than sending the PNG
            # over loopback. Keep compression for larger and full-size previews.
            compress_level = (1 if longest_edge == 0 else
                              0 if longest_edge <= frame_io.DEFAULT_PREVIEW_LONGEST_EDGE else 6)
            return frame_io.render_png(hdu.data, header, longest_edge, checkpoint=checkpoint,
                                       on_invalid=invalid_pixels, channel_executor=channel_executor,
                                       compress_level=compress_level)
    except _NeedsPreparation:
        return None


def prepare_fits(path, checkpoint, *, preview_edge=None, channel_executor=None):
    """Expose the selected image as a primary HDU and zero non-finite values."""
    import numpy as np
    from astropy.io import fits

    if preview_edge is not None:
        preview = _preview_clean_fits(path, checkpoint, preview_edge, channel_executor)
        if preview is not None:
            return preview
    replacement = path.with_suffix(".prepared.fit")
    with fits.open(path, mode="update", memmap=True, do_not_scale_image_data=True) as hdus:
        index, hdu = frame_io.image_hdu(hdus)
        header = hdu.header
        scale = frame_io.scaling_value(header, "BSCALE", 1)
        zero = frame_io.scaling_value(header, "BZERO", 0)
        for key, value in (("BSCALE", scale), ("BZERO", zero)):
            if key in header and not np.isfinite(float(header[key])):
                header[key] = value
                for checksum in ("CHECKSUM", "DATASUM"):
                    header.pop(checksum, None)
        data = hdu.data
        scaled = scale != 1 or zero != 0
        if index:
            selected = fits.PrimaryHDU(data=data, header=header.copy())
            for key in ("BSCALE", "BZERO"):
                if key in header:
                    selected.header[key] = header[key]
            for checksum in ("CHECKSUM", "DATASUM"):
                selected.header.pop(checksum, None)
            selected.writeto(replacement)
            del selected
        else:
            for row in range(0, data.shape[-2], 64):
                checkpoint()
                chunk = data[..., row:row + 64, :]
                if scaled:
                    with np.errstate(invalid="ignore", over="ignore"):
                        invalid = ~np.isfinite(chunk.astype(np.float64) * scale + zero)
                else:
                    invalid = ~np.isfinite(chunk)
                if not invalid.any():
                    continue
                for checksum in ("CHECKSUM", "DATASUM"):
                    header.pop(checksum, None)
                if zero:
                    # Store physical values when raw zero would still have a nonzero offset.
                    with np.errstate(invalid="ignore", over="ignore"):
                        physical = data.astype(np.float64) * scale + zero
                    np.nan_to_num(physical, copy=False, nan=0, posinf=0, neginf=0)
                    hdu.data = physical
                    for key in ("BSCALE", "BZERO", "BLANK"):
                        header.pop(key, None)
                    break
                chunk[invalid] = 0
        del data
    if index:
        del hdu, hdus
        os.replace(replacement, path)
        prepare_fits(path, checkpoint)
    if preview_edge is not None:
        _, preview = frame_io.inspect_fits(path, thumbnail=True, longest_edge=preview_edge)
        return preview


def verify_cli(path, working, checkpoint):
    try:
        import numpy as np
        from astropy.io import fits
    except ImportError as exc:
        raise errors.StorageError("FITS_DEPENDENCY_UNAVAILABLE") from exc

    image = np.linspace(0.02, 0.15, 64 * 64, dtype=np.float32).reshape(64, 64)
    image[30:35, 30:35] = 0.8
    fits.writeto(working / "input.fit", np.stack((image, image * 0.8, image * 0.6)))
    try:
        source, _ = frame_io.inspect_fits(working / "input.fit")
        output = process(working, path, parameters({"shadowsclip": -2.8, "targetbg": 0.25, "linked": True}, 3), checkpoint, 15)
        result, _ = frame_io.inspect_fits(output)
        check_output(source, result)
        if np.allclose(fits.getdata(output, memmap=False), fits.getdata(working / "input.fit", memmap=False)):
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
    except errors.StorageError as exc:
        if exc.code not in {"SIRIL_RUN_TIMEOUT", "SIRIL_BUSY", "SIRIL_REVALIDATION_REQUIRED"}:
            raise errors.StorageError("SIRIL_OPERATION_UNSUPPORTED", str(exc)) from exc
        raise


def stage_siril_input(path, working, revision, checkpoint):
    from astropy.io import fits

    with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        index, _ = frame_io.image_hdu(hdus)
    if index == 0:
        return path
    # Siril's direct load must receive the image selected by AstroPhoto.
    source = working / "input.fit"
    manager.stage_copy(path, source, list(revision), checkpoint)
    prepare_fits(source, checkpoint)
    return source


def needs_float_preview(source):
    metadata = dict(source.metadata)
    return (source.bitpix != -32 or float(metadata.get("BSCALE", 1)) != 1
            or float(metadata.get("BZERO", 0)) != 0)


def _resample_thin_preview(source, output, frame, factor, checkpoint):
    """Siril's resample command cannot load a single-row or single-column ROI."""
    import numpy as np
    from astropy.io import fits
    from astropy.wcs import WCS
    from PIL import Image

    width = max(1, (frame.width + factor // 2) // factor)
    height = max(1, (frame.height + factor // 2) // factor)
    with fits.open(source, memmap=True, do_not_scale_image_data=True) as hdus:
        _, hdu = frame_io.image_hdu(hdus)
        header = hdu.header.copy()
        planes = hdu.data if hdu.data.ndim == 3 else (hdu.data,)
        resized = []
        for plane in planes:
            checkpoint()
            image = Image.fromarray(np.asarray(plane, dtype=np.float32))
            resized.append(np.asarray(image.resize((width, height), Image.Resampling.BOX)))
        data = np.stack(resized) if frame.channels == 3 else resized[0]
        if "CTYPE1" in header or "CTYPE2" in header:
            wcs = WCS(header, naxis=2)
            rows = slice(None, None, 1 if frame.height == height else factor)
            columns = slice(None, None, 1 if frame.width == width else factor)
            for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"):
                header.pop(key, None)
            header.update(wcs.slice((rows, columns)).to_header(relax=True))
        for key in ("BSCALE", "BZERO", "CHECKSUM", "DATASUM"):
            header.pop(key, None)
        fits.writeto(output, data, header)
    return output


def prepare_preview_input(path, frame, factor, working, configuration, checkpoint):
    """Produce a float32 input before AutoStretch, using Siril's area resampling."""
    import numpy as np
    from astropy.io import fits
    from .session import quote

    source = stage_siril_input(path, working, frame.revision, checkpoint)
    if needs_float_preview(frame):
        converted = working / "float.fit"
        with fits.open(source, memmap=True, do_not_scale_image_data=True) as hdus:
            _, hdu = frame_io.image_hdu(hdus)
            header = hdu.header.copy()
            scale = frame_io.scaling_value(header, "BSCALE", 1)
            zero = frame_io.scaling_value(header, "BZERO", 0)
            divisor = (1 << frame.bitpix) - 1 if frame.bitpix > 0 else 1
            blank = header.get("BLANK") if frame.bitpix > 0 else None
            pixels = np.empty(hdu.shape, dtype=np.float32)
            for row in range(0, frame.height, 64):
                checkpoint()
                rows = (..., slice(row, row + 64), slice(None))
                stored = hdu.data[rows]
                values = stored.astype(np.float64) * scale + zero
                if blank is not None:
                    # BLANK marks stored values without signal; they must stay missing.
                    values[stored == blank] = np.nan
                pixels[rows] = values / divisor
            for field in ("BSCALE", "BZERO", "BLANK", "CHECKSUM", "DATASUM"):
                header.pop(field, None)
            fits.writeto(converted, pixels, header)
        source = converted
    if factor == 1:
        return source
    if min(frame.width, frame.height) == 1:
        return _resample_thin_preview(source, working / "preview.fit", frame, factor, checkpoint)
    argument = source.as_posix()
    if any(ord(char) < 32 or ord(char) == 127 for char in argument):
        raise errors.StorageError("INVALID_STORAGE_PATH")
    run_script(Path(configuration["path"]), working, working,
               ("setext fit", f"load {quote(argument)}", "set32bits",
                f"resample {1 / factor} -interp=area", "save preview"), checkpoint)
    return working / "preview.fit"


def stretch(path, configuration, params, working, checkpoint, *, revision, scratch_bytes, command=AUTOSTRETCH,
            checksum=False, resident=None, prepare_output=True):
    """Produce a FITS result; callers deferring preparation own it until publication."""
    expected = list(revision)
    cli = Path(configuration["path"])

    def check():
        checkpoint()
        if executable(str(cli))[1] != configuration["fingerprint"]:
            raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED")

    manager.choose_space(working, scratch_bytes)
    check()
    if manager.fingerprint(manager.source_stat(path)) != expected:
        raise errors.StorageError("SOURCE_CHANGED")
    digest = manager.file_hash(path, checkpoint) if checksum else None
    source = stage_siril_input(path, working, expected, checkpoint)
    options = {"resident": resident, "configuration": configuration} if resident is not None else {}
    output = process(working, cli, params, check, command=command, source=source, **options)
    if prepare_output:
        prepare_fits(output, checkpoint)
    if manager.fingerprint(manager.source_stat(path)) != expected:
        raise errors.StorageError("SOURCE_CHANGED")
    return output, digest


def formal_run(runtime, software, image_path: str, values, checkpoint, event, *, provenance=None, command=AUTOSTRETCH) -> tuple[Path, str, str]:
    """Publish a formal result without creating a library asset registration."""
    source_id, input_path = locations.resolve_fits_path(runtime, image_path)
    source, _ = frame_io.inspect_fits(input_path)
    params = command.values(values, source.channels)
    estimate = source.width * source.height * source.channels * 4 + 2 * 2880
    workspace = runtime.capacity.select_workspace(source.scratch_bytes, managed=estimate)
    run_id = str(uuid4())
    original_checkpoint = checkpoint

    def checkpoint():
        if runtime.closing.is_set():
            raise errors.StorageError("OPERATION_CANCELLED")
        original_checkpoint()

    with runtime.formal_processing, runtime.workspaces.lease(workspace), ExitStack() as resources:
        if runtime.closing.is_set():
            raise errors.StorageError("OPERATION_CANCELLED")
        configuration = software.current()
        root = runtime.workspaces.require(workspace)
        reservation = resources.enter_context(runtime.capacity.reserve(root, source.scratch_bytes, managed=estimate))
        key = f"outputs/{run_id}"
        folder = paths.safe_join_workspace(root, key)
        folder.parent.mkdir(exist_ok=True)
        folder.mkdir()
        receipt = {"run_id": run_id, "producer": command.producer, "instance_id": runtime.workspaces.instance_id,
                   "source": {"asset_id": source_id, **asdict(source)}, "parameters": params, "siril_version": VERSION,
                   "software_verified_at": configuration["verified_at"], "workspace_id": workspace, "state": "running"}
        receipt["command_id"] = command.name
        if provenance:
            receipt["workflow_source"] = provenance
        manifest = folder / "manifest.json"
        core_config.write_json_atomically(manifest, receipt)
        output = folder / command.output_filename
        registration_started = False
        try:
            event({"state": "running", "run_id": run_id})
            with SirilTemporaryDirectory(prefix="scratch-", dir=folder) as tmp:
                path, digest = stretch(input_path, configuration, params, Path(tmp), checkpoint,
                                       revision=source.revision, scratch_bytes=source.scratch_bytes, command=command,
                                       checksum=True)
                result, _ = frame_io.inspect_fits(path)
                check_output(source, result)
                with path.open("r+b") as stream:
                    os.fsync(stream.fileno())
                checkpoint()
                runtime.capacity.recheck(reservation, root, 0, path.stat().st_size + manifest.stat().st_size)
                manager.publish_object(path, output)
            info = manager.source_stat(output)
            result, _ = frame_io.inspect_fits(output)
            receipt.update(state="completed", source_sha256=digest, output=asdict(result),
                           output_sha256=manager.file_hash(output, checkpoint))
            core_config.write_json_atomically(manifest, receipt)
            provenance_record = {
                "producer": receipt["producer"], "siril_version": VERSION, "parameters": params,
                "size_bytes": info.st_size, "mtime_ns": info.st_mtime_ns, "sha256": receipt["output_sha256"],
                "receipt_size_bytes": manifest.stat().st_size,
                "command_id": command.name,
                **(provenance or {}),
            }
            with runtime.capacity.lock:
                runtime.capacity.recheck(reservation, root, 0, info.st_size + manifest.stat().st_size)
                registration_started = True
                runtime.library.record_output(run_id, workspace, f"{key}/{command.output_filename}", source_id, provenance_record)
        except BaseException as exc:
            if registration_started:
                try:
                    registered = runtime.library.has_output(run_id)
                    if registered:
                        registered = runtime.library.resolve_output(run_id) == output
                except Exception:
                    logger.exception("Could not verify Siril output registration for %s", run_id)
                    registered = None
                if registered is True and isinstance(exc, Exception):
                    logger.warning("Siril output %s was registered despite a post-commit error", run_id, exc_info=True)
                    return output, run_id, source_id
                if registered is not False:
                    logger.error("Siril output registration is unconfirmed for %s", run_id, exc_info=True)
                    if isinstance(exc, Exception):
                        raise errors.StorageError("SIRIL_RESULT_UNCONFIRMED", f"SIRIL_RESULT_UNCONFIRMED: {run_id}",
                                                  details={"run_id": run_id, "workspace_id": workspace}) from exc
                    exc.add_note(f"Siril output registration unconfirmed; run_id={run_id}")
                    raise
            manager.remove_stage(output)
            receipt.update(state="failed" if isinstance(exc, Exception) else "cancelled",
                           error=getattr(exc, "code", type(exc).__name__))
            _store_failure_receipt(runtime, folder, manifest, receipt)
            event({"state": receipt["state"], "error": receipt["error"], "run_id": run_id})
            raise
        return output, run_id, source_id


def _store_failure_receipt(runtime, folder, manifest, receipt):
    try:
        runtime.cache.store("processing", json.dumps(receipt, ensure_ascii=False).encode("utf-8"))
    except (errors.StorageError, OSError):
        logger.warning("Could not cache Siril diagnostics for %s", receipt["run_id"])
    manager.remove_stage(manifest)
    if not any(folder.iterdir()):
        folder.rmdir()


def recover_runs(runtime):
    """Reconcile unfinished runs without a formal output."""
    for row in runtime.workspaces.list():
        try:
            with runtime.workspaces.lease(row.id):
                root = runtime.workspaces.require(row.id)
                output_root = paths.safe_join_workspace(root, "outputs")
                if not output_root.is_dir():
                    continue
                for folder in output_root.iterdir():
                    try:
                        if str(UUID(folder.name)) != folder.name:
                            continue
                    except ValueError:
                        continue
                    path = paths.checked_path(folder / "manifest.json")
                    if not path.is_file():
                        continue
                    try:
                        receipt = core_config.read_json(path)
                    except (ValueError, OSError):
                        continue
                    try:
                        command = command_for(receipt.get("command_id"))
                    except (errors.StorageError, TypeError):
                        continue
                    if (not command.fits_preview or receipt.get("producer") != command.producer or receipt.get("workspace_id") != row.id
                            or receipt.get("run_id") != folder.name or receipt.get("instance_id") != runtime.workspaces.instance_id
                            or receipt.get("state") not in {"running", "completed", "failed", "cancelled", "interrupted"}):
                        continue
                    if runtime.library.has_output(folder.name):
                        continue
                    manager.remove_stage(folder / command.output_filename)
                    for scratch in folder.glob("scratch-*"):
                        scratch = paths.checked_path(scratch)
                        if scratch.is_dir():
                            for name in SCRATCH_FILES:
                                manager.remove_stage(scratch / name)
                            if not any(scratch.iterdir()):
                                scratch.rmdir()
                    receipt.update(state="interrupted", error="SIRIL_RUN_INTERRUPTED")
                    _store_failure_receipt(runtime, folder, path, receipt)
        except (errors.StorageError, OSError):
            logger.warning("Siril recovery deferred for Workspace %s", row.id)

