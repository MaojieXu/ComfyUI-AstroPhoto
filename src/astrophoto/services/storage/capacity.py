"""Account for concurrent writes against actual volume free space within a library."""

import errno
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError


def is_volume_full(storage_write_error: BaseException) -> bool:
    """Distinguish disk exhaustion from other recoverable and permanent I/O failures.

    Args:
        storage_write_error: Local or worker-side failure to classify.
    """
    return (
        isinstance(storage_write_error, OSError)
        and (storage_write_error.errno == errno.ENOSPC or getattr(storage_write_error, "winerror", None) in (39, 112))
    ) or (
        isinstance(storage_write_error, AstroPhotoError)
        and storage_write_error.application_error_code == ApplicationErrorCode.INSUFFICIENT_DISK_SPACE
    )


@dataclass(slots=True)
class _VolumeCapacityState:
    """Separate observed physical space from approved, unfinished writes."""

    volume_free_bytes: int
    volume_reserved_bytes: int
    pending_write_bytes: int = 0

    @property
    def available_write_bytes(self) -> int:
        """Report remaining working capacity, never a negative recommendation."""
        return max(0, self.volume_free_bytes - self.volume_reserved_bytes - self.pending_write_bytes)


class VolumeCapacityManager:
    """Coordinate all users of a volume without holding database sessions while waiting."""

    def __init__(self, minimum_free_bytes: int) -> None:
        """Initialize the ledger with the installation's disk safety floor.

        Args:
            minimum_free_bytes: Operator minimum, shared with any user reserve.
        """
        self.minimum_free_bytes = minimum_free_bytes
        self._volume_capacity_condition = threading.Condition()
        self._volume_states_by_id: dict[int, _VolumeCapacityState] = {}

    def update_volume_capacity(self, storage_volume_id: int, volume_free_bytes: int, volume_reserved_bytes: int) -> int:
        """Reconcile a physical measurement while retaining the unspent part of each grant.

        Args:
            storage_volume_id: Shared disk identifier.
            volume_free_bytes: Live free space from the OS.
            volume_reserved_bytes: Fixed reserve configured for the whole disk.
        """
        with self._volume_capacity_condition:
            volume_capacity_state = self._volume_states_by_id.setdefault(storage_volume_id, _VolumeCapacityState(0,0))
            volume_capacity_state.volume_free_bytes = volume_free_bytes
            volume_capacity_state.volume_reserved_bytes = max(volume_reserved_bytes, self.minimum_free_bytes)
            self._volume_capacity_condition.notify_all()
            return volume_capacity_state.available_write_bytes

    def read_available_capacity(self, storage_volume_id: int) -> int:
        """Read one shared recommendation without adding capacity across directories.

        Args:
            storage_volume_id: Volume already measured at admission or batch start.
        """
        with self._volume_capacity_condition:
            return self._volume_states_by_id[storage_volume_id].available_write_bytes

    @contextmanager
    def acquire_volume_capacity(
        self, storage_volume_id: int, requested_write_bytes: int, *,
        cancellation_check_callback: Callable[[], None] | None = None,
    ) -> Iterator[Callable[[int], None]]:
        """Grant bytes until consumed or released, allowing cancellable contention waits.

        Args:
            storage_volume_id: Shared physical volume.
            requested_write_bytes: Known output size or measured encoded buffers.
            cancellation_check_callback: Raise when an interruptible file operation is cancelled.

        Yields:
            Callback recording completed writes already charged to physical space.
        """
        if requested_write_bytes < 0:
            raise ValueError("Negative storage reservation")
        with self._volume_capacity_condition:
            volume_capacity_state = self._volume_states_by_id[storage_volume_id]
            while requested_write_bytes > volume_capacity_state.available_write_bytes:
                if (not cancellation_check_callback or not volume_capacity_state.pending_write_bytes
                    or requested_write_bytes > volume_capacity_state.volume_free_bytes - volume_capacity_state.volume_reserved_bytes):
                    raise OSError(errno.ENOSPC, "Volume reserve reached")
                cancellation_check_callback()
                self._volume_capacity_condition.wait(timeout=0.25)
            volume_capacity_state.pending_write_bytes += requested_write_bytes
        remaining_write_bytes = requested_write_bytes

        def record_completed_write(written_byte_count: int) -> None:
            """Transfer materialized bytes from the reservation into observed disk usage.

            Args:
                written_byte_count: New bytes acknowledged since the preceding report.
            """
            nonlocal remaining_write_bytes
            with self._volume_capacity_condition:
                if not 0 <= written_byte_count <= remaining_write_bytes:
                    raise ValueError("Invalid reservation receipt")
                remaining_write_bytes -= written_byte_count
                volume_capacity_state.pending_write_bytes -= written_byte_count
                volume_capacity_state.volume_free_bytes -= written_byte_count
                self._volume_capacity_condition.notify_all()

        try:
            yield record_completed_write
        finally:
            with self._volume_capacity_condition:
                volume_capacity_state.pending_write_bytes -= remaining_write_bytes
                self._volume_capacity_condition.notify_all()
