"""Cancellable previews over the active cache."""

import hashlib
import json
import logging
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from ._dependencies import config as core_config, errors, fits, locations, manager, paths, runlog, storage_config
from .commands import AUTOSTRETCH, Command
from .memory_preview import MAX_REUSABLE_DISPLAY_BYTES, MemoryPreviewService, memory_preview_png
from .processing import (
    SCRATCH_FILES, SCRATCH_PREFIX, check_output, needs_float_preview, prepare_fits, prepare_preview_input,
    prepare_result, run_script, script_target, stage_siril_input, stretch,
)
from .resident_preview import ResidentPreview
from .session import quote

from ._dependencies import DisplayStretch, render_preview_png

TTL = 900
logger = logging.getLogger(__name__)
CURRENT_IMAGE_PORT = "image"
CURRENT_IMAGE_NAME = "result.fit"
CURRENT_PREVIEW_NAME = "image.png"
MAX_RETAINED_INPUT_BYTES = 512 * 1024 ** 2
PREVIEW_INPUT_FILES = (*SCRATCH_FILES, "float.fit", "preview.fit")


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
    displayed: threading.Event = field(default_factory=threading.Event)
    early_png: bytes | None = None
    superseded: bool = False
    output: Path | None = None
    queue_readers: int = 0
    keep_output: bool = False
    before_png: bytes | None = None
    before_key: tuple | None = None
    before_stretch: DisplayStretch | None = None
    operation: str | None = None
    preview_revisions: dict = field(default_factory=dict)
    input_factor: int = 1
    display_factor: int | None = None
    display_linked: bool = True
    display_auto_stretch: bool = True
    queue: bool = False
    execution_candidate: bool = False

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
        self._recent_result = None
        self._closing = False
        self._thumbnail_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="astrophoto-source-preview")
        self._channel_workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="astrophoto-preview-channel")
        self._pending_thumbnails = {}
        self._thumbnail_readers = {}
        self._last_thumbnail = None
        self._resident = ResidentPreview(runtime.root) if os.name == "nt" and runtime is not None else None
        self._memory = MemoryPreviewService(runtime.root) if self._resident else None
        self._input_lock = threading.Lock()
        self._prepared_input = None

    def shutdown(self):
        with self.lock:
            self._closing = True
            workers = tuple(self.workers)
            for job in self.jobs.values():
                job.superseded = False
                job.stop.set()
        for worker in workers:
            worker.join()
        self._thumbnail_worker.shutdown(cancel_futures=True)
        self._channel_workers.shutdown(cancel_futures=True)
        self._last_thumbnail = None
        try:
            try:
                if self._memory is not None:
                    self._memory.close()
            finally:
                if self._resident is not None:
                    self._resident.close()
        finally:
            self._drop_prepared_input()
            for job in self.published.values():
                self._remove_current(job)
        self._recent_result = None

    def _source_thumbnail(self, key):
        with self.lock:
            if self._last_thumbnail is not None and self._last_thumbnail[0] == key:
                thumbnail = Future()
                thumbnail.set_result(self._last_thumbnail[1])
                return thumbnail
            thumbnail = self._pending_thumbnails.get(key)
            if (thumbnail is not None and not thumbnail.cancelled()
                    and (not thumbnail.done() or thumbnail.exception() is None)):
                self._thumbnail_readers[thumbnail] += 1
                return thumbnail
            thumbnail = self._thumbnail_worker.submit(self._inspect_thumbnail, *key)
            self._pending_thumbnails[key] = thumbnail
            self._thumbnail_readers[thumbnail] = 1
            thumbnail.add_done_callback(lambda completed: self._finish_thumbnail(key, completed))
            return thumbnail

    @staticmethod
    def _inspect_thumbnail(path, revision, longest_edge, linked=None):
        if linked is not None:
            rendered = render_preview_png(path, resize_factor=longest_edge, linked=linked)
            if tuple(manager.fingerprint(manager.source_stat(path))) != revision:
                raise errors.StorageError("SOURCE_CHANGED")
            return rendered
        options = {"compress_level": 1} if longest_edge == 0 else {}
        inspected, png = fits.inspect_fits(path, thumbnail=True, longest_edge=longest_edge, **options)
        if inspected.revision != revision:
            raise errors.StorageError("SOURCE_CHANGED")
        return png

    def _finish_thumbnail(self, key, thumbnail):
        with self.lock:
            if self._pending_thumbnails.get(key) is thumbnail:
                self._pending_thumbnails.pop(key)
            self._thumbnail_readers.pop(thumbnail, None)
            if not thumbnail.cancelled() and thumbnail.exception() is None:
                self._last_thumbnail = key, thumbnail.result()

    def _release_thumbnail(self, thumbnail):
        with self.lock:
            readers = self._thumbnail_readers.get(thumbnail)
            if readers == 1:
                self._thumbnail_readers[thumbnail] = 0
                thumbnail.cancel()
            elif readers:
                self._thumbnail_readers[thumbnail] = readers - 1

    def _publish_before(self, job, key, rendered):
        with self.lock:
            if not job.stop.is_set():
                png, stretch = (rendered, None) if job.display_factor is None else rendered
                job.before_png, job.before_key = png, key
                job.before_stretch = stretch
                job.result["before"] = True

    def _attach_thumbnail(self, job, key):
        thumbnail = self._source_thumbnail(key)

        def ready(completed):
            if not completed.cancelled() and completed.exception() is None:
                self._publish_before(job, key, completed.result())

        thumbnail.add_done_callback(ready)
        return thumbnail

    def _wait_before(self, job, key, thumbnail):
        while not wait((thumbnail,), timeout=.05).done:
            job.checkpoint()
        rendered = thumbnail.result()
        self._publish_before(job, key, rendered)

    def _run_worker(self, job):
        started = time.monotonic()
        runlog.record("preview.job", "started", source="host.preview", preview_id=job.id,
                      attrs={"preview_state": job.state})
        try:
            self._run(job)
        finally:
            with self.lock:
                state = job.state
                job.early_png = None
            runlog.record("preview.job", "finished",
                          outcome="succeeded" if state == "ready" else "cancelled" if state == "cancelled" else "failed",
                          error_code=job.result.get("error"),
                          stage=state if state not in {"ready", "cancelled"} else None,
                          reason_code="siril_output_invalid" if state not in {"ready", "cancelled"} else None,
                          failure_role="primary" if state not in {"ready", "cancelled"} else None,
                          duration_ms=(time.monotonic() - started) * 1000,
                          source="host.preview", preview_id=job.id,
                          attrs={"preview_state": state})
            job.displayed.set()
            job.ready.set()
            with self.lock:
                self.workers.discard(threading.current_thread())

    def forget_current(self, owner):
        with self.lock:
            self.current.pop(owner, None)
            if self._recent_result is not None and self._recent_result.owner == owner:
                self._recent_result = None
            for job in tuple(self.jobs.values()):
                if job.owner != owner:
                    continue
                job.superseded = False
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

    def _retire_published(self, job):
        self._discard_candidate(job)
        if not job.queue_readers:
            self.jobs.pop(job.id, None)

    def _drop_recent_result(self, *, preserve=None):
        recent, self._recent_result = self._recent_result, None
        if recent is not None and recent is not preserve:
            self._retire_published(recent)

    def _set_published(self, job):
        previous = self.published.get(job.owner)
        self.published[job.owner] = job
        if previous is None or previous is job:
            return
        self._drop_recent_result(preserve=job)
        if previous.before_key == job.before_key and not previous.stop.is_set():
            self._recent_result = previous
        else:
            self._retire_published(previous)

    def _restore_result(self, owner, asset, values, factor, display_factor, display_linked):
        for candidate in (self.published.get(owner), self._recent_result):
            if (candidate is None or candidate.owner != owner or candidate.asset != asset or candidate.values != values
                    or candidate.stop.is_set() or candidate.input_factor != factor or candidate.before_key is None
                    or candidate.display_factor != display_factor or candidate.display_linked != display_linked
                    or time.monotonic() - candidate.touched > TTL):
                continue
            try:
                self.validate(candidate.id)
            except errors.StorageError:
                continue
            pending = self.current.get(owner)
            if pending is not None and pending.state in {"queued", "running"} and not pending.queue_readers:
                if not pending.stop.is_set():
                    pending.superseded = True
                pending.stop.set()
            self.current[owner] = candidate
            self._set_published(candidate)
            return candidate
        return None

    def current_job(self, owner, asset, values):
        with self.lock:
            job = self.current.get(owner)
            if job is None or job.values != values or job.stop.is_set():
                return None
        if job.asset != asset:
            try:
                previous_path = locations.resolve_input(self.runtime, job.asset)[1]
            except errors.StorageError:
                return None
            if previous_path != locations.resolve_input(self.runtime, asset)[1]:
                return None
        if job.state == "ready":
            try:
                self.validate(job.id)
            except errors.StorageError:
                return None
        return job

    def execute_current(self, owner, asset, values, checkpoint, *, publish_formal=None):
        with self.lock:
            job = self.current_job(owner, asset, values)
            if job is not None and job.input_factor == 1 and not job.queue and job.state in {"queued", "running"}:
                _, path = locations.resolve_input(self.runtime, asset)
                source, _ = fits.inspect_fits(path)
                if needs_float_preview(source):
                    job = None
            if (job is None or job.input_factor != 1 or job.state in {"failed", "cancelled"}
                    or (job.state == "ready" and not job.execution_candidate)):
                started = self.start(owner, asset, values, queue=True)
                job = self._job(started["job_id"])
            job.queue_readers += 1
        try:
            while not job.ready.wait(.05):
                checkpoint()
            checkpoint()
            with self.lock:
                if job.state != "ready" or job.stop.is_set() or job.output is None or not job.execution_candidate:
                    raise errors.StorageError(job.result.get("error", "PREVIEW_CANCELLED"))
                self.validate(job.id)
                result = job.output, job.id
                if publish_formal is not None:
                    scope = self.runtime.node_results.for_scope(owner)
                    relative_key = f"outputs/{CURRENT_IMAGE_PORT}/{CURRENT_IMAGE_NAME}"
                    scope.mark_formal_version(job.id, relative_key,
                                              expected_fingerprint=job.preview_revisions["output"])
                    # Reserve the verified output before another preview or node removal can retire it.
                    result += (publish_formal(owner, job.id, relative_key),)
                job.keep_output = True
                return result
        finally:
            with self.lock:
                job.queue_readers -= 1
                if self.current.get(owner) is not job and self.published.get(owner) is not job and self._recent_result is not job:
                    self._discard_candidate(job)

    def current_view(self, job_id, view):
        with self.lock:
            job = self._job(job_id)
            if self.current.get(job.owner) is not job or job.state != "ready" or job.output is None:
                raise errors.StorageError("CURRENT_RESULT_UNAVAILABLE")
            revision = tuple(manager.fingerprint(manager.source_stat(job.output)))
            return fits.agent_views(job.output, revision, (view,))[view]

    def start(self, owner, asset, values, formal=None, *, command=AUTOSTRETCH,
              expected_revision=None, display_only=False, operation=None, queue=False, input_factor=1,
              display_factor=None, display_linked=True, display_auto_stretch=True):
        if operation is None:
            command.values(values, 3)
        managed = command.name == "autostretch" and not formal and not display_only
        reusable = self.current_job(owner, asset, values) if managed and expected_revision is None else None
        with self.lock:
            if self._closing or self.runtime.closing.is_set():
                raise errors.StorageError("PREVIEW_UNAVAILABLE")
            settings = storage_config.load_storage_settings(self.runtime.root)
            if not self.software.lifecycle.enabled(settings):
                raise errors.StorageError("SIRIL_DISABLED")
            factor = 1 if queue else input_factor
            current = self.current.get(owner)
            detached = queue and current is not None and (
                current.input_factor != 1 or not current.execution_candidate
            )
            if not detached and reusable and self.current.get(owner) is reusable and not reusable.stop.is_set():
                if (reusable.input_factor == factor and (not queue or reusable.execution_candidate)
                        and reusable.display_factor == display_factor and reusable.display_linked == display_linked
                        and reusable.state in {"queued", "running", "ready"}):
                    return {"job_id": reusable.id, "state": reusable.state}
            if managed and not detached:
                if expected_revision is None:
                    restored = self._restore_result(owner, asset, values, factor, display_factor, display_linked)
                    if restored is not None:
                        return {"job_id": restored.id, "state": restored.state}
                self._drop_recent_result()
            now = time.monotonic()
            for job in list(self.jobs.values()):
                if job.queue_readers:
                    continue
                if not detached and job.owner == owner and job.state in {"queued", "running"}:
                    if not job.stop.is_set():
                        job.superseded = True
                    job.stop.set()
                if (self.current.get(job.owner) is not job and job.state not in {"queued", "running"}
                        and self.published.get(job.owner) is not job and self._recent_result is not job
                        and (now - job.touched > TTL or len(self.jobs) >= 128)):
                    self.jobs.pop(job.id, None)
                    self._discard_candidate(job)
            job = PreviewJob(str(uuid4()), owner, asset, values, formal, display_only, command,
                             expected_revision=expected_revision, operation=operation, input_factor=factor, queue=queue,
                             display_factor=display_factor, display_linked=display_linked,
                             display_auto_stretch=display_auto_stretch)
            if managed and not detached:
                previous = self.current.get(owner)
                if previous is not None:
                    job.before_png, job.before_key = previous.before_png, previous.before_key
                    job.before_stretch = previous.before_stretch
                    if not previous.queue_readers and self.published.get(owner) is not previous:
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
            return {"job_id": job.id, "state": job.state, "cancel_requested": job.stop.is_set(), **job.result}

    def wait_status(self, job_id, *, display=False):
        with self.lock:
            job = self._job(job_id)
        (job.displayed if display else job.ready).wait(8)
        return self.status(job_id)

    def cancel(self, job_id):
        with self.lock:
            job = self._job(job_id)
            if not job.queue_readers:
                job.superseded = False
                job.stop.set()
            result = {"job_id": job.id, "state": job.state, "cancel_requested": job.stop.is_set()}
        runlog.record(
            "preview.cancel", "observed",
            outcome="accepted" if result["cancel_requested"] else "denied",
            stage="cancel_preview" if not result["cancel_requested"] else None,
            reason_code="preview_has_active_readers" if not result["cancel_requested"] else None,
            error_code="PREVIEW_CANCEL_UNAVAILABLE" if not result["cancel_requested"] else None,
            failure_role="primary" if not result["cancel_requested"] else None,
            source="host.preview", preview_id=job_id,
            attrs={"preview_state": result["state"]})
        return result

    def read(self, job_id, side, *, validate_only=False):
        with self.lock:
            job = self._job(job_id)
            path = job.images.get(side)
            expected = job.result.get("revision")
            if side == "after" and job.early_png is not None and job.output is None:
                if job.stop.is_set() or not self._current_source_matches(job, expected):
                    raise errors.StorageError("PREVIEW_STALE")
                return None if validate_only else job.early_png
            if job.operation is not None and path is not None:
                if job.stop.is_set() or not self._current_source_matches(job, expected):
                    raise errors.StorageError("PREVIEW_STALE")
                scope = self.runtime.node_results.for_scope(job.owner)
                with scope.store.lock:
                    if not path.is_file() or tuple(manager.fingerprint(manager.source_stat(path))) != job.preview_revisions[side]:
                        raise errors.StorageError("PREVIEW_STALE")
                    return None if validate_only else path.read_bytes()
            if job.output is not None or (side == "before" and job.before_png is not None and expected is not None):
                if (job.display_factor is not None and job.stop.is_set()) or not self._current_source_matches(job, expected):
                    raise errors.StorageError("PREVIEW_STALE")
                if side == "before" and job.before_png is not None:
                    return None if validate_only else job.before_png
                if side == "after" and job.output is not None and job.output.is_file():
                    preview = job.images["after"]
                    if preview.is_file():
                        for key, result_path in (("output", job.output), ("after", preview)):
                            if tuple(manager.fingerprint(manager.source_stat(result_path))) != job.preview_revisions[key]:
                                raise errors.StorageError("PREVIEW_STALE")
                        return None if validate_only else preview.read_bytes()
                raise errors.StorageError("PREVIEW_NOT_FOUND")
        if path is None:
            raise errors.StorageError("PREVIEW_NOT_FOUND")
        if [str(value) for value in manager.fingerprint(manager.source_stat(locations.resolve_input(self.runtime, job.asset)[1]))] != expected:
            raise errors.StorageError("PREVIEW_STALE")
        if job.formal and side == "after":
            current = manager.fingerprint(manager.source_stat(locations.resolve_result(self.runtime, job.formal)))
            if [str(item) for item in current] != job.result.get("output_revision"):
                raise errors.StorageError("PREVIEW_STALE")
        return self.runtime.cache.read_entry("previews", path, validate_only=validate_only)

    def _current_source_matches(self, job, expected):
        path = locations.resolve_input(self.runtime, job.asset)[1]
        if [str(value) for value in manager.fingerprint(manager.source_stat(path))] != expected:
            return False
        reference = job.values.get("reference_path")
        if reference:
            path = locations.resolve_input(self.runtime, reference)[1]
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

    def _formal_result(self, job, source_id, revision, params):
        output = locations.resolve_result(self.runtime, job.formal)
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
        result, png = fits.inspect_fits(output, thumbnail=True, resize_factor=job.input_factor)
        return result, png, receipt["siril_version"]

    def _run(self, job):
        with self.lock:
            job.state = "running"
        try:
            job.checkpoint()
            runtime = self.runtime
            identity, path = locations.resolve_input(runtime, job.asset)
            if job.operation is not None:
                self._run_operation(job, path)
                return
            if job.display_only:
                source, _ = fits.inspect_fits(path)
                png, _ = render_preview_png(path, resize_factor=job.input_factor, linked=job.display_linked,
                                            auto_stretch=job.display_auto_stretch, checkpoint=job.checkpoint)
                image = runtime.cache.store("previews", png)
                width, height = fits.preview_dimensions(source.width, source.height, 0, resize_factor=job.input_factor)
                with self.lock:
                    job.checkpoint()
                    job.images["after"] = image
                    job.result.update(revision=[str(value) for value in source.revision], width=width, height=height,
                                      channels=source.channels, input_factor=job.input_factor, after=True)
                    job.state = "ready"
                return
            if job.command.name == "autostretch" and not job.formal and not job.display_only:
                self._run_current(job, path)
                return
            source, before = fits.inspect_fits(path, thumbnail=True, resize_factor=job.input_factor)
            if job.expected_revision is not None and source.revision != job.expected_revision:
                raise errors.StorageError("SOURCE_CHANGED")
            width, height = fits.preview_dimensions(source.width, source.height, 0, resize_factor=job.input_factor)
            params = job.command.values(job.values, source.channels)
            revision = [str(value) for value in source.revision]
            before_path = runtime.cache.store("previews", before)
            with self.lock:
                job.result.update(revision=revision, width=width, height=height, channels=source.channels,
                                  parameters=params, before=True, input_factor=job.input_factor)
                job.images["before"] = before_path
            if job.formal:
                result, after, version = self._formal_result(job, identity, source.revision, params)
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
            key = (job.command.name, job.asset, source.revision, parameter_hash, tuple(config["fingerprint"]), "linear-png-v3", job.input_factor)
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
                    result, after = fits.inspect_fits(output, thumbnail=True, resize_factor=job.input_factor)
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

    def _run_operation(self, job, path):
        source, _ = fits.inspect_fits(path)
        operation = job.operation.split()[0]
        same_display = operation == "satu"
        display_factor = job.display_factor or (1 if operation == "asinh" else job.input_factor)
        if same_display:
            from .nodes.saturation import saturation_input

            saturation_input(source)
        if operation == "rmgreen" and source.channels != 3:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Green reduction requires an RGB image")
        if operation == "ccm" and source.channels != 3:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Color conversion requires an RGB image")
        if operation in {"ght", "invght", "modasinh", "invmodasinh"}:
            from .nodes.ght import check_input
            check_input(source, job.values["color"])
        if operation == "linstretch":
            from .nodes.linear_stretch import _check_input
            _check_input(source, job.values["channels"], job.values["saturation"])
        if operation in {"mtf", "invmtf"}:
            from .nodes.midtones import check_input
            check_input(source, job.values["channels"])
        if operation == "unpurple":
            from .nodes.purple_reduction import check_input
            check_input(source)
        if operation == "unsharp":
            from .nodes.unsharp import check_input
            check_input(source)
        if operation == "sb":
            from .nodes.split_bregman import check_sb_input
            check_sb_input(path)
        reference_path = None
        reference_revision = None
        if operation in {"linear_match", "epf", "sb", "wiener", "rl", "arithmetic"} and job.values.get("reference_path"):
            _, reference_path = locations.resolve_input(self.runtime, job.values["reference_path"])
            reference, _ = fits.inspect_fits(reference_path)
            if operation == "linear_match" and (reference.width, reference.height, reference.channels) != (source.width, source.height, source.channels):
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Target and reference must have matching dimensions and channels")
            reference_revision = reference.revision
        if operation == "epf":
            from .nodes.edge_preserving import inspect_inputs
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
            _, png = fits.inspect_fits(stretched, thumbnail=True, resize_factor=display_factor)
            return png

        scope = self.runtime.node_results.for_scope(job.owner)
        with prepare_result(scope) as directory:
            working = Path(directory)
            from .nodes.green_reduction import SCNR_DIAGNOSTICS

            input_path, input_frame = path, source
            if operation == "asinh" and (job.input_factor != 1 or needs_float_preview(source)):
                proxy_dir = working / "input"
                proxy_dir.mkdir()
                manager.choose_space(proxy_dir, source.scratch_bytes)
                input_path = prepare_preview_input(path, source, job.input_factor, proxy_dir, config, checkpoint)
                input_frame, _ = fits.inspect_fits(input_path)
                if input_frame.bitpix != -32:
                    raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Expected float32 preview input")
            if operation == "wavelet":
                from .nodes.wavelet_adjust import run_wavelet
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
                    from .nodes.denoise import DENOISE_DIAGNOSTICS
                    diagnostics = {"expected_diagnostics": DENOISE_DIAGNOSTICS}
                if operation == "fmedian":
                    from .nodes.median_filter import EXPECTED_DIAGNOSTICS
                    diagnostics = {"expected_diagnostics": EXPECTED_DIAGNOSTICS}
                if operation in {"sb", "wiener", "rl"}:
                    diagnostics["manage_process_tree"] = True
                commands = (f"load {quote(input_path.as_posix())}", job.operation, "save result")
                if operation in {"sb", "wiener", "rl"}:
                    if operation == "sb":
                        from .nodes.split_bregman import prepare_psf, sb_operations
                        kernel, _ = prepare_psf(self.runtime, str(reference_path), working) if reference_path else (None, None)
                        commands = (*sb_operations(path, kernel, job.values["alpha"], job.values["iters"]), "save result")
                    elif operation == "wiener":
                        from .nodes.wiener import psf_load_command, snapshot_psf, wiener_command
                        kernel = snapshot_psf(self.runtime, str(reference_path), working, checkpoint) if reference_path else None
                        command = wiener_command(job.values["alpha"], kernel)
                        preload = (psf_load_command(kernel),) if kernel else ()
                        commands = (f"load {quote(path.as_posix())}", *preload, command, "save result")
                    else:
                        from .nodes.psf_generation import validate_psf
                        from .nodes.richardson_lucy import rl_command, rl_psf_load_command
                        kernel = working / "rl-psf.fit"
                        manager.stage_copy(reference_path, kernel, list(reference_revision), checkpoint, checksum=True)
                        validate_psf(kernel)
                        fields = ("iterations", "method", "step", "regularization", "alpha", "stop_enabled", "stop")
                        command = rl_command(kernel.as_posix(), **{key: job.values[key] for key in fields})
                        commands = (f"load {quote(path.as_posix())}", rl_psf_load_command(kernel.as_posix()), command, "save result")
                if operation == "arithmetic":
                    from .nodes.arithmetic import arithmetic_command, prepare_second
                    second = prepare_second(self.runtime, str(path), str(reference_path), working)[0] if reference_path else None
                    command = arithmetic_command(job.values["operation"], job.values["scalar"], job.values["offset"], second)
                    commands = ("set32bits", f"load {quote(path.as_posix())}", command, "save result")
                if operation == "fill":
                    from .nodes.region_fill import fill_command
                    try:
                        rectangle = json.loads(job.values["rectangle"]) if job.values["mode"] == "region" else None
                    except (ValueError, TypeError) as exc:
                        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a fill region") from exc
                    command = fill_command(job.values["mode"], job.values["value"], rectangle, source)
                    orientation = ("mirrorx -bottomup",) if job.values["mode"] == "region" and dict(source.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN" else ()
                    commands = (f"load {quote(path.as_posix())}", *orientation, command, "save result")
                if operation == "threshold":
                    from .nodes.pixel_thresholds import threshold_command
                    command = threshold_command(job.values["mode"], job.values["low"], job.values["high"], source)
                    commands = (f"load {quote(path.as_posix())}", command, "save result")
                if operation == "rgradient":
                    from .nodes.rgradient import gradient_operations
                    commands = gradient_operations(path, source, working, **job.values, checkpoint=checkpoint)
                log = run_script(cli, working, working, commands, checkpoint,
                                 timeout=3600, **diagnostics)
                if operation == "linear_match":
                    from .nodes.linear_matching import validate_linear_log
                    validate_linear_log(log, source.channels)
                if operation == "fmedian" and "Median filter applied" not in log:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not confirm that the median filter finished")
                if operation == "rl" and "Richardson-Lucy deconvolution" not in log:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not confirm Richardson-Lucy deconvolution")
                result_path = working / "result.fit"
            if not result_path.is_file():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a preview image")
            result, after = fits.inspect_fits(result_path, thumbnail=same_display, resize_factor=display_factor)
            if operation == "asinh":
                check_output(input_frame, result)
            if operation == "ccm":
                from .nodes.ccm import check_finite
                check_finite(result_path)
                check_output(source, result)
            if operation == "autoghs":
                from .nodes.auto_ghs import check_finite_image
                check_finite_image(result_path)
                check_output(source, result)
            if operation in {"ght", "invght", "modasinh", "invmodasinh", "linstretch"}:
                from .nodes.ght import check_finite
                check_finite(result_path)
                check_output(source, result)
            if operation in {"mtf", "invmtf"}:
                from .nodes.midtones import validate_frame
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
            if job.display_factor is not None:
                before, display_stretch = render_preview_png(
                    path, resize_factor=display_factor, linked=job.display_linked, checkpoint=checkpoint,
                )
                after, _ = render_preview_png(result_path, resize_factor=display_factor, stretch=display_stretch,
                                              checkpoint=checkpoint)
            elif same_display:
                check_output(source, result)
                before = after
                if result_path != path:
                    _, before = fits.inspect_fits(path, thumbnail=True, resize_factor=display_factor)
            else:
                before = display(input_path, input_frame, working / "before")
                after = display(result_path, result, working / "after")
            if [str(value) for value in manager.fingerprint(manager.source_stat(path))] != revision:
                raise errors.StorageError("SOURCE_CHANGED")
            if reference_path is not None and tuple(manager.fingerprint(manager.source_stat(reference_path))) != tuple(reference_revision):
                raise errors.StorageError("SOURCE_CHANGED")
            width, height = fits.preview_dimensions(result.width, result.height, 0, resize_factor=display_factor)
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
                                  width=width, height=height, input_factor=job.input_factor,
                                  aligned=same_display or (job.display_factor is not None and self._aligned(source, result)),
                                  channels=result.channels)
                if job.display_factor is not None:
                    job.result.update(display_factor=job.display_factor, display_linked=job.display_linked)
                job.state = "ready"

    def _drop_prepared_input(self):
        if self._prepared_input is not None:
            _, lease, _, _ = self._prepared_input
            self._prepared_input = None
            lease.close()

    @contextmanager
    def _preview_input(self, job, path, source, configuration):
        if job.queue or (job.input_factor == 1 and not needs_float_preview(source)):
            yield path, source
            return
        key = (path, source.revision, job.input_factor, tuple(configuration["fingerprint"]))
        while not self._input_lock.acquire(timeout=.05):
            job.checkpoint()
        try:
            job.checkpoint()
            if self._prepared_input is None or self._prepared_input[0] != key:
                self._drop_prepared_input()
                with ExitStack() as lease:
                    working = lease.enter_context(self.runtime.cache.scratch(
                        source.scratch_bytes, prefix="autostretch-input-", files=PREVIEW_INPUT_FILES, shared=True,
                    ))
                    prepared = prepare_preview_input(path, source, job.input_factor, working, configuration, job.checkpoint)
                    info, _ = fits.inspect_fits(prepared)
                    if needs_float_preview(info):
                        raise errors.StorageError("SIRIL_OUTPUT_INVALID")
                    if manager.fingerprint(manager.source_stat(path)) != list(source.revision):
                        raise errors.StorageError("SOURCE_CHANGED")
                    for name in ("input.fit", "float.fit"):
                        intermediate = working / name
                        if intermediate != prepared:
                            paths.retry_windows_file_operation(lambda: intermediate.unlink(missing_ok=True))
                    self._prepared_input = key, lease.pop_all(), prepared, info
            _, _, prepared, info = self._prepared_input
            try:
                yield prepared, info
            finally:
                if info.revision[0] > MAX_RETAINED_INPUT_BYTES:
                    self._drop_prepared_input()
        finally:
            self._input_lock.release()

    def _run_current(self, job, path):
        source, _ = fits.inspect_fits(path)
        if job.expected_revision is not None and source.revision != job.expected_revision:
            raise errors.StorageError("SOURCE_CHANGED")
        try:
            config = self.software.current()
        except errors.StorageError as exc:
            if exc.code == "SIRIL_NOT_CONFIGURED":
                key = ((path, source.revision, job.display_factor, job.display_linked) if job.display_factor is not None
                       else (path, source.revision, core_config.DEFAULT_PREVIEW_LONGEST_EDGE))
                with self.lock:
                    job.result.update(revision=[str(item) for item in source.revision], channels=source.channels)
                    if job.display_factor is not None:
                        width, height = fits.preview_dimensions(source.width, source.height, 0, resize_factor=job.display_factor)
                        job.result.update(width=width, height=height, display_factor=job.display_factor,
                                          display_linked=job.display_linked, input_factor=job.input_factor)
                thumbnail = self._attach_thumbnail(job, key)
                try:
                    self._wait_before(job, key, thumbnail)
                finally:
                    self._release_thumbnail(thumbnail)
            raise
        with self._preview_input(job, path, source, config) as (effective_path, effective):
            self._run_current_input(job, path, source, effective_path, effective, config)

    def _run_current_input(self, job, original_path, source, path, effective, config):
        params = job.command.values(job.values, source.channels)
        edge = core_config.DEFAULT_PREVIEW_LONGEST_EDGE if job.queue else 0
        if job.display_factor is None:
            key = (path, effective.revision, edge)
            width, height = fits.preview_dimensions(effective.width, effective.height, edge)
        else:
            key = (original_path, source.revision, job.display_factor, job.display_linked)
            width, height = fits.preview_dimensions(source.width, source.height, 0, resize_factor=job.display_factor)
        with self.lock:
            job.checkpoint()
            job.execution_candidate = job.queue or (job.input_factor == 1 and effective is source)
            needs_thumbnail = key != job.before_key
            if needs_thumbnail:
                job.before_png, job.before_key, job.before_stretch = None, None, None
            job.result.update(before=not needs_thumbnail, revision=[str(item) for item in source.revision],
                              width=width, height=height, channels=source.channels, parameters=params)
            if not job.queue:
                job.result["input_factor"] = job.input_factor
            if job.display_factor is not None:
                job.result.update(display_factor=job.display_factor, display_linked=job.display_linked)
        thumbnail = self._attach_thumbnail(job, key) if needs_thumbnail else None
        try:
            self._process_current(job, path, effective, params, key, thumbnail, config)
        except Exception:
            if thumbnail is not None and not job.stop.is_set():
                self._wait_before(job, key, thumbnail)
            raise
        finally:
            if thumbnail is not None:
                self._release_thumbnail(thumbnail)

    def _process_current(self, job, path, source, params, key, thumbnail, config):
        longest_edge = key[2] if job.display_factor is None else None
        scope = self.runtime.node_results.for_scope(job.owner)
        metadata = dict(source.metadata)
        order = metadata.get("ROWORDER")
        zero = float(metadata.get("BZERO", 0))
        supported_pixels = (source.bitpix, zero) in {(-32, 0), (16, 32768)}
        supports_memory = (self._memory is not None and not job.queue
                           and source.width * source.height * source.channels <= MAX_REUSABLE_DISPLAY_BYTES
                           and supported_pixels and order in (None, "TOP-DOWN", "BOTTOM-UP")
                           and float(metadata.get("BSCALE", 1)) == 1)
        with prepare_result(scope) as temporary:
            work = Path(temporary)
            candidate = None
            if supports_memory:
                with self._memory.available(config, job.checkpoint) as worker:
                    if worker is not None:
                        candidate = self._process_memory(job, worker, path, work, source, params, key, order, zero)
            if candidate is None:
                if supports_memory:
                    self._memory.prepare(config)
                output, _ = stretch(path, config, params, work, job.checkpoint,
                                    revision=source.revision, scratch_bytes=source.scratch_bytes, command=job.command,
                                    resident=self._resident, prepare_output=False)
                after = prepare_fits(output, job.checkpoint, preview_edge=longest_edge,
                                     channel_executor=self._channel_workers)
                result, _ = fits.inspect_fits(output)
            else:
                output, after, result = candidate
            check_output(source, result)
            if thumbnail is not None:
                self._wait_before(job, key, thumbnail)
            if job.display_factor is not None:
                after, _ = render_preview_png(output, resize_factor=job.display_factor, stretch=job.before_stretch,
                                              checkpoint=job.checkpoint)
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
                if not self._current_source_matches(job, job.result["revision"]):
                    raise errors.StorageError("SOURCE_CHANGED")
                published = scope.publish_version(work, job.id)
                job.output = published / image.relative_to(prepared)
                if job.early_png is not None and job.early_png != after:
                    job.result["replace_display"] = True
                job.early_png = None
                job.images["after"] = published / preview.relative_to(prepared)
                job.preview_revisions = {
                    side: tuple(manager.fingerprint(manager.source_stat(path)))
                    for side, path in (("output", job.output), ("after", job.images["after"]))
                }
                job.software_fingerprint = config["fingerprint"]
                job.result.update(after=True, aligned=self._aligned(source, result), version=config["version"])
                if job.execution_candidate:
                    job.result["image_path"] = str(job.output)
                job.state = "ready"
                if current:
                    self._set_published(job)

    def _process_memory(self, job, worker, path, work, source, params, key, row_order, zero):
        def settle():
            if self._closing or self.runtime.closing.is_set() or not job.superseded:
                job.checkpoint()

        job.checkpoint()
        manager.choose_space(work, source.scratch_bytes)
        revision = job.result["revision"]
        if not self._current_source_matches(job, revision):
            raise errors.StorageError("SOURCE_CHANGED")
        input_path = stage_siril_input(path, work, source.revision, job.checkpoint)
        shape = source.channels, source.height, source.width
        output = work / "result.fit"
        with worker.display(input_path, shape, params, settle,
                            threads=self._memory.threads_for_frame(source.width, source.height),
                            bottom_up=row_order != "TOP-DOWN", unsigned16=source.bitpix == 16) as (pixels, invalid):
            job.checkpoint()
            worker.start_save(output, settle)
            after = None
            if job.display_factor is None:
                after = memory_preview_png(pixels, shape, key[2], self._channel_workers)
            if after is not None and not invalid and not job.stop.is_set():
                with self.lock:
                    if (job.before_key == key and job.before_png is not None
                            and self.current.get(job.owner) is job and self._current_source_matches(job, revision)):
                        job.early_png = after
                        job.result.update(display_ready=True, before=True, after=True, aligned=row_order is not None)
                        job.displayed.set()
            worker.finish(settle)
        job.checkpoint()
        if not self._current_source_matches(job, revision):
            raise errors.StorageError("SOURCE_CHANGED")
        result, _ = fits.inspect_fits(output)
        metadata = dict(result.metadata)
        if (invalid or result.bitpix != source.bitpix or metadata.get("ROWORDER") != row_order
                or float(metadata.get("BZERO", 0)) != zero or float(metadata.get("BSCALE", 1)) != 1):
            longest_edge = key[2] if job.display_factor is None else None
            after = prepare_fits(output, job.checkpoint, preview_edge=longest_edge, channel_executor=self._channel_workers)
            result, _ = fits.inspect_fits(output)
        return output, after, result

    @staticmethod
    def _aligned(source, result):
        for frame in (source, result):
            if str(dict(frame.metadata).get("ROWORDER", "BOTTOM-UP")).strip().upper() not in {"TOP-DOWN", "BOTTOM-UP"}:
                return False
        return tuple(pair for pair in source.coordinate_keys if pair[0] != "ROWORDER") == tuple(
            pair for pair in result.coordinate_keys if pair[0] != "ROWORDER"
        )

