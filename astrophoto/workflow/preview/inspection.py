"""Inspect the input and current result of a live canvas node."""

import asyncio
import base64
import os
from collections import OrderedDict
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from ...assets import fits
from ...assets.library.locations import resolve_input
from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import fingerprint, source_stat
from ...storage.paths import checked_path
from ...system import runlog
from .display import DisplayRequest, render_view

TTL = 900


@dataclass(frozen=True)
class Input:
    target: tuple
    source: str
    revision: tuple
    expires: float


class NodeTuning:
    def __init__(self, runtime):
        self.runtime = runtime
        self.inputs = OrderedDict()

    @property
    def service(self):
        bundle = self.runtime.processing_bundle
        service = bundle.previews if bundle is not None else None
        if service is None:
            raise StorageError("PREVIEW_UNAVAILABLE")
        return service

    def _path(self, source):
        if self.runtime.storage is None:
            raise StorageError("STORAGE_UNAVAILABLE",
                               diagnostic=FailureEvidence("resolve_preview_input", "storage_not_open"))
        _, path = resolve_input(self.runtime.storage, source)
        return checked_path(path)

    def _read_source(self, source):
        path = self._path(source)
        if path.suffix.lower() not in fits.SUFFIXES:
            raise StorageError("FITS_INVALID",
                               diagnostic=FailureEvidence("validate_preview_input", "fits_extension_unsupported"))
        return tuple(fingerprint(source_stat(path)))

    def _validate_provenance(self, provenance):
        if not isinstance(provenance, list):
            raise StorageError("SOURCE_CHANGED")
        for entry in provenance:
            if not isinstance(entry, dict) or not isinstance(entry.get("sources"), dict) or not isinstance(entry.get("sourceRefs"), list):
                raise StorageError("SOURCE_CHANGED")
            sources = entry["sources"]
            for path, expected in sources.items():
                if not isinstance(path, str) or not isinstance(expected, list):
                    raise StorageError("SOURCE_CHANGED")
                if fingerprint(source_stat(checked_path(path))) != expected:
                    raise StorageError("SOURCE_CHANGED")
            normalized = {os.path.normcase(path) for path in sources}
            for source in entry["sourceRefs"]:
                if not isinstance(source, str) or os.path.normcase(str(self._path(source))) not in normalized:
                    raise StorageError("SOURCE_CHANGED")

    async def inspect(self, session, reply):
        source = reply.pop("private_source", None)
        scope = reply.pop("private_result_scope", None)
        reply.pop("private_formal", None)
        provenance = reply.pop("private_provenance", [])
        if not reply.get("preview_capability"):
            return {**reply, "input_state": "unsupported"}
        if not source:
            return {**reply, "input_state": "missing"}
        try:
            await asyncio.to_thread(self._validate_provenance, provenance)
            revision = await asyncio.to_thread(self._read_source, source)
        except (StorageError, OSError) as exc:
            code = exc.code if isinstance(exc, StorageError) else "SOURCE_UNAVAILABLE"
            evidence = exc.diagnostic if isinstance(exc, StorageError) else None
            evidence = evidence or FailureEvidence("inspect_preview_input",
                                                   "source_changed" if code == "SOURCE_CHANGED" else "read_failed")
            event_id = runlog.record(
                "preview.job", "observed", outcome="failed", error_code=code,
                stage=evidence.stage, reason_code=evidence.reason_code, failure_role="primary",
                source="host.preview", node_id=str(reply["node_id"]), attrs={"preview_state": "unavailable"})
            result = {**reply, "input_state": "unavailable", "input_error": code,
                      "stage": evidence.stage, "reason_code": evidence.reason_code}
            if event_id is not None:
                result["event_id"] = event_id
            return result

        target = (session, reply["target_id"], reply["node_id"])
        now = monotonic()
        for ref, record in list(self.inputs.items()):
            if record.expires <= now:
                self.inputs.pop(ref)
        ref = next((key for key, record in self.inputs.items()
                    if (record.target, record.source, record.revision) == (target, source, revision)), None)
        if ref is None:
            ref = str(uuid4())
        self.inputs[ref] = Input(target, source, revision, now + TTL)
        self.inputs.move_to_end(ref)
        if len(self.inputs) > 256:
            self.inputs.popitem(last=False)
        summary = {**reply, "input_state": "available", "input_ref": ref, "current_result_state": "missing"}
        job = await asyncio.to_thread(self.service.current_job, scope, source, reply["parameters"]) if scope else None
        if job is not None:
            summary["current_result_state"] = job.state
            if job.state == "ready":
                summary["current_result"] = {"result_id": job.id, "aligned": job.result["aligned"]}
            elif job.result.get("error"):
                summary["current_result_error"] = job.result["error"]
        return summary

    async def validate_input(self, ref, target):
        value = self.inputs.get(ref)
        if value is None or value.expires <= monotonic() or value.target != target:
            raise StorageError("INPUT_REFERENCE_EXPIRED")
        if await asyncio.to_thread(self._read_source, value.source) != value.revision:
            raise StorageError("SOURCE_CHANGED")
        return value

    async def compare(self, request, live):
        current = await live(request)
        if current.get("input_ref") != request["input_ref"]:
            raise StorageError("SOURCE_CHANGED")
        target = (request["session_id"], request["target_id"], request["node_id"])
        value = await self.validate_input(request["input_ref"], target)
        view = request.get("view", "full")
        if view not in fits.VIEWS:
            raise StorageError("INVALID_REQUEST")
        result = current.get("current_result")
        if result and not result["aligned"] and view != "full":
            raise StorageError("PREVIEW_UNALIGNED_USE_FULL")
        before = await asyncio.to_thread(render_view, self._path(value.source), DisplayRequest(), view,
                                         expected=value.revision)
        images = [("input", before)]
        if result:
            after = await asyncio.to_thread(self.service.current_view, result["result_id"], view)
            images.append(("current", after))
        return {
            "images": [{"side": side, "geometry": geometry, "data": base64.b64encode(data).decode("ascii")}
                       for side, (geometry, data) in images],
            "view": view, "input_ref": request["input_ref"],
            "result_id": result["result_id"] if result else None,
            "effective_parameters": current["parameters"],
            "aligned": result["aligned"] if result else True,
        }
