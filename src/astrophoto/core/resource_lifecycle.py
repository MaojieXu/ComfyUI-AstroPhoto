"""Bind scalar observations to a single execution without owning its buffers."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

type ResourceObserverCallback = Callable[[str, dict], int]

_borrowed_file_resources: ContextVar[tuple[tuple[Path, int], ...]] = ContextVar("borrowed_files", default=())


def resolve_borrowed_resource_id(source_file_path: Path | str | None) -> int | None:
    """Match only an existing lease in this execution without probing the filesystem.

    Args:
        source_file_path: Path used to open the mapping.
    """
    if not isinstance(source_file_path, (Path, str)):
        return None
    borrowed_file_path = Path(source_file_path)
    return next((file_resource_id for leased_file_path, file_resource_id in reversed(_borrowed_file_resources.get())
                 if leased_file_path == borrowed_file_path), None)

_execution_resource_observer: ContextVar[ResourceObserverCallback | None] = ContextVar("resource_observer", default=None)


@contextmanager
def bind_resource_observer(resource_observer_callback: ResourceObserverCallback) -> Iterator[None]:
    """Route observations only for this context.

    Args:
        resource_observer_callback: Execution-bound event recipient.
    """
    observer_reset_token = _execution_resource_observer.set(resource_observer_callback)
    try:
        yield
    finally:
        _execution_resource_observer.reset(observer_reset_token)


@dataclass(frozen=True, slots=True)
class RuntimeResourceToken:
    """Keep only a scalar identity and its originating observer."""

    runtime_resource_id: int
    resource_observer_callback: ResourceObserverCallback | None

    def record_resource_change(self, lifecycle_action_name: str, **runtime_resource_attributes: object) -> int:
        """Send a transition to the originating runtime.

        Args:
            lifecycle_action_name: Controlled lifecycle action.
            runtime_resource_attributes: Scalar changes for this resource.
        """
        if not self.resource_observer_callback or not self.runtime_resource_id:
            return 0
        return self.resource_observer_callback(lifecycle_action_name, {"resource_id": self.runtime_resource_id, **runtime_resource_attributes})

    @contextmanager
    def open_resource_borrow(self, source_file_path: Path | None = None) -> Iterator[None]:
        """Record an independent read, including exceptional exits.

        Args:
            source_file_path: Known file in this lease, never sent to diagnostics.
        """
        current_borrower_callback = _execution_resource_observer.get() or self.resource_observer_callback
        resource_borrow_id = current_borrower_callback("acquire", {"resource_id": self.runtime_resource_id}) if current_borrower_callback and self.runtime_resource_id else 0
        file_reset_token = None
        if source_file_path is not None and resource_borrow_id:
            file_reset_token = _borrowed_file_resources.set((*_borrowed_file_resources.get(), (source_file_path, self.runtime_resource_id)))
        try:
            yield
        finally:
            if file_reset_token is not None:
                _borrowed_file_resources.reset(file_reset_token)
            if resource_borrow_id and current_borrower_callback:
                current_borrower_callback("return", {"resource_id": self.runtime_resource_id, "borrow_id": resource_borrow_id})


_pending_image_transfers: ContextVar[list[RuntimeResourceToken] | None] = ContextVar("image_transfers", default=None)


@contextmanager
def open_image_handoff() -> Iterator[Callable[[], None]]:
    """Give the host a completion callback and release unaccepted image batches on failure."""
    pending_image_tokens: list[RuntimeResourceToken] = []
    transfer_reset_token = _pending_image_transfers.set(pending_image_tokens)

    def complete_image_handoff() -> None:
        """Mark the transfer only after the native tensor has been created."""
        while pending_image_tokens:
            pending_image_tokens.pop().record_resource_change("handoff")

    try:
        yield complete_image_handoff
    finally:
        _pending_image_transfers.reset(transfer_reset_token)
        for pending_image_token in pending_image_tokens:
            pending_image_token.record_resource_change("release")


def register_image_batch(image_batch_bytes: int) -> None:
    """Associate a newly allocated host output with the current transfer.

    Args:
        image_batch_bytes: Size of the independent batch allocation.
    """
    pending_image_tokens = _pending_image_transfers.get()
    if pending_image_tokens is not None:
        pending_image_tokens.append(register_runtime_resource("memory", image_batch_bytes))


def register_runtime_resource(runtime_resource_kind: str, resource_size_bytes: int | None, **runtime_resource_attributes: object) -> RuntimeResourceToken:
    """Report an allocation without retaining the actual object.

    Args:
        runtime_resource_kind: Controlled category.
        resource_size_bytes: Logical size or an unavailable measurement.
        runtime_resource_attributes: Scalar parent or process identity.
    """
    resource_observer_callback = _execution_resource_observer.get()
    runtime_resource_id = resource_observer_callback("create", dict(resource_kind=runtime_resource_kind, allocated_bytes=resource_size_bytes,
                                                   **runtime_resource_attributes)) if resource_observer_callback else 0
    return RuntimeResourceToken(runtime_resource_id, resource_observer_callback)


@contextmanager
def open_resource_allocation(runtime_resource_kind: str, resource_size_bytes: int, **runtime_resource_attributes: object) -> Iterator[RuntimeResourceToken]:
    """Observe a buffer for its owner's actual scope.

    Args:
        runtime_resource_kind: Buffer or temporary file category.
        resource_size_bytes: Logical size.
        runtime_resource_attributes: Parent or process identity.
    """
    runtime_registration_record = register_runtime_resource(runtime_resource_kind, resource_size_bytes, **runtime_resource_attributes)
    try:
        yield runtime_registration_record
    finally:
        runtime_registration_record.record_resource_change("release")
