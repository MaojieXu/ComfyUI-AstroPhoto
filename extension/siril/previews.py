"""Cancellable previews over the active cache."""

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from ._dependencies import config as core_config, errors, fits, manager, paths
from .commands import AUTOSTRETCH, Command
from .processing import SCRATCH_FILES, SCRATCH_PREFIX, check_output, prepare_result, run_script, script_target, stretch
from .session import quote

TTL = 900
logger = logging.getLogger(__name__)
CURRENT_IMAGE_PORT = "image"
CURRENT_IMAGE_NAME = "result.fit"
CURRENT_PREVIEW_NAME = "image.png"


@dataclass
class PreviewJob:
    id: str
    owner: str
    asset: str
    values: dict
    formal: str | None = None
    display_only: bool = False
    command: Command = AUTOSTRETCH
    state: str = "queued"
    stop: threading.Event = field(default_factory=threading.Event)
    result: dict = field(default_factory=dict)
    images: dict = field(default_factory=dict)
    touched: float = field(default_factory=time.monotonic)
    software_fingerprint: list | None = None
    expected_revision: tuple | None = None
    ready: threading.Event = field(default_factory=threading.Event)
    output: Path | None = None
    queue_readers: int = 0
    keep_output: bool = False
    before_png: bytes | None = None
    before_key: tuple | None = None
    operation: str | None = None
    preview_revisions: dict = field(default_factory=dict)

    def checkpoint(self):
        if self.stop.is_set():
            raise errors.StorageError("PREVIEW_CANCELLED")


class PreviewService:
    def __init__(self, runtime, software):
        self.runtime = runtime
        self.software = software
        self.lock = threading.RLock()
        self.jobs = OrderedDict()
        self.workers = set()
        self.current = {}
        self.published = {}
        self._closing = False

    def shutdown(self):
        with self.lock:
            self._closing = True
            workers = tuple(self.workers)
            for job in self.jobs.values():
                job.stop.set()
        for worker in workers:
            worker.join()
        for job in self.published.values():
            self._remove_current(job)

    def _run_worker(self, job):
        try:
            self._run(job)
        finally:
            job.ready.set()
            with self.lock:
                self.workers.discard(threading.current_thread())

    def forget_current(self, owner):
        with self.lock:
            self.current.pop(owner, None)
            for job in tuple(self.jobs.values()):
                if job.owner != owner:
                    continue
                job.stop.set()
                self.jobs.pop(job.id, None)
            published = self.published.pop(owner, None)
            if published is not None:
                self._remove_current(published)

    def _remove_current(self, job):
        if job.output is not None:
            try:
                self.runtime.node_results.for_scope(job.owner).clear()
            except (OSError, errors.StorageError):
                logger.warning("Could not remove retired Siril result %s", job.id, exc_info=True)

    def _discard_candidate(self, job):
        if job.output is not None and not job.keep_output and not job.queue_readers:
            try:
                self.runtime.node_results.for_scope(job.owner).discard_version(job.id)
            except (OSError, errors.StorageError):
                logger.warning("Could not remove superseded Siril preview %s", job.id, exc_info=True)

    def current_job(self, owner, asset, values):
        with self.lock:
            job = self.current.get(owner)
            if job is None or job.values != values or job.stop.is_set():
                return None
        if job.asset != asset:
            try:
                previous_path = fits.resolve_input(self.runtime, job.asset)[1]
            except errors.StorageError:
                return None
            if previous_path != fits.resolve_input(self.runtime, asset)[1]:
                return None
        if job.state == "ready":
            try:
                self.validate(job.id)
            except errors.StorageError:
                return None
        return job

    def execute_current(self, owner, asset, values, checkpoint):
        with self.lock:
            job = self.current_job(owner, asset, values)
            if job is None or job.state in {"failed", "cancelled"}:
                started = self.start(owner, asset, values)
                job = self._job(started["job_id"])
            job.queue_readers += 1
        try:
            while not job.ready.wait(.05):
                checkpoint()
            checkpoint()
            with self.lock:
                if job.state != "ready" or job.stop.is_set() or job.output is None:
                    raise errors.StorageError(job.result.get("error", "PREVIEW_CANCELLED"))
                self.validate(job.id)
                job.keep_output = True
                return job.output, job.id
        finally:
            with self.lock:
                job.queue_readers -= 1
                if self.current.get(owner) is not job and self.published.get(owner) is not job:
                    self._discard_candidate(job)

    def current_view(self, job_id, view):
        with self.lock:
            job = self._job(job_id)
            if self.current.get(job.owner) is not job or job.state != "ready" or job.output is None:
                raise errors.StorageError("CURRENT_RESULT_UNAVAILABLE")
            revision = tuple(manager.fingerprint(manager.source_stat(job.output)))
            return fits.agent_views(job.output, revision, (view,))[view]

    def start(self, owner, asset, values, formal=None, *, command=AUTOSTRETCH,
              expected_revision=None, display_only=False, operation=None):
        if operation is None:
            command.values(values, 3)
        managed = command.name == "autostretch" and not formal and not display_only
        reusable = self.current_job(owner, asset, values) if managed and expected_revision is None else None
        with self.lock:
            if self._closing or self.runtime.closing.is_set():
                raise errors.StorageError("PREVIEW_UNAVAILABLE")
            settings = core_config.load_storage_settings(self.runtime.root)
            if settings.get("software", {}).get("siril_enabled", True) is not True:
                raise errors.StorageError("SIRIL_DISABLED")
            if reusable and self.current.get(owner) is reusable and not reusable.stop.is_set():
                if (reusable.state in {"queued", "running"} or reusable.state == "ready"
                        and reusable.before_key[-1] == core_config.preview_longest_edge(settings)):
                    return {"job_id": reusable.id, "state": reusable.state}
            now = time.monotonic()
            for job in list(self.jobs.values()):
                if job.queue_readers:
                    continue
                if job.owner == owner and job.state in {"queued", "running"}:
                    job.stop.set()
                if (self.current.get(job.owner) is not job and job.state not in {"queued", "running"}
                        and (now - job.touched > TTL or len(self.jobs) >= 128)):
                    self.jobs.pop(job.id, None)
                    if self.published.get(job.owner) is not job:
                        self._discard_candidate(job)
            job = PreviewJob(str(uuid4()), owner, asset, values, formal, display_only, command,
                             expected_revision=expected_revision, operation=operation)
            if managed:
                previous = self.current.get(owner)
                if previous is not None:
                    job.before_png, job.before_key = previous.before_png, previous.before_key
                    if not previous.queue_readers:
                        self.jobs.pop(previous.id, None)
                self.current[owner] = job
            worker = threading.Thread(target=self._run_worker, args=(job,), name="astrophoto-preview", daemon=True)
            self.jobs[job.id] = job
            self.workers.add(worker)
            try:
                worker.start()
            except BaseException:
                self.workers.remove(worker)
                self.jobs.pop(job.id)
                if self.current.get(owner) is job:
                    self.current.pop(owner)
                raise
        return {"job_id": job.id, "state": "queued"}

    def _job(self, job_id):
        if job_id not in self.jobs:
            raise errors.StorageError("PREVIEW_NOT_FOUND")
        job = self.jobs[job_id]
        job.touched = time.monotonic()
        return job

    def status(self, job_id):
        with self.lock:
            job = self._job(job_id)
            return {"job_id": job.id, "state": job.state, **job.result}

    def cancel(self, job_id):
        with self.lock:
            job = self._job(job_id)
            if not job.queue_readers:
                job.stop.set()
            return {"job_id": job.id, "state": job.state}

    def read(self, job_id, side, *, validate_only=False):
        with self.lock:
            job = self._job(job_id)
            path = job.images.get(side)
            expected = job.result.get("revision")
            if job.operation is not None and path is not None:
                if job.stop.is_set() or not self._current_source_matches(job, expected):
                    raise errors.StorageError("PREVIEW_STALE")
                scope = self.runtime.node_results.for_scope(job.owner)
                with scope.store.lock:
                    if not path.is_file() or tuple(manager.fingerprint(manager.source_stat(path))) != job.preview_revisions[side]:
                        raise errors.StorageError("PREVIEW_STALE")
                    return None if validate_only else path.read_bytes()
            if job.output is not None or (side == "before" and job.before_png is not None and expected is not None):
                if not self._current_source_matches(job, expected):
                    raise errors.StorageError("PREVIEW_STALE")
                if side == "before" and job.before_png is not None:
                    return None if validate_only else job.before_png
                if side == "after" and job.output is not None and job.output.is_file():
                    preview = job.images["after"]
                    if preview.is_file():
                        return None if validate_only else preview.read_bytes()
                raise errors.StorageError("PREVIEW_NOT_FOUND")
        if path is None:
            raise errors.StorageError("PREVIEW_NOT_FOUND")
        if [str(value) for value in manager.fingerprint(manager.source_stat(fits.resolve_input(self.runtime, job.asset)[1]))] != expected:
            raise errors.StorageError("PREVIEW_STALE")
        if job.formal and side == "after":
            current = manager.fingerprint(manager.source_stat(fits.resolve_result(self.runtime, job.formal)))
            if [str(item) for item in current] != job.result.get("output_revision"):
                raise errors.StorageError("PREVIEW_STALE")
        return self.runtime.cache.read_entry("previews", path, validate_only=validate_only)

    def _current_source_matches(self, job, expected):
        path = fits.resolve_input(self.runtime, job.asset)[1]
        if [str(value) for value in manager.fingerprint(manager.source_stat(path))] != expected:
            return False
        reference = job.values.get("reference_path")
        if reference:
            path = fits.resolve_input(self.runtime, reference)[1]
            return [str(value) for value in manager.fingerprint(manager.source_stat(path))] == job.result.get("reference_revision")
        return True

    def validate(self, job_id):
        with self.lock:
            job = self._job(job_id)
            if not job.images and job.output is None:
                raise errors.StorageError("PREVIEW_NOT_FOUND")
            images = ("after",) if job.output is not None else tuple(job.images)
        for side in images:
            self.read(job_id, side, validate_only=True)
        if job.software_fingerprint is not None and self.software.current()["fingerprint"] != job.software_fingerprint:
            raise errors.StorageError("PREVIEW_STALE")
        return {"valid": True}

    def _formal_result(self, job, source_id, revision, params, longest_edge, *, thumbnail=True):
        output = fits.resolve_result(self.runtime, job.formal)
        if output.name != job.command.output_filename or output.parent.name != job.formal or output.parent.parent.name != "outputs":
            raise errors.StorageError("PREVIEW_STALE")
        try:
            receipt = core_config.read_json(paths.checked_path(output.parent / "manifest.json"))
        except (OSError, ValueError) as exc:
            raise errors.StorageError("PREVIEW_STALE") from exc
        source = receipt.get("source")
        if (not isinstance(source, dict) or source.get("asset_id") != source_id or
                source.get("revision") != list(revision) or receipt.get("parameters") != params or
                receipt.get("producer") != job.command.producer or
                receipt.get("command_id") != job.command.name or
                receipt.get("instance_id") != self.runtime.workspaces.instance_id or
                receipt.get("state") != "completed" or receipt.get("run_id") != job.formal):
            raise errors.StorageError("PREVIEW_STALE")
        if manager.file_hash(output, job.checkpoint) != receipt.get("output_sha256"):
            raise errors.StorageError("PREVIEW_STALE")
        result, png = fits.inspect_fits(output, thumbnail=thumbnail, longest_edge=longest_edge)
        return result, png, receipt["siril_version"]

    def _run(self, job):
        with self.lock:
            job.state = "running"
        try:
            job.checkpoint()
            runtime = self.runtime
            longest_edge = core_config.preview_longest_edge(core_config.load_storage_settings(runtime.root))
            identity, path = fits.resolve_input(runtime, job.asset)
            if job.operation is not None:
                self._run_operation(job, path, longest_edge)
                return
            if job.command.name == "autostretch" and not job.formal and not job.display_only:
                self._run_current(job, path, longest_edge)
                return
            source, before = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge)
            if job.expected_revision is not None and source.revision != job.expected_revision:
                raise errors.StorageError("SOURCE_CHANGED")
            width, height = fits.preview_dimensions(source.width, source.height, longest_edge)
            params = job.command.values(job.values, source.channels)
            revision = [str(value) for value in source.revision]
            before_path = runtime.cache.store("previews", before)
            with self.lock:
                job.result.update(revision=revision, width=width, height=height, channels=source.channels,
                                  parameters=params, before=True)
                job.images["before"] = before_path
            if job.formal:
                result, after, version = self._formal_result(job, identity, source.revision, params, longest_edge)
                check_output(source, result)
                after_path = runtime.cache.store("previews", after)
                with self.lock:
                    job.checkpoint()
                    job.images["after"] = after_path
                    job.result.update(after=True, aligned=self._aligned(source, result), version=version, formal=True,
                                      output_revision=[str(item) for item in result.revision])
                    job.state = "ready"
                return
            config = self.software.current()
            parameter_hash = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
            key = (job.command.name, job.asset, source.revision, parameter_hash, tuple(config["fingerprint"]), "linear-png-v3", longest_edge)
            with self.lock:
                cached = next((other for other in reversed(self.jobs.values())
                               if other.result.get("cache_key") == key and other.state == "ready"), None)
            if cached is not None:
                try:
                    runtime.cache.read_entry("previews", cached.images["after"], validate_only=True)
                except (errors.StorageError, OSError):
                    cached = None
            if cached is None:
                with runtime.cache.scratch(source.scratch_bytes, prefix=SCRATCH_PREFIX, files=SCRATCH_FILES) as working:
                    output, _ = stretch(path, config, params, working, job.checkpoint,
                                        revision=source.revision, scratch_bytes=source.scratch_bytes,
                                        command=job.command)
                    result, after = fits.inspect_fits(output, thumbnail=True, longest_edge=longest_edge)
                    check_output(source, result)
                job.checkpoint()
                after_path = runtime.cache.store("previews", after)
                aligned = (source.width, source.height) == (result.width, result.height) and self._aligned(source, result)
            else:
                after_path = cached.images["after"]
                aligned = cached.result["aligned"]
            with self.lock:
                job.checkpoint()
                job.images["after"] = after_path
                job.software_fingerprint = config["fingerprint"]
                job.result.update(after=True, aligned=aligned, version=config["version"], parameter_hash=parameter_hash,
                                  cache_key=key)
                job.state = "ready"
        except errors.StorageError as exc:
            code = exc.code
            with self.lock:
                job.result["error"] = code
                job.state = "cancelled" if job.stop.is_set() else "failed"
        except Exception:
            logger.exception("Siril preview job %s failed unexpectedly", job.id)
            with self.lock:
                job.result["error"] = "PREVIEW_FAILED"
                job.state = "cancelled" if job.stop.is_set() else "failed"

    def _run_operation(self, job, path, longest_edge):
        source, _ = fits.inspect_fits(path)
        operation = job.operation.split()[0]
        same_display = operation == "satu"
        if same_display:
            from .saturation import saturation_input

            saturation_input(source)
        if operation == "rmgreen" and source.channels != 3:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Green reduction requires an RGB image")
        if operation == "ccm" and source.channels != 3:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Color conversion requires an RGB image")
        if operation in {"ght", "invght", "modasinh", "invmodasinh"}:
            from .ght import check_input
            check_input(source, job.values["color"])
        if operation == "linstretch":
            from .linear_stretch import _check_input
            _check_input(source, job.values["channels"], job.values["saturation"])
        if operation in {"mtf", "invmtf"}:
            from .midtones import check_input
            check_input(source, job.values["channels"])
        if operation == "unpurple":
            from .purple_reduction import check_input
            check_input(source)
        if operation == "unsharp":
            from .unsharp import check_input
            check_input(source)
        if operation == "sb":
            from .split_bregman import check_sb_input
            check_sb_input(path)
        reference_path = None
        reference_revision = None
        if operation in {"linear_match", "epf", "sb", "wiener", "rl", "arithmetic"} and job.values.get("reference_path"):
            _, reference_path = fits.resolve_input(self.runtime, job.values["reference_path"])
            reference, _ = fits.inspect_fits(reference_path)
            if operation == "linear_match" and (reference.width, reference.height, reference.channels) != (source.width, source.height, source.channels):
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Target and reference must have matching dimensions and channels")
            reference_revision = reference.revision
        if operation == "epf":
            from .edge_preserving import inspect_inputs
            inspect_inputs(path, reference_path, job.values["mode"])
        revision = [str(value) for value in source.revision]
        cli, checkpoint = script_target(self.runtime, self.software, job.checkpoint)
        config = self.software.current()
        defaults = {parameter.name: parameter.default for parameter in AUTOSTRETCH.parameters}

        def display(image, info, work):
            work.mkdir()
            params = AUTOSTRETCH.values(defaults, info.channels)
            stretched, _ = stretch(image, config, params, work, checkpoint,
                                  revision=info.revision, scratch_bytes=info.scratch_bytes)
            _, png = fits.inspect_fits(stretched, thumbnail=True, longest_edge=longest_edge)
            return png

        scope = self.runtime.node_results.for_scope(job.owner)
        with prepare_result(scope) as directory:
            working = Path(directory)
            from .green_reduction import SCNR_DIAGNOSTICS
            if operation == "wavelet":
                from .wavelet_adjust import run_wavelet
                layers = job.values["layers"]
                if type(layers) is not int or not 1 <= layers <= 6:
                    raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
                weights = [job.values[f"weight{i}"] for i in range(1, layers + 1)]
                result_path = run_wavelet(cli, working, path, layers, job.values["method"], weights, checkpoint)
            elif same_display and job.values.get("amount") == 0:
                result_path = path
            else:
                diagnostics = {"expected_diagnostics": SCNR_DIAGNOSTICS} if operation == "rmgreen" else {}
                if operation == "denoise":
                    from .denoise import DENOISE_DIAGNOSTICS
                    diagnostics = {"expected_diagnostics": DENOISE_DIAGNOSTICS}
                if operation == "fmedian":
                    from .median_filter import EXPECTED_DIAGNOSTICS
                    diagnostics = {"expected_diagnostics": EXPECTED_DIAGNOSTICS}
                if operation in {"sb", "wiener", "rl"}:
                    diagnostics["manage_process_tree"] = True
                commands = (f"load {quote(path.as_posix())}", job.operation, "save result")
                if operation in {"sb", "wiener", "rl"}:
                    if operation == "sb":
                        from .split_bregman import prepare_psf, sb_operations
                        kernel, _ = prepare_psf(self.runtime, str(reference_path), working) if reference_path else (None, None)
                        commands = (*sb_operations(path, kernel, job.values["alpha"], job.values["iters"]), "save result")
                    elif operation == "wiener":
                        from .wiener import psf_load_command, snapshot_psf, wiener_command
                        kernel = snapshot_psf(self.runtime, str(reference_path), working, checkpoint) if reference_path else None
                        command = wiener_command(job.values["alpha"], kernel)
                        preload = (psf_load_command(kernel),) if kernel else ()
                        commands = (f"load {quote(path.as_posix())}", *preload, command, "save result")
                    else:
                        from .psf_generation import validate_psf
                        from .richardson_lucy import rl_command, rl_psf_load_command
                        kernel = working / "rl-psf.fit"
                        manager.stage_copy(reference_path, kernel, list(reference_revision), checkpoint, checksum=True)
                        validate_psf(kernel)
                        fields = ("iterations", "method", "step", "regularization", "alpha", "stop_enabled", "stop")
                        command = rl_command(kernel.as_posix(), **{key: job.values[key] for key in fields})
                        commands = (f"load {quote(path.as_posix())}", rl_psf_load_command(kernel.as_posix()), command, "save result")
                if operation == "arithmetic":
                    from .arithmetic import arithmetic_command, prepare_second
                    second = prepare_second(self.runtime, str(path), str(reference_path), working)[0] if reference_path else None
                    command = arithmetic_command(job.values["operation"], job.values["scalar"], job.values["offset"], second)
                    commands = ("set32bits", f"load {quote(path.as_posix())}", command, "save result")
                if operation == "fill":
                    from .region_fill import fill_command
                    try:
                        rectangle = json.loads(job.values["rectangle"]) if job.values["mode"] == "region" else None
                    except (ValueError, TypeError) as exc:
                        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a fill region") from exc
                    command = fill_command(job.values["mode"], job.values["value"], rectangle, source)
                    orientation = ("mirrorx -bottomup",) if job.values["mode"] == "region" and dict(source.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN" else ()
                    commands = (f"load {quote(path.as_posix())}", *orientation, command, "save result")
                if operation == "threshold":
                    from .pixel_thresholds import threshold_command
                    command = threshold_command(job.values["mode"], job.values["low"], job.values["high"], source)
                    commands = (f"load {quote(path.as_posix())}", command, "save result")
                if operation == "rgradient":
                    from .rgradient import gradient_operations
                    commands = gradient_operations(path, source, working, **job.values, checkpoint=checkpoint)
                log = run_script(cli, working, working, commands, checkpoint,
                                 timeout=3600, **diagnostics)
                if operation == "linear_match":
                    from .linear_matching import validate_linear_log
                    validate_linear_log(log, source.channels)
                if operation == "fmedian" and "Median filter applied" not in log:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not confirm that the median filter finished")
                if operation == "rl" and "Richardson-Lucy deconvolution" not in log:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not confirm Richardson-Lucy deconvolution")
                result_path = working / "result.fit"
            if not result_path.is_file():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a preview image")
            result, after = fits.inspect_fits(result_path, thumbnail=same_display, longest_edge=longest_edge)
            if operation == "ccm":
                from .ccm import check_finite
                check_finite(result_path)
                check_output(source, result)
            if operation == "autoghs":
                from .auto_ghs import check_finite_image
                check_finite_image(result_path)
                check_output(source, result)
            if operation in {"ght", "invght", "modasinh", "invmodasinh", "linstretch"}:
                from .ght import check_finite
                check_finite(result_path)
                check_output(source, result)
            if operation in {"mtf", "invmtf"}:
                from .midtones import validate_frame
                validate_frame(result_path)
                check_output(source, result)
            if operation in {"denoise", "epf", "fixbanding", "fmedian", "unpurple", "rgradient", "unsharp", "sb", "wiener", "rl", "arithmetic"}:
                from .stretch_common import check_finite
                check_finite(result_path)
                check_output(source, result)
            if result.channels != source.channels:
                raise errors.StorageError("SIRIL_OUTPUT_INVALID")
            if operation == "rmgreen":
                check_output(source, result)
            if same_display:
                check_output(source, result)
                before = after
                if result_path != path:
                    _, before = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge)
            else:
                before = display(path, source, working / "before")
                after = display(result_path, result, working / "after")
            if [str(value) for value in manager.fingerprint(manager.source_stat(path))] != revision:
                raise errors.StorageError("SOURCE_CHANGED")
            if reference_path is not None and tuple(manager.fingerprint(manager.source_stat(reference_path))) != tuple(reference_revision):
                raise errors.StorageError("SOURCE_CHANGED")
            width, height = fits.preview_dimensions(result.width, result.height, longest_edge)
        # The CLI's working directory must be cleaned before replacing the
        # visible preview: background helpers may still hold it on Windows.
        with prepare_result(scope) as directory:
            preview_work = Path(directory)
            images = {"before": scope.preview(preview_work, "before.png"), "after": scope.preview(preview_work, "image.png")}
            images["before"].parent.mkdir()
            images["before"].write_bytes(before)
            images["after"].write_bytes(after)
            if [str(value) for value in manager.fingerprint(manager.source_stat(path))] != revision:
                raise errors.StorageError("SOURCE_CHANGED")
            if reference_path is not None and tuple(manager.fingerprint(manager.source_stat(reference_path))) != tuple(reference_revision):
                raise errors.StorageError("SOURCE_CHANGED")
            with self.lock:
                job.checkpoint()
                with scope.store.lock:
                    scope.publish_previews(preview_work, files=tuple(images.values()))
                    job.images.update({side: scope.preview(scope.root, image.name) for side, image in images.items()})
                    job.preview_revisions = {side: tuple(manager.fingerprint(manager.source_stat(image)))
                                             for side, image in job.images.items()}
                job.result.update(before=True, after=True, revision=revision,
                                  reference_revision=[str(value) for value in reference_revision] if reference_revision else None,
                                  width=width, height=height,
                                  aligned=same_display, channels=result.channels)
                job.state = "ready"

    def _run_current(self, job, path, longest_edge):
        source, _ = fits.inspect_fits(path)
        if job.expected_revision is not None and source.revision != job.expected_revision:
            raise errors.StorageError("SOURCE_CHANGED")
        params = job.command.values(job.values, source.channels)
        key = (path, source.revision, longest_edge)
        if key != job.before_key:
            inspected, job.before_png = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge)
            if inspected.revision != source.revision:
                raise errors.StorageError("SOURCE_CHANGED")
            job.before_key = key
        width, height = fits.preview_dimensions(source.width, source.height, longest_edge)
        with self.lock:
            job.checkpoint()
            job.result.update(before=True, revision=[str(item) for item in source.revision],
                              width=width, height=height, channels=source.channels, parameters=params)
        config = self.software.current()
        scope = self.runtime.node_results.for_scope(job.owner)
        with prepare_result(scope) as temporary:
            work = Path(temporary)
            output, _ = stretch(path, config, params, work, job.checkpoint,
                                revision=source.revision, scratch_bytes=source.scratch_bytes, command=job.command)
            result, after = fits.inspect_fits(output, thumbnail=True, longest_edge=longest_edge)
            check_output(source, result)
            prepared = work / "version"
            image = scope.output(prepared, CURRENT_IMAGE_PORT, CURRENT_IMAGE_NAME)
            image.parent.mkdir(parents=True)
            output.replace(image)
            preview = scope.preview(prepared, CURRENT_PREVIEW_NAME)
            preview.parent.mkdir()
            preview.write_bytes(after)
            with self.lock:
                job.checkpoint()
                current = self.current.get(job.owner) is job
                if not current and not job.queue_readers:
                    raise errors.StorageError("PREVIEW_CANCELLED")
                published = scope.publish_version(work, job.id)
                job.output = published / image.relative_to(prepared)
                job.images["after"] = published / preview.relative_to(prepared)
                job.software_fingerprint = config["fingerprint"]
                job.result.update(after=True, aligned=self._aligned(source, result), version=config["version"],
                                  image_path=str(job.output))
                job.state = "ready"
                if current:
                    previous = self.published.get(job.owner)
                    self.published[job.owner] = job
                    if previous is not None:
                        self._discard_candidate(previous)

    @staticmethod
    def _aligned(source, result):
        for frame in (source, result):
            if str(dict(frame.metadata).get("ROWORDER", "BOTTOM-UP")).strip().upper() not in {"TOP-DOWN", "BOTTOM-UP"}:
                return False
        return tuple(pair for pair in source.coordinate_keys if pair[0] != "ROWORDER") == tuple(
            pair for pair in result.coordinate_keys if pair[0] != "ROWORDER"
        )

