"""Pass only approved process capabilities into file-backed software adapters."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol


class ManagedProcessSession(Protocol):
    """Control just one verified process tree, without exporting operating-system handles."""

    managed_process_id: int
    process_execution_generation: int
    process_input_stream: BinaryIO | None
    process_output_stream: BinaryIO | None

    def read_exit_status(self) -> int | None:
        """Return the observed process exit status, or None while running."""
        ...

    def wait_for_exit(self, exit_timeout_seconds: float | None = None) -> int:
        """Wait for the known child and return its exit code.

        Args:
            exit_timeout_seconds: Optional maximum wait.
        """
        ...

    def stop_process_tree(self) -> None:
        """Stop the owned subtree on an explicit cancellation or after an exit timeout."""
        ...

    def close_process_session(self) -> None:
        """Release pipes and membership after the child and its descendants exit."""
        ...


@dataclass(frozen=True,slots=True)
class ManagedProcessOptions:
    """Supply trusted arguments and explicitly selected streams for a local adapter."""

    program_command_arguments: Sequence[str]
    working_directory_path: Path
    process_environment_values: Mapping[str,str]
    has_input_pipe: bool = False
    has_output_pipe: bool = False
    should_merge_errors: bool = False
    is_window_hidden: bool = True


type ManagedProcessLauncherCallback = Callable[[ManagedProcessOptions],ManagedProcessSession]
type IdleSessionProvider = Callable[[],tuple[int,Callable[[int],bool]] | None]

_PROCESS_LAUNCH_CONTEXT: ContextVar[ManagedProcessLauncherCallback | None] = ContextVar("astrophoto_process_launcher",default=None)
_PROCESS_EVENT_CALLBACK: ContextVar[Callable[[dict], None] | None] = ContextVar("astrophoto_process_event", default=None)


@contextmanager
def bind_process_feedback(process_event_callback: Callable[[dict], None]) -> Iterator[None]:
    """Scope progress and warnings to the executing host node.

    Args:
        process_event_callback: Consumer of adapter progress events.
    """
    feedback_reset_token = _PROCESS_EVENT_CALLBACK.set(process_event_callback)
    try:
        yield
    finally:
        _PROCESS_EVENT_CALLBACK.reset(feedback_reset_token)


def report_process_event(process_event_record: dict) -> None:
    """Forward a processing event only while the host is observing.

    Args:
        process_event_record: Operation progress or warning.
    """
    process_event_callback = _PROCESS_EVENT_CALLBACK.get()
    if process_event_callback:
        process_event_callback(process_event_record)


@contextmanager
def bind_process_launcher(managed_process_launcher: ManagedProcessLauncherCallback) -> Iterator[None]:
    """Bind a single execution's process capability to its validation or calculation scope.

    Args:
        managed_process_launcher: Instance-owned launcher checking the current execution lease.

    Yields:
        The callback scope. No process handle or budget is stored globally.
    """
    previous_launcher_token = _PROCESS_LAUNCH_CONTEXT.set(managed_process_launcher)
    try:
        yield
    finally:
        _PROCESS_LAUNCH_CONTEXT.reset(previous_launcher_token)


def start_managed_process(managed_process_options: ManagedProcessOptions) -> ManagedProcessSession:
    """Refuse launches outside a host-approved execution.

    Args:
        managed_process_options: Trusted adapter's validated executable and options.
    """
    managed_process_launcher = _PROCESS_LAUNCH_CONTEXT.get()
    if managed_process_launcher is None:
        raise RuntimeError("Managed process launcher unavailable")
    return managed_process_launcher(managed_process_options)
