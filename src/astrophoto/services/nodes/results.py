"""Session-only node outputs. Hold the lock for bookkeeping, never for computation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from shutil import disk_usage
from threading import Condition, Event
from typing import TYPE_CHECKING, Literal

from ...core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS, RuntimeCacheSettings, RuntimePreviewLimits
from ...core.filesystem.paths import resolve_checked_path
from ...core.logging import write_fallback_message
from ...core.resource_budget import ExecutionResourceRequest
from ...core.resource_lifecycle import RuntimeResourceToken, register_runtime_resource
from ...nodes import NodeRegistrationRecord
from ...nodes.context import RegionStatisticsRecord
from ...nodes.registration import ExternalProgramDefinition
from ...storage.matrices import ZARR_IMAGE_SUFFIX
from ...storage.media import MediaFileIdentity
from ...storage.media.reading import read_authorized_source_identity
from ...storage.nodes.cache import remove_cache_tree
from ...storage.nodes.matrices import NODE_IMAGE_SUFFIX
from ...storage.nodes.results import NodeResultStageStore, NodeWorkingFileStore
from ..resources.manager import RuntimeResourceManager
from .placement import CacheLocationManager
from .preview.frames import (
    PreparedWorkingImageRecord,
    PublishedMatrixFrameRecord,
    convert_fits_working_file,
    inspect_preview_input,
)

if TYPE_CHECKING:
    from ..software import SoftwareProgramSnapshot


def _has_published_output(result_filesystem_path: Path) -> bool:
    """Check the expected result kind without decoding it.

    Args:
        result_filesystem_path: Checked path in a published cache version.
    """
    if result_filesystem_path.suffix == ZARR_IMAGE_SUFFIX:
        return result_filesystem_path.is_dir()
    return result_filesystem_path.is_file()


type NodePublicationKind = Literal["output", "preview"]


class NodeCacheCapacityError(OSError):
    """Report insufficient capacity for a node cache publication."""

    def __init__(self,capacity_failure_kind:Literal["disk_full","cache_limit"],required_byte_count:int,available_byte_count:int)->None:
        """Separate the cache quota from disk headroom.

        Args:
            capacity_failure_kind: Source of the failed admission.
            required_byte_count: Requested working size.
            available_byte_count: Capacity after reserves and prior grants.
        """
        self.capacity_failure_kind=capacity_failure_kind
        self.required_byte_count=required_byte_count
        self.available_byte_count=max(0,available_byte_count)
        capacity_error_label="cache limit" if capacity_failure_kind=="cache_limit" else "disk space"
        super().__init__(f"Insufficient {capacity_error_label}: need {required_byte_count} bytes, available {self.available_byte_count} bytes")


@dataclass(frozen=True, slots=True)
class PublishedNodeReference:
    """Session-scoped reference to one published result port."""

    target_canvas_identifier: int
    canvas_node_identifier: str
    result_publication_generation: int
    output_port_identifier: str


@dataclass(frozen=True, slots=True)
class ImageParameterTrialRecord:
    """Bind a parameter trial to the exact published source and controls."""

    node_entry_registration: NodeRegistrationRecord
    source_node_reference: PublishedNodeReference
    selected_parameter_values: dict[str, float | int | bool]
    source_program_snapshot: SoftwareProgramSnapshot | None = None
    frame_input_references: tuple[tuple[str, PublishedNodeReference], ...] = ()

    @property
    def input_references_by_port(self) -> dict[str, PublishedNodeReference]:
        """Expose ordered frame bindings or the native IMAGE input."""
        return dict(self.frame_input_references) or {"image": self.source_node_reference}


@dataclass(frozen=True, slots=True)
class AuthorizedSourceFile:
    """Authorized source path and the file identity verified when leased."""

    source_filesystem_path: Path
    tracked_file_identity: MediaFileIdentity
    is_managed_source: bool = False

    def read_verified_source_path(self) -> Path:
        """Recheck the source identity and return its resolved filesystem path."""
        verified_source_path = resolve_checked_path(self.source_filesystem_path)
        if (
            read_authorized_source_identity(verified_source_path, is_single_link_required=self.is_managed_source)
            != self.tracked_file_identity
        ):
            raise ValueError("Node source changed. Refresh the source.")
        return verified_source_path


@dataclass(frozen=True, slots=True)
class PublishedResultMetadata:
    """Display and geometry metadata for one published result port."""

    original_pixel_dimensions: tuple[int, int] | None = None
    display_value_bounds: tuple[float, float] | None = None
    output_placement_rect: tuple[int, int, int, int] | None = None
    member_frame_count: int = 1
    display_file_name: str | None = None
    source_origin_reference_or_path: Path | PublishedNodeReference | None = None
    is_unscaled_source: bool = False
    measured_region_reports: tuple[RegionStatisticsRecord, ...] = ()
    sampling_pixel_dimensions: tuple[int, int] | None = None
    frame_trial_record: ImageParameterTrialRecord | None = None
    image_channel_count: int = 3
    sample_width_bytes: int = 4


@dataclass
class NodeExecutionSession:
    """Stage store and cancellation state for one node publication attempt."""

    staged_result_store: NodeResultStageStore
    target_canvas_identifier: int
    canvas_node_identifier: str
    result_publication_generation: int
    node_cancellation_event: Event
    result_metadata_by_port: dict[str, PublishedResultMetadata] = field(default_factory=dict)

    def create_node_reference(self, output_port_identifier: str) -> PublishedNodeReference:
        """Create a reference to this session's eventual publication for one port."""
        return PublishedNodeReference(
            self.target_canvas_identifier,
            self.canvas_node_identifier,
            self.result_publication_generation,
            output_port_identifier,
        )


@dataclass
class CachedResultVersionRecord:
    """Owned files, metadata, and leases for one published result generation."""

    result_publication_generation: int
    published_file_keys_by_port: dict[str, str]
    stored_output_bytes: int
    cache_input_key: object
    result_metadata_by_port: dict[str, PublishedResultMetadata]
    active_reader_count: int = 0
    published_native_tensor: object | None = field(default=None, repr=False, compare=False)
    disk_resources_by_port: dict[str, RuntimeResourceToken] = field(default_factory=dict, repr=False)
    source_references_by_port: dict[str, AuthorizedSourceFile | PublishedNodeReference] = field(default_factory=dict)
    converted_files_by_port: dict[str, ConvertedWorkingFileRecord] = field(default_factory=dict, repr=False)

    @property
    def converted_working_bytes(self) -> int:
        """Return total bytes held by converted working files for this version."""
        return sum(converted_working_record.converted_output_bytes for converted_working_record in self.converted_files_by_port.values())

    def get_port_metadata(self, output_port_identifier: str) -> PublishedResultMetadata:
        """Read optional display metadata, creating defaults only for ports without it."""
        return self.result_metadata_by_port.get(output_port_identifier) or PublishedResultMetadata()


@dataclass
class ConvertedWorkingFileRecord:
    """Accounting and reader state for one converted working file."""

    converted_output_bytes: int
    active_reader_count: int = 0
    is_stale_working_file: bool = False


@dataclass(frozen=True, slots=True)
class _FileReferenceRecord:
    """One resolved port in a file chain, before reader counts are incremented."""

    node_cache_state: CanvasNodeCacheState
    result_publication_kind: NodePublicationKind
    cached_version_record: CachedResultVersionRecord
    node_result_reference: PublishedNodeReference

    @property
    def published_port_metadata(self) -> PublishedResultMetadata:
        """Read metadata for this exact generation and port."""
        return self.cached_version_record.get_port_metadata(self.node_result_reference.output_port_identifier)


@dataclass(frozen=True)
class PinnedSourceLeaseRecord:
    """Expose the requested publication's metadata and the leaf that owns the working file."""

    source_filesystem_path: Path
    requested_publication_kind: NodePublicationKind
    published_result_metadata: PublishedResultMetadata
    leaf_cache_entry: _FileReferenceRecord
    leaf_source_file: AuthorizedSourceFile | None


@dataclass
class CanvasNodeCacheState:
    """Cache directory, current generations, and writer state for one canvas node."""

    node_cache_directory_path: Path
    registered_node_type: str
    storage_location_id: int = 1
    is_location_bound: bool = False
    current_versions_by_kind: dict[NodePublicationKind, CachedResultVersionRecord] = field(default_factory=dict)
    input_fingerprints_by_kind: dict[NodePublicationKind, tuple[object, int]] = field(default_factory=dict)
    active_writer_kinds: set[NodePublicationKind] = field(default_factory=set)
    active_user_count: int = 0
    is_retiring_node: bool = False
    node_cancellation_event: Event = field(default_factory=Event)

    def resolve_version_directory(
        self, result_publication_kind: NodePublicationKind, cached_version_record: CachedResultVersionRecord
    ) -> Path:
        """Return the owned directory for one result kind and generation."""
        return self.node_cache_directory_path / result_publication_kind / str(cached_version_record.result_publication_generation)

    def has_all_output_files(self, result_publication_kind: NodePublicationKind, cached_version_record: CachedResultVersionRecord) -> bool:
        """Check each registered file on disk when considering a cache hit.

        Args:
            result_publication_kind: Directory containing the publication.
            cached_version_record: Generation whose output paths must still resolve to files.
        """
        version_directory_path = self.resolve_version_directory(result_publication_kind, cached_version_record)
        return all(
            _has_published_output(resolve_checked_path(version_directory_path / relative_output_key))
            for relative_output_key in cached_version_record.published_file_keys_by_port.values()
        )

    @property
    def node_working_file_store(self) -> NodeWorkingFileStore:
        """Return the storage helper bound to this node's cache directory."""
        return NodeWorkingFileStore(self.node_cache_directory_path)


class NodeResultStore:
    """Own bounded node outputs, working conversions, and result leases in memory."""

    def __init__(
        self, runtime_cache_settings: RuntimeCacheSettings, preview_runtime_limits: RuntimePreviewLimits = RUNTIME_DEFAULT_PREVIEW_LIMITS
    ) -> None:
        """Create an empty result store using the configured cache limits.

        Args:
            runtime_cache_settings: Cache byte limit and minimum free-space settings.
            preview_runtime_limits: Node preview cache and resize limits.
        """
        from .preview.frames import PreviewDisplayCache

        self.preview_display_cache = PreviewDisplayCache(preview_runtime_limits)
        self.resize_worker_count = preview_runtime_limits.resize_worker_count
        self.runtime_cache_settings = runtime_cache_settings
        self.state_condition_lock = Condition()
        # Fingerprints, result generations and conversion stages share one sequence for the session.
        self._cache_sequence_counter = count(1)
        self.node_states_by_identifier: dict[tuple[int, str], CanvasNodeCacheState] = {}
        self.used_cache_bytes = 0
        self._reserved_cache_bytes = 0
        self.runtime_resource_manager: RuntimeResourceManager | None = None
        self.cache_location_manager: CacheLocationManager | None = None

    @contextmanager
    def open_node_computation(
        self, target_canvas_identifier: int,canvas_node_identifier: str, requested_growth_bytes: int, *,
        is_preview_execution: bool, execution_interrupt_callback: Callable[[],None] | None=None,
        external_program_definition: ExternalProgramDefinition | None=None, requested_cpu_slots: int = 1,
    ) -> Iterator[Callable[[], None] | None]:
        """Share instance admission between cache materialization, execution and parameter trials.

        Args:
            target_canvas_identifier: Canvas instance, independent of its label.
            canvas_node_identifier: Node that can cancel the waiting work.
            requested_growth_bytes: Concurrent working buffers, excluding mapped files at rest.
            is_preview_execution: Select the foreground preview class.
            execution_interrupt_callback: Host cancellation or stale generation check.
            external_program_definition: Optional software launch and ownership declaration.
            requested_cpu_slots: Host worker parallelism for this calculation.

        Yields:
            Checkpoint shared with any subsequent frame or display admission.
        """
        runtime_resource_manager=self.runtime_resource_manager
        if runtime_resource_manager is None:
            yield execution_interrupt_callback
            return
        def check_node_cancellation() -> None:
            """Reject retired nodes without holding the cache lock during a budget wait."""
            if execution_interrupt_callback:
                execution_interrupt_callback()
            with self.state_condition_lock:
                if self._get_node_state(target_canvas_identifier,canvas_node_identifier).node_cancellation_event.is_set():
                    raise InterruptedError("Node retired")

        process_execution_generation=None
        process_startup_bytes=0
        if external_program_definition:
            session_idle_provider=external_program_definition.idle_session_provider
            current_session_snapshot=session_idle_provider() if session_idle_provider else None
            if current_session_snapshot:
                process_execution_generation=current_session_snapshot[0]
            else:
                process_startup_bytes=external_program_definition.startup_memory_bytes
        with runtime_resource_manager.open_execution_scope(ExecutionResourceRequest(
            f"node:{target_canvas_identifier}:{canvas_node_identifier}","preview" if is_preview_execution else "node",
            requested_growth_bytes+process_startup_bytes,requested_cpu_slots=requested_cpu_slots,
            replacement_startup_bytes=external_program_definition.startup_memory_bytes if process_execution_generation is not None else 0,
            is_process_required=bool(external_program_definition and external_program_definition.startup_memory_bytes),
        ),check_node_cancellation,process_execution_generation=process_execution_generation):
            yield check_node_cancellation

    def _record_cache_usage(self,node_cache_state: CanvasNodeCacheState,usage_delta_bytes: int) -> None:
        """Charge one successful publication or confirmed removal to its location.

        Args:
            node_cache_state: Holder of the stable disk assignment.
            usage_delta_bytes: Positive bytes added or negative bytes released.
        """
        self.used_cache_bytes += usage_delta_bytes
        if self.cache_location_manager:
            used_bytes_by_location = self.cache_location_manager.used_bytes_by_location
            storage_location_id = node_cache_state.storage_location_id
            used_bytes_by_location[storage_location_id] = used_bytes_by_location.get(storage_location_id,0)+usage_delta_bytes

    def attach_node_cache(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        node_cache_directory_path: Path,
        registered_node_type: str,
    ) -> None:
        """Attach or refresh the cache directory for one canvas node.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            node_cache_directory_path: Owned directory for published files.
            registered_node_type: Registered node type expected at this identifier.
        """
        canvas_node_key = (target_canvas_identifier, canvas_node_identifier)
        node_cache_state = self.node_states_by_identifier.get(canvas_node_key)
        if node_cache_state is None:
            self.node_states_by_identifier[canvas_node_key] = CanvasNodeCacheState(node_cache_directory_path, registered_node_type)
        else:
            node_cache_state.node_cache_directory_path = node_cache_directory_path

    def update_canvas_nodes(
        self,
        target_canvas_identifier: int,
        active_node_types_by_identifier: dict[str, str],
        moving_node_identifiers: set[str],
    ) -> set[str]:
        """Drain moving nodes and retire removed or replaced nodes before directory changes.

        Args:
            target_canvas_identifier: Canvas identifier being reconciled.
            active_node_types_by_identifier: Expected registered types at destination identifiers.
            moving_node_identifiers: Node identifiers whose directories are moving.

        Returns:
            Retained identifiers whose type changed and whose old directory must be discarded.
        """
        waiting_node_states = []
        retired_node_states = []
        replaced_node_identifiers: set[str] = set()
        for canvas_node_key, node_cache_state in list(self.node_states_by_identifier.items()):
            canvas_scope_id, canvas_node_identifier = canvas_node_key
            if canvas_scope_id != target_canvas_identifier:
                continue
            target_node_type = active_node_types_by_identifier.get(canvas_node_identifier)
            should_retire_node = target_node_type != node_cache_state.registered_node_type
            if not should_retire_node and canvas_node_identifier not in moving_node_identifiers:
                continue
            node_cache_state.is_retiring_node = True
            waiting_node_states.append(node_cache_state)
            if should_retire_node:
                if target_node_type is not None:
                    replaced_node_identifiers.add(canvas_node_identifier)
                node_cache_state.node_cancellation_event.set()
                del self.node_states_by_identifier[canvas_node_key]
                retired_node_states.append(node_cache_state)
        self.state_condition_lock.wait_for(
            lambda: all(not waiting_node_state.active_user_count for waiting_node_state in waiting_node_states)
        )
        for node_cache_state in retired_node_states:
            for cached_version_record in node_cache_state.current_versions_by_kind.values():
                self.preview_display_cache.remove_generation_pixels(cached_version_record.result_publication_generation)
            self._record_cache_usage(node_cache_state, -sum(
                cached_version_record.stored_output_bytes + cached_version_record.converted_working_bytes
                for cached_version_record in node_cache_state.current_versions_by_kind.values()
            ))
        for node_cache_state in waiting_node_states:
            node_cache_state.is_retiring_node = False
        return replaced_node_identifiers

    def _get_node_state(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        expected_node_type: str | None = None,
    ) -> CanvasNodeCacheState:
        """Resolve an active cache node and optionally verify its registered type.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            expected_node_type: Optional registered type required by the caller.

        Returns:
            Active cache state for the node.
        """
        node_cache_state = self.node_states_by_identifier.get((target_canvas_identifier, canvas_node_identifier))
        if not node_cache_state or node_cache_state.is_retiring_node:
            raise RuntimeError("Cache node is unavailable")
        if expected_node_type is not None and node_cache_state.registered_node_type != expected_node_type:
            raise RuntimeError("Cache node type changed")
        return node_cache_state

    def _drop_version_record(
        self,
        node_cache_state: CanvasNodeCacheState,
        result_publication_kind: NodePublicationKind,
        cached_version_record: CachedResultVersionRecord,
    ) -> None:
        """Remove files and accounting for one retired result version.

        Args:
            node_cache_state: Cache node state that owns the version.
            result_publication_kind: Output or preview publication kind.
            cached_version_record: Retired version record to release.
        """
        try:
            if cached_version_record.published_file_keys_by_port:
                remove_cache_tree(
                    node_cache_state.node_cache_directory_path,
                    node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record),
                )
        except (OSError, ValueError) as retirement_operation_error:
            for disk_resource_registration in cached_version_record.disk_resources_by_port.values():
                disk_resource_registration.record_resource_change("cleanup_failed")
            write_fallback_message(f"stage=retire_result exception={type(retirement_operation_error).__name__}")
        else:
            for disk_resource_registration in cached_version_record.disk_resources_by_port.values():
                disk_resource_registration.record_resource_change("delete")
            self._record_cache_usage(node_cache_state,-cached_version_record.stored_output_bytes)
        self.preview_display_cache.remove_generation_pixels(cached_version_record.result_publication_generation)
        if node_cache_state.current_versions_by_kind.get(result_publication_kind) is cached_version_record:
            del node_cache_state.current_versions_by_kind[result_publication_kind]
            node_cache_state.input_fingerprints_by_kind.pop(result_publication_kind, None)
        self._mark_working_files_stale(node_cache_state, cached_version_record)

    def _release_replaced_version(
        self,
        node_cache_state: CanvasNodeCacheState,
        result_publication_kind: NodePublicationKind,
        previous_version_record: CachedResultVersionRecord,
    ) -> None:
        """Invalidate conversions now and keep the replaced files until all readers leave.

        Args:
            node_cache_state: Node holding the new publication.
            result_publication_kind: Kind shared by the old and new versions.
            previous_version_record: Version no longer available to new readers.
        """
        self._mark_working_files_stale(node_cache_state, previous_version_record)
        if not previous_version_record.active_reader_count:
            self._drop_version_record(node_cache_state, result_publication_kind, previous_version_record)

    def _mark_working_files_stale(
        self,
        node_cache_state: CanvasNodeCacheState,
        cached_version_record: CachedResultVersionRecord,
    ) -> None:
        """Mark working files stale and remove those with no active readers.

        Args:
            node_cache_state: Cache node state that owns the version.
            cached_version_record: Version whose converted files are invalidated.
        """
        for output_port_identifier, converted_working_record in list(cached_version_record.converted_files_by_port.items()):
            converted_working_record.is_stale_working_file = True
            self._remove_working_file(node_cache_state, cached_version_record, output_port_identifier, converted_working_record)

    def _remove_working_file(
        self,
        node_cache_state: CanvasNodeCacheState,
        cached_version_record: CachedResultVersionRecord,
        output_port_identifier: str,
        converted_working_record: ConvertedWorkingFileRecord,
    ) -> None:
        """Delete one idle converted working file and release its accounting.

        Args:
            node_cache_state: Cache node state that owns the conversion.
            cached_version_record: Version that owns the converted file.
            output_port_identifier: Port name identifying the working file.
            converted_working_record: Expected working-file record to remove.
        """
        if cached_version_record.converted_files_by_port.get(output_port_identifier) is not converted_working_record:
            return
        if converted_working_record.active_reader_count:
            return
        try:
            node_cache_state.node_working_file_store.remove_working_file(
                cached_version_record.result_publication_generation, output_port_identifier
            )
        except (OSError, ValueError) as working_removal_error:
            write_fallback_message(f"stage=retire_working exception={type(working_removal_error).__name__}")
            return
        if cached_version_record.converted_files_by_port.get(output_port_identifier) is converted_working_record:
            del cached_version_record.converted_files_by_port[output_port_identifier]
        self._record_cache_usage(node_cache_state,-converted_working_record.converted_output_bytes)

    def _ensure_cache_capacity(
        self, node_cache_state: CanvasNodeCacheState, required_byte_count: int, *, has_staged_output: bool = False
    ) -> None:
        """Fail before eviction or replacement, reporting distinct disk and cache shortfalls.

        Args:
            node_cache_state: Bound cache node.
            required_byte_count: New stage or measured result size.
            has_staged_output: The new bytes are already reflected in disk usage.
        """
        free_disk_bytes = disk_usage(node_cache_state.node_cache_directory_path).free
        available_disk_bytes = free_disk_bytes - self.runtime_cache_settings.minimum_free_bytes
        cache_location_manager = self.cache_location_manager
        storage_location_id = node_cache_state.storage_location_id
        capacity_limits_bytes = []
        if self.runtime_cache_settings.cache_limit_bytes:
            capacity_limits_bytes.append(self.runtime_cache_settings.cache_limit_bytes-self.used_cache_bytes-self._reserved_cache_bytes)
        if cache_location_manager and cache_location_manager.storage_management_service:
            storage_location_entry = cache_location_manager.storage_management_service.read_location_settings(storage_location_id)
            if storage_location_entry.location_cache_limit_bytes:
                capacity_limits_bytes.append(storage_location_entry.location_cache_limit_bytes-cache_location_manager.read_allocated_bytes(storage_location_id))
            available_disk_bytes = cache_location_manager.storage_management_service.volume_capacity_manager.update_volume_capacity(
                storage_location_entry.storage_volume_id, free_disk_bytes, storage_location_entry.volume_reserved_bytes
            )
        elif not has_staged_output:
            available_disk_bytes -= self._reserved_cache_bytes
        remaining_cache_bytes = min(capacity_limits_bytes, default=None)
        if remaining_cache_bytes is not None and remaining_cache_bytes < required_byte_count:
            raise NodeCacheCapacityError("cache_limit", required_byte_count, remaining_cache_bytes)
        if has_staged_output:
            available_disk_bytes += required_byte_count
        if available_disk_bytes < required_byte_count:
            raise NodeCacheCapacityError("disk_full",required_byte_count,available_disk_bytes)

    def calculate_input_fingerprint(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        result_publication_kind: NodePublicationKind,
        cache_input_key: object,
        *,
        registered_node_type: str,
    ) -> int:
        """Return a stable fingerprint for an exact cached input and node type.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            result_publication_kind: Output or preview publication kind.
            cache_input_key: Complete input identity to fingerprint.
            registered_node_type: Expected registered node type.

        Returns:
            Monotonic fingerprint index for the current input identity.
        """
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            # A trial can have returned a formal reference. Invalidate it if that file disappeared.
            candidate_publication_kinds: tuple[NodePublicationKind, ...] = (
                ("output", "preview") if result_publication_kind == "preview" else ("output",)
            )
            for candidate_publication_kind in candidate_publication_kinds:
                cached_version_record = node_cache_state.current_versions_by_kind.get(candidate_publication_kind)
                if cached_version_record and not node_cache_state.has_all_output_files(candidate_publication_kind, cached_version_record):
                    node_cache_state.input_fingerprints_by_kind.pop(result_publication_kind, None)
                    break
            input_fingerprint_entry = node_cache_state.input_fingerprints_by_kind.get(result_publication_kind)
            if input_fingerprint_entry is None or input_fingerprint_entry[0] != cache_input_key:
                input_fingerprint_entry = node_cache_state.input_fingerprints_by_kind[result_publication_kind] = (
                    cache_input_key,
                    next(self._cache_sequence_counter),
                )
            return input_fingerprint_entry[1]

    @contextmanager
    def begin_result_stage(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        result_publication_kind: NodePublicationKind,
        cache_input_key: object,
        expected_stage_bytes: int,
        *,
        registered_node_type: str,
    ) -> Iterator[NodeExecutionSession]:
        """Stage one node publication under reservation and publish it atomically.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            result_publication_kind: Output or preview publication kind.
            cache_input_key: Complete input identity for publication reuse.
            expected_stage_bytes: Initially reserved staged output bytes.
            registered_node_type: Expected registered node type.

        Yields:
            Session holding the staged store, generation, and cancellation event.
        """
        cache_reservation_stack = ExitStack()
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            if result_publication_kind in node_cache_state.active_writer_kinds:
                raise RuntimeError("Node already running")
            if self.cache_location_manager:
                self.cache_location_manager.bind_node_directory(target_canvas_identifier,node_cache_state,expected_stage_bytes)
            self._ensure_cache_capacity(node_cache_state, expected_stage_bytes)
            result_publication_generation = next(self._cache_sequence_counter)
            staged_result_store = NodeResultStageStore(
                node_cache_state.node_cache_directory_path,
                node_cache_state.node_cache_directory_path / "temp" / str(result_publication_generation),
            )
            if self.cache_location_manager:
                self.cache_location_manager.acquire_cache_capacity(cache_reservation_stack,node_cache_state.storage_location_id,expected_stage_bytes)
            try:
                staged_result_store.stage_directory_path.mkdir(parents=True)
            except BaseException:
                cache_reservation_stack.close()
                raise
            node_cache_state.active_writer_kinds.add(result_publication_kind)
            node_cache_state.active_user_count += 1
            self._reserved_cache_bytes += expected_stage_bytes
        staged_resources_by_port: dict[str, RuntimeResourceToken] = {}
        try:
            result_execution_session = NodeExecutionSession(
                staged_result_store,
                target_canvas_identifier,
                canvas_node_identifier,
                result_publication_generation,
                node_cache_state.node_cancellation_event,
            )
            yield result_execution_session
            stored_output_bytes = staged_result_store.measure_staged_output_bytes()
            for output_port_name, output_size_bytes in staged_result_store.output_bytes_by_port.items():
                staged_resource_token = register_runtime_resource(
                    "disk", output_size_bytes, publication_generation=result_publication_generation,
                    storage_location_id=node_cache_state.storage_location_id,
                )
                staged_resource_token.record_resource_change("write_complete")
                staged_resources_by_port[output_port_name] = staged_resource_token
            with self.state_condition_lock:
                if self.node_states_by_identifier.get((target_canvas_identifier, canvas_node_identifier)) is not node_cache_state:
                    raise RuntimeError("Node removed during calculation")
                cache_reservation_stack.close()
                self._reserved_cache_bytes -= expected_stage_bytes
                expected_stage_bytes = 0
                self._ensure_cache_capacity(node_cache_state, stored_output_bytes, has_staged_output=True)
                cached_version_record = CachedResultVersionRecord(
                    result_publication_generation,
                    staged_result_store.relative_file_keys_by_port.copy(),
                    stored_output_bytes,
                    cache_input_key,
                    result_execution_session.result_metadata_by_port.copy(),
                )
                staged_result_store.publish_staged_outputs(
                    node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record)
                )
                cached_version_record.disk_resources_by_port = staged_resources_by_port
                staged_resources_by_port = {}
                for disk_resource_token in cached_version_record.disk_resources_by_port.values():
                    disk_resource_token.record_resource_change("publish")
                previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                node_cache_state.current_versions_by_kind[result_publication_kind] = cached_version_record
                if result_publication_kind == "output":
                    node_cache_state.input_fingerprints_by_kind.pop("preview", None)
                self._record_cache_usage(node_cache_state,stored_output_bytes)
                if previous_version_record:
                    self._release_replaced_version(node_cache_state, result_publication_kind, previous_version_record)
        finally:
            with self.state_condition_lock:
                cache_reservation_stack.close()
                self._reserved_cache_bytes -= expected_stage_bytes
                node_cache_state.active_writer_kinds.remove(result_publication_kind)
                try:
                    staged_result_store.remove_staged_outputs()
                except (ValueError, OSError) as stage_cleanup_error:
                    for staged_resource_token in staged_resources_by_port.values():
                        staged_resource_token.record_resource_change("cleanup_failed")
                    write_fallback_message(f"stage=clean_work exception={type(stage_cleanup_error).__name__}")
                else:
                    for staged_resource_token in staged_resources_by_port.values():
                        staged_resource_token.record_resource_change("delete")
                self._release_node_user(node_cache_state)

    @contextmanager
    def open_native_image_writer(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        result_publication_kind: NodePublicationKind,
        registered_node_type: str,
    ) -> Iterator[tuple[Event, Callable[..., PublishedNodeReference]]]:
        """Open a writer lease for one published native IMAGE tensor.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            result_publication_kind: Output or preview publication kind.
            registered_node_type: Expected registered node type.

        Yields:
            Cancellation event and callback publishing the native tensor reference.
        """
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            if result_publication_kind in node_cache_state.active_writer_kinds:
                raise RuntimeError("Node already running")
            node_cache_state.active_writer_kinds.add(result_publication_kind)
            node_cache_state.active_user_count += 1

        def publish_native_image(
            output_port_identifier: str,
            source_pixel_tensor: object,
            published_result_metadata: PublishedResultMetadata,
            parent_result_reference: PublishedNodeReference | None,
            *,
            image_trial_record: ImageParameterTrialRecord | None = None,
        ) -> PublishedNodeReference:
            """Publish one native tensor generation and optionally attach its trial recipe.

            Args:
                output_port_identifier: Published output port name.
                source_pixel_tensor: Native CPU tensor owned by the publication.
                published_result_metadata: Display metadata for the publication.
                parent_result_reference: Optional upstream result pinned by the observer.
                image_trial_record: Optional native trial recipe for preview comparison.

            Returns:
                Session-scoped reference to the newly published tensor.
            """
            with self.state_condition_lock:
                if (
                    self._get_node_state(
                        target_canvas_identifier,
                        canvas_node_identifier,
                        registered_node_type,
                    )
                    is not node_cache_state
                    or node_cache_state.node_cancellation_event.is_set()
                ):
                    raise RuntimeError("Node removed during calculation")
                if parent_result_reference:
                    self._resolve_published_record(
                        self._get_node_state(
                            target_canvas_identifier,
                            parent_result_reference.canvas_node_identifier,
                        ),
                        parent_result_reference,
                        is_formal_publication=result_publication_kind == "output",
                    )
                result_publication_generation = next(self._cache_sequence_counter)
                previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                if previous_version_record is not None and previous_version_record.published_native_tensor is not None:
                    self.preview_display_cache.remove_generation_pixels(previous_version_record.result_publication_generation)
                node_cache_state.current_versions_by_kind[result_publication_kind] = CachedResultVersionRecord(
                    result_publication_generation,
                    {},
                    0,
                    image_trial_record,
                    {output_port_identifier: published_result_metadata},
                    published_native_tensor=source_pixel_tensor,
                )
                if result_publication_kind == "output":
                    node_cache_state.input_fingerprints_by_kind.pop("preview", None)
                return PublishedNodeReference(
                    target_canvas_identifier,
                    canvas_node_identifier,
                    result_publication_generation,
                    output_port_identifier,
                )

        try:
            yield node_cache_state.node_cancellation_event, publish_native_image
        finally:
            with self.state_condition_lock:
                node_cache_state.active_writer_kinds.remove(result_publication_kind)
                self._release_node_user(node_cache_state)

    def resolve_image_trial_record(self, node_result_reference: PublishedNodeReference) -> ImageParameterTrialRecord:
        """Check both generations and return the trial recipe without acquiring a reader lease.

        Args:
            node_result_reference: Published preview reference carrying a trial recipe.

        Returns:
            Attached parameter trial record for the selected port.
        """
        with self.state_condition_lock:
            _, cached_version_record, _ = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            selected_trial_record = cached_version_record.get_port_metadata(node_result_reference.output_port_identifier).frame_trial_record
            if selected_trial_record is None and isinstance(cached_version_record.cache_input_key, ImageParameterTrialRecord):
                selected_trial_record = cached_version_record.cache_input_key
            if selected_trial_record is None:
                raise ValueError("PREVIEW_UNSUPPORTED")
            for source_frame_reference in set(selected_trial_record.input_references_by_port.values()):
                self._resolve_published_record(
                    self._get_node_state(node_result_reference.target_canvas_identifier, source_frame_reference.canvas_node_identifier),
                    source_frame_reference,
                )
            return selected_trial_record

    def create_native_image_reference(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        input_slot_index: int,
        source_pixel_tensor: object,
        *,
        is_formal_publication: bool,
    ) -> PublishedNodeReference:
        """Find the current publication for an exact native tensor identity.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            input_slot_index: Host input slot carrying the tensor.
            source_pixel_tensor: Tensor identity to match.
            is_formal_publication: Whether only a formal output may match.

        Returns:
            Reference to the matching published tensor generation.
        """
        with self.state_condition_lock:
            for (
                candidate_publication_kind,
                cached_version_record,
            ) in self._get_node_state(target_canvas_identifier, canvas_node_identifier).current_versions_by_kind.items():
                if (
                    input_slot_index == 0
                    and source_pixel_tensor is not None
                    and cached_version_record.published_native_tensor is source_pixel_tensor
                    and (not is_formal_publication or candidate_publication_kind == "output")
                ):
                    return PublishedNodeReference(
                        target_canvas_identifier,
                        canvas_node_identifier,
                        cached_version_record.result_publication_generation,
                        next(iter(cached_version_record.result_metadata_by_port)),
                    )
        raise RuntimeError("Stale IMAGE publication")

    @contextmanager
    def open_trial_workspace(self, published_image_reference: PublishedNodeReference, temporary_budget_bytes: int) -> Iterator[Path]:
        """Charge a transient comparison to the same node as its published baseline.

        Args:
            published_image_reference: Leased baseline owned by the calling trial.
            temporary_budget_bytes: Simultaneous exchange footprint.

        Yields:
            An exclusive temporary directory removed after the adapter releases its files.
        """
        with ExitStack() as trial_resource_stack:
            with self.state_condition_lock:
                trial_node_state = self._get_node_state(published_image_reference.target_canvas_identifier,
                                                        published_image_reference.canvas_node_identifier)
                self._ensure_cache_capacity(trial_node_state,temporary_budget_bytes)
                if self.cache_location_manager:
                    self.cache_location_manager.acquire_cache_capacity(trial_resource_stack,trial_node_state.storage_location_id,temporary_budget_bytes)
                trial_stage_store = NodeResultStageStore(
                    trial_node_state.node_cache_directory_path,
                    trial_node_state.node_cache_directory_path/"temp"/str(next(self._cache_sequence_counter)),
                )
                trial_stage_store.stage_directory_path.mkdir(parents=True)
                self._reserved_cache_bytes += temporary_budget_bytes
            try:
                yield trial_stage_store.stage_directory_path
            finally:
                with self.state_condition_lock:
                    self._reserved_cache_bytes -= temporary_budget_bytes
                    trial_resource_stack.close()
                    trial_stage_store.remove_staged_outputs()

    def _release_node_user(self, node_cache_state: CanvasNodeCacheState) -> None:
        """Release one active user and wake waiters on the cache condition.

        Args:
            node_cache_state: Cache node state whose user count is released.
        """
        node_cache_state.active_user_count -= 1
        self.state_condition_lock.notify_all()

    def publish_node_references(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        result_publication_kind: NodePublicationKind,
        source_references_by_port: dict[str, AuthorizedSourceFile | PublishedNodeReference],
        result_metadata_by_port: dict[str, PublishedResultMetadata],
        *,
        registered_node_type: str,
    ) -> tuple[NodePublicationKind, tuple[PublishedNodeReference, ...]]:
        """Publish source or upstream references without copying their files.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            result_publication_kind: Output or preview publication kind.
            source_references_by_port: Reference value indexed by output port name.
            result_metadata_by_port: Published metadata indexed by output port name.
            registered_node_type: Expected registered node type.

        Returns:
            Published kind and ordered node references for the source ports.
        """
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            for candidate_publication_kind in ("output", "preview") if result_publication_kind == "preview" else ("output",):
                saved_version_record = node_cache_state.current_versions_by_kind.get(candidate_publication_kind)
                if saved_version_record and saved_version_record.source_references_by_port == source_references_by_port:
                    effective_publication_kind = candidate_publication_kind
                    result_publication_generation = saved_version_record.result_publication_generation
                    break
            else:
                effective_publication_kind = result_publication_kind
                result_publication_generation = next(self._cache_sequence_counter)
                previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                node_cache_state.current_versions_by_kind[result_publication_kind] = CachedResultVersionRecord(
                    result_publication_generation,
                    {},
                    0,
                    None,
                    result_metadata_by_port,
                    source_references_by_port=source_references_by_port.copy(),
                )
                if previous_version_record:
                    self._release_replaced_version(node_cache_state, result_publication_kind, previous_version_record)
            return effective_publication_kind, tuple(
                PublishedNodeReference(
                    target_canvas_identifier,
                    canvas_node_identifier,
                    result_publication_generation,
                    output_port_identifier,
                )
                for output_port_identifier in source_references_by_port
            )

    @staticmethod
    def _resolve_published_record(
        node_cache_state: CanvasNodeCacheState,
        node_result_reference: PublishedNodeReference,
        *,
        is_formal_publication: bool = False,
    ) -> tuple[
        NodePublicationKind,
        CachedResultVersionRecord,
        Path | AuthorizedSourceFile | PublishedNodeReference,
    ]:
        """Resolve a reference to its kind, version record, and published value.

        Args:
            node_cache_state: Cache node state for the referenced node.
            node_result_reference: Reference naming generation and output port.
            is_formal_publication: Whether only a formal output may match.

        Returns:
            Publication kind, cached version, and path, source file, or upstream reference.
        """
        for (
            result_publication_kind,
            cached_version_record,
        ) in node_cache_state.current_versions_by_kind.items():
            if cached_version_record.result_publication_generation == node_result_reference.result_publication_generation and (
                not is_formal_publication or result_publication_kind == "output"
            ):
                if (
                    cached_version_record.published_native_tensor is not None
                    and node_result_reference.output_port_identifier in cached_version_record.result_metadata_by_port
                ):
                    return result_publication_kind, cached_version_record, node_result_reference
                if node_result_reference.output_port_identifier in cached_version_record.source_references_by_port:
                    return (
                        result_publication_kind,
                        cached_version_record,
                        cached_version_record.source_references_by_port[node_result_reference.output_port_identifier],
                    )
                relative_output_key = cached_version_record.published_file_keys_by_port.get(node_result_reference.output_port_identifier)
                if relative_output_key is None:
                    raise KeyError(node_result_reference.output_port_identifier)
                return (
                    result_publication_kind,
                    cached_version_record,
                    resolve_checked_path(
                        node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record) / relative_output_key
                    ),
                )
        raise RuntimeError("Stale or incompatible result")

    def estimate_execution_peak_bytes(self, node_result_reference: PublishedNodeReference, *, is_display_request: bool) -> int:
        """Reserve a bounded display band or a full Float32 conversion and working copies.

        Args:
            node_result_reference: Exact input generation.
            is_display_request: Whether the request can use a mapped viewport.
        """
        published_result_metadata=self.read_result_metadata(node_result_reference)
        image_width_pixels,image_height_pixels=published_result_metadata.original_pixel_dimensions or (2048,2048)
        image_sample_count = image_width_pixels*image_height_pixels*published_result_metadata.image_channel_count
        if is_display_request:
            band_sample_count = min(image_height_pixels,512)*image_width_pixels*published_result_metadata.image_channel_count
            return band_sample_count*max(8,published_result_metadata.sample_width_bytes) + min(image_sample_count,4096**2*published_result_metadata.image_channel_count)
        # Input, normalized float working image and output may overlap.
        return image_sample_count*(published_result_metadata.sample_width_bytes+2*4)

    def read_result_metadata(
        self, node_result_reference: PublishedNodeReference, *, is_formal_required: bool = False
    ) -> PublishedResultMetadata:
        """Read display metadata for one published result port.

        Args:
            node_result_reference: Published result reference to inspect.
            is_formal_required: Reject a preview selected for a formal resource action.

        Returns:
            Stored metadata or default metadata when the port has none.
        """
        with self.state_condition_lock:
            result_publication_kind, cached_version_record, _ = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            if is_formal_required and result_publication_kind != "output":
                raise ValueError("Formal execution requires formal input")
            return cached_version_record.get_port_metadata(node_result_reference.output_port_identifier)

    def resolve_source_origin(self, node_result_reference: PublishedNodeReference) -> Path | PublishedNodeReference:
        """Resolve the original filesystem path or upstream reference of a result.

        Args:
            node_result_reference: Published result reference to trace.

        Returns:
            Original path or upstream node result reference.
        """
        with self.state_condition_lock:
            _, cached_version_record, source_reference_value = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            published_result_metadata = cached_version_record.result_metadata_by_port.get(node_result_reference.output_port_identifier)
            if published_result_metadata and published_result_metadata.source_origin_reference_or_path is not None:
                return published_result_metadata.source_origin_reference_or_path
            if isinstance(source_reference_value, AuthorizedSourceFile):
                return source_reference_value.source_filesystem_path
            return (
                self.resolve_source_origin(source_reference_value)
                if isinstance(source_reference_value, PublishedNodeReference) and source_reference_value != node_result_reference
                else node_result_reference
            )

    @contextmanager
    def acquire_published_image(
        self, node_result_reference: PublishedNodeReference
    ) -> Iterator[
        tuple[
            Path | PublishedMatrixFrameRecord,
            NodePublicationKind,
            PublishedResultMetadata,
        ]
    ]:
        """Lease and observe a published file or borrowed native image tensor.

        Args:
            node_result_reference: Published result reference to observe.

        Yields:
            Resolved source path or matrix frame, publication kind, and metadata.
        """
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(
                node_result_reference.target_canvas_identifier,
                node_result_reference.canvas_node_identifier,
            )
            result_publication_kind, cached_version_record, _ = self._resolve_published_record(node_cache_state, node_result_reference)
            if cached_version_record.published_native_tensor is not None:
                node_cache_state.active_user_count += 1
        if cached_version_record.published_native_tensor is None:
            with self.acquire_result_with_metadata(node_result_reference, is_formal_lease=False) as acquired_result_record:
                yield acquired_result_record
            return
        try:
            yield (
                PublishedMatrixFrameRecord(
                    cached_version_record.published_native_tensor,
                    self.preview_display_cache,
                    cached_version_record.result_publication_generation,
                    node_result_reference.output_port_identifier,
                ),
                result_publication_kind,
                cached_version_record.result_metadata_by_port[node_result_reference.output_port_identifier],
            )
        finally:
            with self.state_condition_lock:
                if node_cache_state.current_versions_by_kind.get(result_publication_kind) is not cached_version_record:
                    self.preview_display_cache.remove_generation_pixels(cached_version_record.result_publication_generation)
                self._release_node_user(node_cache_state)

    def list_member_filenames(self, node_result_reference: PublishedNodeReference) -> list[str]:
        """List member filenames represented by one published port or sequence.

        Args:
            node_result_reference: Published port reference to inspect.

        Returns:
            Ordered published filenames or root port names.
        """
        with self.state_condition_lock:
            _, cached_version_record, _ = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            port_stem_text, sequence_separator_text, _ = node_result_reference.output_port_identifier.rpartition(".")
            if not sequence_separator_text:
                return [
                    cached_version_record.get_port_metadata(node_result_reference.output_port_identifier).display_file_name
                    or node_result_reference.output_port_identifier
                ]
            return [
                published_result_metadata.display_file_name or member_port_identifier + ".fits"
                for member_port_identifier, published_result_metadata in cached_version_record.result_metadata_by_port.items()
                if member_port_identifier.startswith(port_stem_text + ".")
            ]

    def lookup_published_results(
        self,
        target_canvas_identifier: int,
        canvas_node_identifier: str,
        cache_input_key: object,
        *,
        registered_node_type: str,
        is_formal_only_lookup: bool,
    ) -> tuple[NodePublicationKind, tuple[PublishedNodeReference, ...]] | None:
        """Resolve a complete publication, including ordered sequence members.

        Args:
            target_canvas_identifier: Canvas identifier owning the node.
            canvas_node_identifier: Node identifier within the canvas.
            cache_input_key: Complete input identity to match.
            registered_node_type: Expected registered node type.
            is_formal_only_lookup: Whether previews are excluded from reuse.

        Returns:
            Matching kind and ordered references, or None when missing.
        """
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            candidate_publication_kinds: tuple[NodePublicationKind, ...] = ("output",) if is_formal_only_lookup else ("output", "preview")
            for result_publication_kind in candidate_publication_kinds:
                cached_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                if (
                    cached_version_record
                    and cached_version_record.cache_input_key == cache_input_key
                    and node_cache_state.has_all_output_files(result_publication_kind, cached_version_record)
                ):
                    return result_publication_kind, tuple(
                        PublishedNodeReference(
                            target_canvas_identifier,
                            canvas_node_identifier,
                            cached_version_record.result_publication_generation,
                            output_port_identifier,
                        )
                        for output_port_identifier in cached_version_record.published_file_keys_by_port
                    )
            return None

    @contextmanager
    def acquire_result_path(self, node_result_reference: PublishedNodeReference, *, is_formal_lease: bool = True) -> Iterator[Path]:
        """Lease the resolved file path for a published result.

        Args:
            node_result_reference: Published result reference to lease.
            is_formal_lease: Whether only a formal output may match.

        Yields:
            Resolved filesystem path held under the publication lease.
        """
        with self.acquire_result_with_metadata(node_result_reference, is_formal_lease=is_formal_lease) as (cached_filesystem_path, _, _):
            yield cached_filesystem_path

    def _resolve_file_reference_chain(
        self,
        node_result_reference: PublishedNodeReference,
        *,
        is_formal_publication: bool = False,
    ) -> tuple[list[_FileReferenceRecord], Path | AuthorizedSourceFile]:
        """Follow file references under the cache lock without pinning or opening the leaf.

        Args:
            node_result_reference: Starting published reference.
            is_formal_publication: Whether only formal outputs may match.

        Returns:
            Ordered ports from the request to the leaf, plus its file or authorization.
        """
        file_reference_entries = []
        visited_result_references: set[PublishedNodeReference] = set()
        while True:
            if node_result_reference in visited_result_references:
                raise RuntimeError("Node reference cycle")
            visited_result_references.add(node_result_reference)
            node_cache_state = self._get_node_state(
                node_result_reference.target_canvas_identifier,
                node_result_reference.canvas_node_identifier,
            )
            result_publication_kind, cached_version_record, published_reference_value = self._resolve_published_record(
                node_cache_state,
                node_result_reference,
                is_formal_publication=is_formal_publication,
            )
            if cached_version_record.published_native_tensor is not None:
                raise ValueError("Native IMAGE has no file path")
            file_reference_entries.append(
                _FileReferenceRecord(node_cache_state, result_publication_kind, cached_version_record, node_result_reference)
            )
            if not isinstance(published_reference_value, PublishedNodeReference):
                return file_reference_entries, published_reference_value
            node_result_reference = published_reference_value

    @contextmanager
    def _acquire_source_lease(
        self, node_result_reference: PublishedNodeReference, *, is_formal_publication: bool
    ) -> Iterator[PinnedSourceLeaseRecord]:
        """Pin every publication in a reference chain and verify the leaf source.

        Args:
            node_result_reference: Starting published reference.
            is_formal_publication: Whether only formal outputs may match.

        Yields:
            Resolved leaf path, metadata, and pinned reference-chain lease.
        """
        with self.state_condition_lock:
            file_reference_entries, leaf_file_source = self._resolve_file_reference_chain(
                node_result_reference, is_formal_publication=is_formal_publication
            )
            requested_cache_entry = file_reference_entries[0]
            leaf_cache_entry = file_reference_entries[-1]
            published_result_metadata = leaf_cache_entry.published_port_metadata
            if isinstance(leaf_file_source, AuthorizedSourceFile):
                verified_source_path = leaf_file_source.read_verified_source_path()
                published_result_metadata = replace(published_result_metadata, is_unscaled_source=True)
                leaf_source_file = leaf_file_source
            else:
                verified_source_path = leaf_file_source
                if not _has_published_output(verified_source_path):
                    raise FileNotFoundError("Missing node output")
                leaf_source_file = None
            # A wrapper replaces both member fields. Only the outermost pair survives.
            if requested_cache_entry is not leaf_cache_entry:
                outer_result_metadata = requested_cache_entry.published_port_metadata
                published_result_metadata = replace(
                    published_result_metadata,
                    member_frame_count=outer_result_metadata.member_frame_count,
                    display_file_name=outer_result_metadata.display_file_name,
                )
            for file_reference_entry in file_reference_entries:
                file_reference_entry.cached_version_record.active_reader_count += 1
                file_reference_entry.node_cache_state.active_user_count += 1
        try:
            with ExitStack() as resource_reader_stack:
                disk_resource_registration = leaf_cache_entry.cached_version_record.disk_resources_by_port.get(
                    leaf_cache_entry.node_result_reference.output_port_identifier)
                if disk_resource_registration:
                    resource_reader_stack.enter_context(disk_resource_registration.open_resource_borrow(verified_source_path))
                yield PinnedSourceLeaseRecord(
                    source_filesystem_path=verified_source_path,
                    requested_publication_kind=requested_cache_entry.result_publication_kind,
                    published_result_metadata=published_result_metadata,
                    leaf_cache_entry=leaf_cache_entry,
                    leaf_source_file=leaf_source_file,
                )
        finally:
            with self.state_condition_lock:
                for file_reference_entry in reversed(file_reference_entries):
                    node_cache_state = file_reference_entry.node_cache_state
                    result_publication_kind = file_reference_entry.result_publication_kind
                    cached_version_record = file_reference_entry.cached_version_record
                    cached_version_record.active_reader_count -= 1
                    if (
                        not cached_version_record.active_reader_count
                        and node_cache_state.current_versions_by_kind.get(result_publication_kind) is not cached_version_record
                    ):
                        self._drop_version_record(
                            node_cache_state,
                            result_publication_kind,
                            cached_version_record,
                        )
                    self._release_node_user(node_cache_state)

    @contextmanager
    def acquire_result_with_metadata(
        self, node_result_reference: PublishedNodeReference, *, is_formal_lease: bool = True
    ) -> Iterator[tuple[Path, NodePublicationKind, PublishedResultMetadata]]:
        """Lease a published file together with its kind and display metadata.

        Args:
            node_result_reference: Published result reference to lease.
            is_formal_lease: Whether only a formal output may match.

        Yields:
            Resolved path, publication kind, and display metadata.
        """
        with self._acquire_source_lease(node_result_reference, is_formal_publication=is_formal_lease) as source_lease_record:
            yield (
                source_lease_record.source_filesystem_path,
                source_lease_record.requested_publication_kind,
                source_lease_record.published_result_metadata,
            )

    def _acquire_working_record(self, leaf_cache_entry: _FileReferenceRecord) -> tuple[Path, ConvertedWorkingFileRecord] | None:
        """Check and pin a converted working file under the cache condition.

        Args:
            leaf_cache_entry: Pinned publication and port owning the conversion.

        Returns:
            Resolved working path and record, or None when no usable conversion exists.
        """
        output_port_identifier = leaf_cache_entry.node_result_reference.output_port_identifier
        converted_working_record = leaf_cache_entry.cached_version_record.converted_files_by_port.get(output_port_identifier)
        if converted_working_record is None:
            return None
        cached_filesystem_path = leaf_cache_entry.node_cache_state.node_working_file_store.resolve_working_file_path(
            leaf_cache_entry.cached_version_record.result_publication_generation,
            output_port_identifier,
        )
        if not converted_working_record.is_stale_working_file and cached_filesystem_path.is_file():
            converted_working_record.active_reader_count += 1
            return cached_filesystem_path, converted_working_record
        if converted_working_record.active_reader_count:
            raise RuntimeError("Working file unavailable during read")
        self._remove_working_file(
            leaf_cache_entry.node_cache_state,
            leaf_cache_entry.cached_version_record,
            output_port_identifier,
            converted_working_record,
        )
        return None

    @contextmanager
    def acquire_working_frame(
        self,
        node_result_reference: PublishedNodeReference,
        *,
        is_formal_lease: bool = True,
        can_read_image_array: bool = False,
        execution_interrupt_callback: Callable[[], None] | None = None,
    ) -> Iterator[PreparedWorkingImageRecord]:
        """Lease the full reference chain and any decoded file for the same lifetime.

        Args:
            can_read_image_array: Pass through a leased image array without conversion.
            node_result_reference: Published result reference to prepare and lease.
            is_formal_lease: Whether only a formal output may match.
            execution_interrupt_callback: Optional cancellation callback checked during conversion.

        Yields:
            Prepared working image record whose path is held for the lease lifetime.
        """
        with ExitStack() as resource_lease_stack:
            try:
                source_lease_record = resource_lease_stack.enter_context(
                    self._acquire_source_lease(node_result_reference, is_formal_publication=is_formal_lease)
                )
            except (OSError, ValueError):
                self._mark_working_reference_stale(node_result_reference)
                raise
            leased_result_metadata = source_lease_record.published_result_metadata
            if source_lease_record.source_filesystem_path.suffix in (ZARR_IMAGE_SUFFIX, NODE_IMAGE_SUFFIX):
                if can_read_image_array:
                    yield inspect_preview_input(source_lease_record.source_filesystem_path)[0]
                    return
            elif not leased_result_metadata.is_unscaled_source and leased_result_metadata.original_pixel_dimensions is not None:
                yield PreparedWorkingImageRecord(
                    source_lease_record.source_filesystem_path,
                    leased_result_metadata.original_pixel_dimensions,
                    leased_result_metadata.display_value_bounds,
                )
                return
            inspected_working_frame, estimated_stage_bytes = inspect_preview_input(source_lease_record.source_filesystem_path)
            if not estimated_stage_bytes:
                yield inspected_working_frame
                return
            leaf_cache_entry = source_lease_record.leaf_cache_entry
            leaf_node_reference = leaf_cache_entry.node_result_reference
            leaf_node_state = leaf_cache_entry.node_cache_state
            leaf_version_record = leaf_cache_entry.cached_version_record
            output_port_identifier = leaf_node_reference.output_port_identifier
            with self.state_condition_lock:
                cached_working_entry = self._acquire_working_record(leaf_cache_entry)
                if cached_working_entry is None:
                    self._ensure_cache_capacity(leaf_node_state, estimated_stage_bytes)
                    working_reservation_stack = ExitStack()
                    if self.cache_location_manager:
                        self.cache_location_manager.acquire_cache_capacity(working_reservation_stack,leaf_node_state.storage_location_id,estimated_stage_bytes)
                        resource_lease_stack.callback(working_reservation_stack.close)
                    working_stage_path = leaf_node_state.node_working_file_store.allocate_working_stage_path(
                        next(self._cache_sequence_counter)
                    )
                    self._reserved_cache_bytes += estimated_stage_bytes
            if cached_working_entry is not None:
                cached_filesystem_path, converted_working_record = cached_working_entry
                resource_lease_stack.callback(self._release_working_record, leaf_cache_entry, converted_working_record)
                yield inspected_working_frame._replace(working_filesystem_path=cached_filesystem_path)
                return

            try:
                convert_fits_working_file(source_lease_record.source_filesystem_path, working_stage_path)
                if execution_interrupt_callback:
                    execution_interrupt_callback()
                if source_lease_record.leaf_source_file is not None:
                    source_lease_record.leaf_source_file.read_verified_source_path()
                stored_output_bytes = working_stage_path.stat().st_size
                with self.state_condition_lock:
                    working_reservation_stack.close()
                    self._reserved_cache_bytes -= estimated_stage_bytes
                    estimated_stage_bytes = 0
                    leaf_node_key = (leaf_node_reference.target_canvas_identifier, leaf_node_reference.canvas_node_identifier)
                    if self.node_states_by_identifier.get(leaf_node_key) is not leaf_node_state:
                        raise RuntimeError("Node removed during calculation")
                    cached_working_entry = self._acquire_working_record(leaf_cache_entry)
                    if cached_working_entry is not None:
                        cached_filesystem_path, converted_working_record = cached_working_entry
                    else:
                        self._ensure_cache_capacity(leaf_node_state, stored_output_bytes, has_staged_output=True)
                        cached_filesystem_path = leaf_node_state.node_working_file_store.publish_working_file(
                            working_stage_path,
                            leaf_version_record.result_publication_generation,
                            output_port_identifier,
                        )
                        converted_working_record = ConvertedWorkingFileRecord(stored_output_bytes, active_reader_count=1)
                        leaf_version_record.converted_files_by_port[output_port_identifier] = converted_working_record
                        converted_working_record.is_stale_working_file = (
                            leaf_node_state.current_versions_by_kind.get(leaf_cache_entry.result_publication_kind)
                            is not leaf_version_record
                        )
                        self._record_cache_usage(leaf_node_state,stored_output_bytes)
                    resource_lease_stack.callback(self._release_working_record, leaf_cache_entry, converted_working_record)
            finally:
                with self.state_condition_lock:
                    working_reservation_stack.close()
                    self._reserved_cache_bytes -= estimated_stage_bytes
                    leaf_node_state.node_working_file_store.remove_working_stage(working_stage_path)
            yield inspected_working_frame._replace(working_filesystem_path=cached_filesystem_path)

    def _mark_working_reference_stale(self, node_result_reference: PublishedNodeReference) -> None:
        """Invalidate any stale working file reachable from a failed source lease.

        Args:
            node_result_reference: Published reference whose conversion is invalidated.
        """
        with self.state_condition_lock:
            try:
                file_reference_entries, _ = self._resolve_file_reference_chain(node_result_reference)
            except (KeyError, OSError, RuntimeError, ValueError):
                return
            leaf_cache_entry = file_reference_entries[-1]
            output_port_identifier = leaf_cache_entry.node_result_reference.output_port_identifier
            converted_working_record = leaf_cache_entry.cached_version_record.converted_files_by_port.get(output_port_identifier)
            if converted_working_record is not None:
                converted_working_record.is_stale_working_file = True
                self._remove_working_file(
                    leaf_cache_entry.node_cache_state,
                    leaf_cache_entry.cached_version_record,
                    output_port_identifier,
                    converted_working_record,
                )

    def _release_working_record(
        self,
        leaf_cache_entry: _FileReferenceRecord,
        converted_working_record: ConvertedWorkingFileRecord,
    ) -> None:
        """Release one working-file reader and remove the file after its last lease.

        Args:
            leaf_cache_entry: Pinned publication and port owning the conversion.
            converted_working_record: Working-file record whose reader is released.
        """
        with self.state_condition_lock:
            converted_working_record.active_reader_count -= 1
            if converted_working_record.is_stale_working_file:
                self._remove_working_file(
                    leaf_cache_entry.node_cache_state,
                    leaf_cache_entry.cached_version_record,
                    leaf_cache_entry.node_result_reference.output_port_identifier,
                    converted_working_record,
                )
