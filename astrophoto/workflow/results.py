"""Hold formal node outputs for consumers in the same ComfyUI prompt."""

from contextlib import ExitStack
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from ..core.errors import StorageError
from ..storage.manager import file_hash, fingerprint, source_stat

if TYPE_CHECKING:
    from ..app import AstroPhotoRuntime


@dataclass(frozen=True, slots=True)
class FormalResult:
    id: str
    provenance: dict | None = field(default=None, compare=False, hash=False)


@dataclass(frozen=True)
class _Publication:
    result: FormalResult
    storage: "AstroPhotoRuntime"
    path: Path
    revision: list[int]
    provenance: dict | None = None


@dataclass(slots=True)
class _PromptResults:
    prompt_id: str
    leases: ExitStack = field(default_factory=ExitStack)
    publications: dict[str, _Publication] = field(default_factory=dict)
    closed: bool = False


_active: ContextVar[_PromptResults | None] = ContextVar("astrophoto_prompt_results", default=None)


def begin_prompt(prompt_id: str) -> None:
    if _active.get() is not None:
        raise RuntimeError("A ComfyUI prompt already owns this execution context")
    _active.set(_PromptResults(prompt_id))


def end_prompt(prompt_id: str) -> None:
    prompt = _active.get()
    if prompt is not None and prompt.prompt_id == prompt_id:
        _active.set(None)
        prompt.closed = True
        prompt.publications.clear()
        prompt.leases.close()


def prompt_result_cache_provider(cache_provider_type):
    """Adapt ComfyUI's public prompt callbacks without caching node values."""
    class PromptLifecycle(cache_provider_type):
        def should_cache(self, context, value=None):
            return False

        async def on_lookup(self, context):
            return None

        async def on_store(self, context, value):
            return None

        def on_prompt_start(self, prompt_id):
            begin_prompt(prompt_id)

        def on_prompt_end(self, prompt_id):
            end_prompt(prompt_id)

    return PromptLifecycle()


def _current_prompt() -> _PromptResults:
    prompt = _active.get()
    if prompt is None or prompt.closed:
        raise StorageError("FORMAL_RESULT_UNAVAILABLE", "A formal result requires an active ComfyUI prompt")
    return prompt


def publish_formal_result(storage: "AstroPhotoRuntime", *, scope: str, version: str, relative_key: str,
                          provenance: dict | None = None) -> FormalResult:
    """Pin a version already validated by its producer until the prompt ends."""
    prompt = _current_prompt()
    result = FormalResult(str(uuid4()), provenance)
    with ExitStack() as lease:
        output = lease.enter_context(storage.node_results.lease_version(scope, version, relative_key))
        prompt.publications[result.id] = _Publication(result, storage, output.path, list(output.fingerprint),
                                                      provenance)
        prompt.leases.callback(lease.pop_all().close)
    return result


def collect_formal_result(storage: "AstroPhotoRuntime", result: FormalResult, *, checkpoint) -> dict:
    """Collect the exact file the producer supplied to the current prompt."""
    prompt = _current_prompt()
    publication = prompt.publications.get(result.id) if isinstance(result, FormalResult) else None
    if publication is None or publication.result is not result or publication.storage is not storage:
        raise StorageError("FORMAL_RESULT_UNAVAILABLE", "Connect a formal result produced in this workflow run")

    def check_cancelled():
        checkpoint()
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED")

    with storage.formal_processing:
        check_cancelled()
        if fingerprint(source_stat(publication.path)) != publication.revision:
            raise StorageError("SOURCE_CHANGED")
        provenance = dict(publication.provenance or {})
        provenance.setdefault("output_sha256", file_hash(publication.path, checkpoint))
        provenance.setdefault("size_bytes", source_stat(publication.path).st_size)
        return storage.library.collect_node_result(
            publication.path, result_id=result.id, expected_fingerprint=publication.revision,
            checkpoint=check_cancelled, provenance=provenance,
        )
