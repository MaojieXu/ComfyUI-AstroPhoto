"""Track adapter-owned files only for the duration of their private workspace."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

from ..core.resource_lifecycle import RuntimeResourceToken, open_resource_allocation, register_runtime_resource

__all__ = ["open_exchange_workspace", "open_resource_allocation", "record_exchange_file"]

_exchange_files_by_path: ContextVar[dict[Path, RuntimeResourceToken] | None] = ContextVar("exchange_files", default=None)


@contextmanager
def open_exchange_workspace(parent_directory_path: Path) -> Iterator[Path]:
    """Finish file observations only after the temporary directory owner exits.

    Args:
        parent_directory_path: Node stage on the assigned cache volume.
    """
    exchange_files_by_path: dict[Path, RuntimeResourceToken] = {}
    workspace_reset_token = _exchange_files_by_path.set(exchange_files_by_path)
    try:
        with TemporaryDirectory(prefix="exchange-", dir=parent_directory_path) as exchange_directory_name:
            yield Path(exchange_directory_name)
    finally:
        _exchange_files_by_path.reset(workspace_reset_token)
        for exchange_file_path, exchange_file_token in exchange_files_by_path.items():
            try:
                exchange_file_path.lstat()
            except FileNotFoundError:
                exchange_file_token.record_resource_change("delete")
                continue
            except OSError:
                pass
            exchange_file_token.record_resource_change("cleanup_failed")


def record_exchange_file(exchange_file_path: Path, exchange_file_bytes: int) -> None:
    """Register a completed temporary write, excluding directly borrowed inputs.

    Args:
        exchange_file_path: Private path kept only by the workspace owner.
        exchange_file_bytes: Confirmed file length.
    """
    exchange_files_by_path = _exchange_files_by_path.get()
    if exchange_files_by_path is not None:
        exchange_file_token = register_runtime_resource("temporary_file", exchange_file_bytes)
        exchange_files_by_path[exchange_file_path] = exchange_file_token
        exchange_file_token.record_resource_change("write_complete")
