"""Session-only node outputs. Hold the lock for bookkeeping, never for computation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from shutil import disk_usage
from threading import Condition, Event
from typing import Literal

from ...core.config.system import RuntimeCacheSettings
from ...core.filesystem.paths import resolve_checked_path
from ...core.logging import write_fallback_message
from ...nodes import NodeRegistrationRecord
from ...nodes.context import RegionStatisticsRecord
from ...storage.media import MediaFileIdentity
from ...storage.media.reading import read_authorized_source_identity
from ...storage.nodes.cache import remove_cache_tree
from ...storage.nodes.results import NodeResultStageStore, NodeWorkingFileStore
from .preview.frames import (
    PreparedWorkingImageRecord,
    PublishedMatrixFrameRecord,
    convert_fits_working_file,
    inspect_preview_input,
)

type NodePublicationKind = Literal["output", "preview"]


@dataclass(frozen=True, slots=True)
class PublishedNodeReference:
    """Session-scoped reference to one published result port."""

    target_canvas_identifier: int
    canvas_node_identifier: str
    result_publication_generation: int
    output_port_identifier: str


@dataclass(frozen=True, slots=True)
class ImageParameterTrialRecord:
    """Native IMAGE trial recipe attached to one published preview."""

    node_entry_registration: NodeRegistrationRecord
    source_node_reference: PublishedNodeReference
    selected_parameter_values: dict[str, float | int | bool]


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
    source_origin_reference_path: Path | PublishedNodeReference | None = None
    is_unscaled_source: bool = False
    measured_region_reports: tuple[RegionStatisticsRecord, ...] = ()
    sampling_pixel_dimensions: tuple[int, int] | None = None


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
    published_filenames_by_port: dict[str, str]
    stored_output_bytes: int
    cache_input_key: object
    result_metadata_by_port: dict[str, PublishedResultMetadata]
    active_reader_count: int = 0
    published_native_tensor: object | None = field(default=None, repr=False, compare=False)
    source_references_by_port: dict[str, AuthorizedSourceFile | PublishedNodeReference] = field(default_factory=dict)
    converted_files_by_port: dict[str, ConvertedWorkingFileRecord] = field(default_factory=dict, repr=False)

    @property
    def converted_working_bytes(self) -> int:
        """Return total bytes held by converted working files for this version."""
        return sum(converted_working_record.converted_output_bytes for converted_working_record in self.converted_files_by_port.values())


@dataclass
class ConvertedWorkingFileRecord:
    """Accounting and reader state for one converted working file."""

    converted_output_bytes: int
    active_reader_count: int = 0
    is_stale_working_file: bool = False


@dataclass(frozen=True)
class PinnedSourceLeaseRecord:
    """Pinned reference chain and resolved source path held by one reader."""

    source_filesystem_path: Path
    result_publication_kind: NodePublicationKind
    leaf_publication_kind: NodePublicationKind
    published_result_metadata: PublishedResultMetadata
    node_cache_state: CanvasNodeCacheState
    cached_version_record: CachedResultVersionRecord
    node_result_reference: PublishedNodeReference
    leaf_source_file: AuthorizedSourceFile | None


@dataclass
class CanvasNodeCacheState:
    """Cache directory, current generations, and writer state for one canvas node."""

    node_cache_directory_path: Path
    registered_node_type: str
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

    @property
    def node_working_file_store(self) -> NodeWorkingFileStore:
        """Return the storage helper bound to this node's cache directory."""
        return NodeWorkingFileStore(self.node_cache_directory_path)


class NodeResultStore:
    """Own bounded node outputs, working conversions, and result leases in memory."""

    def __init__(self, runtime_cache_settings: RuntimeCacheSettings):
        """Create an empty result store using the configured cache limits.

        Args:
            runtime_cache_settings: Cache byte limit and minimum free-space settings.
        """
        from .preview.frames import PreviewDisplayCache

        self.preview_display_cache = PreviewDisplayCache()
        self.runtime_cache_settings = runtime_cache_settings
        self.state_condition_lock = Condition()
        self._publication_index_counter = count(1)
        self.node_states_by_identifier: dict[tuple[int, str], CanvasNodeCacheState] = {}
        self.used_cache_bytes = 0
        self._reserved_cache_bytes = 0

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
        node_cache_state = self.node_states_by_identifier.setdefault(
            (target_canvas_identifier, canvas_node_identifier),
            CanvasNodeCacheState(node_cache_directory_path, registered_node_type),
        )
        node_cache_state.node_cache_directory_path = node_cache_directory_path

    def update_canvas_nodes(
        self,
        target_canvas_identifier: int,
        active_node_types_by_identifier: dict[str, str],
        moving_node_identifiers: set[str],
    ) -> None:
        """Wait for readers and retire removed, replaced, or moving nodes.

        Args:
            target_canvas_identifier: Canvas identifier being reconciled.
            active_node_types_by_identifier: Expected registered types at destination identifiers.
            moving_node_identifiers: Node identifiers whose directories are moving.
        """
        waiting_node_states = []
        retired_node_states = []
        for cache_identifier_key, node_cache_state in list(self.node_states_by_identifier.items()):
            if cache_identifier_key[0] != target_canvas_identifier:
                continue
            if active_node_types_by_identifier.get(cache_identifier_key[1]) != node_cache_state.registered_node_type:
                node_cache_state.is_retiring_node = True
                node_cache_state.node_cancellation_event.set()
                del self.node_states_by_identifier[cache_identifier_key]
                retired_node_states.append(node_cache_state)
                waiting_node_states.append(node_cache_state)
            elif cache_identifier_key[1] in moving_node_identifiers:
                node_cache_state.is_retiring_node = True
                waiting_node_states.append(node_cache_state)
        self.state_condition_lock.wait_for(
            lambda: all(not waiting_node_state.active_user_count for waiting_node_state in waiting_node_states)
        )
        for node_cache_state in retired_node_states:
            for cached_version_record in node_cache_state.current_versions_by_kind.values():
                if cached_version_record.published_native_tensor is not None:
                    self.preview_display_cache.remove_generation_pixels(cached_version_record.result_publication_generation)
            self.used_cache_bytes -= sum(
                cached_version_record.stored_output_bytes + cached_version_record.converted_working_bytes
                for cached_version_record in node_cache_state.current_versions_by_kind.values()
            )
        for node_cache_state in waiting_node_states:
            node_cache_state.is_retiring_node = False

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
            if cached_version_record.published_filenames_by_port:
                remove_cache_tree(
                    node_cache_state.node_cache_directory_path,
                    node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record),
                )
        except (OSError, ValueError) as retirement_operation_error:
            write_fallback_message(f"stage=retire_result exception={type(retirement_operation_error).__name__}")
        else:
            self.used_cache_bytes -= cached_version_record.stored_output_bytes
        if cached_version_record.published_native_tensor is not None:
            self.preview_display_cache.remove_generation_pixels(cached_version_record.result_publication_generation)
        if node_cache_state.current_versions_by_kind.get(result_publication_kind) is cached_version_record:
            del node_cache_state.current_versions_by_kind[result_publication_kind]
            node_cache_state.input_fingerprints_by_kind.pop(result_publication_kind, None)
        self._mark_working_files_stale(node_cache_state, cached_version_record)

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
            if not converted_working_record.active_reader_count:
                self._remove_working_file(
                    node_cache_state,
                    cached_version_record,
                    output_port_identifier,
                    converted_working_record,
                )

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
        self.used_cache_bytes -= converted_working_record.converted_output_bytes

    def _prune_working_files(self) -> Iterator[int]:
        """Evict idle converted working files and yield freed byte counts.

        Yields:
            Bytes released by each removed conversion.
        """
        for candidate_node_state in self.node_states_by_identifier.values():
            for cached_version_record in candidate_node_state.current_versions_by_kind.values():
                for output_port_identifier, converted_working_record in list(cached_version_record.converted_files_by_port.items()):
                    if converted_working_record.active_reader_count:
                        continue
                    used_bytes_before = self.used_cache_bytes
                    self._remove_working_file(
                        candidate_node_state,
                        cached_version_record,
                        output_port_identifier,
                        converted_working_record,
                    )
                    yield used_bytes_before - self.used_cache_bytes

    def _ensure_cache_capacity(
        self,
        node_cache_state: CanvasNodeCacheState,
        required_byte_count: int,
        *,
        has_staged_output: bool = False,
    ) -> None:
        """Reserve capacity or evict idle cache entries until required bytes fit.

        Args:
            node_cache_state: Cache node state whose directory will receive the bytes.
            required_byte_count: Bytes required for the staged or published output.
            has_staged_output: Whether staged files already consume physical free space.
        """
        cache_limit_bytes = self.runtime_cache_settings.cache_limit_bytes
        # Free space already reflects staged files, including other writers' bytes.
        # Reservations still count against the logical cache limit until publication.
        available_cache_bytes = disk_usage(node_cache_state.node_cache_directory_path).free - self.runtime_cache_settings.minimum_free_bytes
        available_cache_bytes += required_byte_count if has_staged_output else -self._reserved_cache_bytes
        if cache_limit_bytes:
            available_cache_bytes = min(
                available_cache_bytes,
                cache_limit_bytes - self.used_cache_bytes - self._reserved_cache_bytes,
            )
        if available_cache_bytes >= required_byte_count:
            return
        for candidate_node_state in self.node_states_by_identifier.values():
            preview_version_record = candidate_node_state.current_versions_by_kind.get("preview")
            # An output writer may reclaim its own idle preview even after staging.
            if (
                preview_version_record
                and not preview_version_record.active_reader_count
                and "preview" not in candidate_node_state.active_writer_kinds
            ):
                used_bytes_before = self.used_cache_bytes
                self._drop_version_record(candidate_node_state, "preview", preview_version_record)
                available_cache_bytes += used_bytes_before - self.used_cache_bytes
                if available_cache_bytes >= required_byte_count:
                    return
        for freed_cache_bytes in self._prune_working_files():
            available_cache_bytes += freed_cache_bytes
            if available_cache_bytes >= required_byte_count:
                return
        raise OSError(f"Insufficient cache space: need {required_byte_count} bytes, available {available_cache_bytes} bytes")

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
                if cached_version_record and not all(
                    resolve_checked_path(
                        node_cache_state.resolve_version_directory(candidate_publication_kind, cached_version_record)
                        / relative_output_filename
                    ).is_file()
                    for relative_output_filename in cached_version_record.published_filenames_by_port.values()
                ):
                    node_cache_state.input_fingerprints_by_kind.pop(result_publication_kind, None)
                    break
            cached_fingerprint_stamp = node_cache_state.input_fingerprints_by_kind.get(result_publication_kind)
            if cached_fingerprint_stamp is None or cached_fingerprint_stamp[0] != cache_input_key:
                cached_fingerprint_stamp = node_cache_state.input_fingerprints_by_kind[result_publication_kind] = (
                    cache_input_key,
                    next(self._publication_index_counter),
                )
            return cached_fingerprint_stamp[1]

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
        with self.state_condition_lock:
            node_cache_state = self._get_node_state(target_canvas_identifier, canvas_node_identifier, registered_node_type)
            if result_publication_kind in node_cache_state.active_writer_kinds:
                raise RuntimeError("Node already running")
            self._ensure_cache_capacity(node_cache_state, expected_stage_bytes)
            result_publication_generation = next(self._publication_index_counter)
            staged_result_store = NodeResultStageStore(
                node_cache_state.node_cache_directory_path,
                resolve_checked_path(node_cache_state.node_cache_directory_path / "temp" / str(result_publication_generation)),
            )
            staged_result_store.stage_directory_path.mkdir(parents=True)
            node_cache_state.active_writer_kinds.add(result_publication_kind)
            node_cache_state.active_user_count += 1
            self._reserved_cache_bytes += expected_stage_bytes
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
            with self.state_condition_lock:
                if self.node_states_by_identifier.get((target_canvas_identifier, canvas_node_identifier)) is not node_cache_state:
                    raise RuntimeError("Node removed during calculation")
                self._reserved_cache_bytes -= expected_stage_bytes
                expected_stage_bytes = 0
                self._ensure_cache_capacity(node_cache_state, stored_output_bytes, has_staged_output=True)
                cached_version_record = CachedResultVersionRecord(
                    result_publication_generation,
                    staged_result_store.port_relative_file_keys.copy(),
                    stored_output_bytes,
                    cache_input_key,
                    result_execution_session.result_metadata_by_port.copy(),
                )
                staged_result_store.publish_staged_outputs(
                    node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record)
                )
                previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                node_cache_state.current_versions_by_kind[result_publication_kind] = cached_version_record
                if result_publication_kind == "output":
                    node_cache_state.input_fingerprints_by_kind.pop("preview", None)
                self.used_cache_bytes += stored_output_bytes
                if previous_version_record:
                    self._mark_working_files_stale(node_cache_state, previous_version_record)
                    if not previous_version_record.active_reader_count:
                        self._drop_version_record(
                            node_cache_state,
                            result_publication_kind,
                            previous_version_record,
                        )
        finally:
            with self.state_condition_lock:
                self._reserved_cache_bytes -= expected_stage_bytes
                node_cache_state.active_writer_kinds.remove(result_publication_kind)
                try:
                    staged_result_store.remove_staged_outputs()
                except (ValueError, OSError) as stage_cleanup_error:
                    write_fallback_message(f"stage=clean_work exception={type(stage_cleanup_error).__name__}")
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
                publication_generation_value = next(self._publication_index_counter)
                previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
                if previous_version_record is not None and previous_version_record.published_native_tensor is not None:
                    self.preview_display_cache.remove_generation_pixels(previous_version_record.result_publication_generation)
                node_cache_state.current_versions_by_kind[result_publication_kind] = CachedResultVersionRecord(
                    publication_generation_value,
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
                    publication_generation_value,
                    output_port_identifier,
                )

        try:
            yield node_cache_state.node_cancellation_event, publish_native_image
        finally:
            with self.state_condition_lock:
                node_cache_state.active_writer_kinds.remove(result_publication_kind)
                self._release_node_user(node_cache_state)

    def resolve_image_trial_record(self, node_result_reference: PublishedNodeReference) -> ImageParameterTrialRecord:
        """Resolve and pin the native trial recipe attached to a published preview.

        Args:
            node_result_reference: Published preview reference carrying a trial recipe.

        Returns:
            Attached native IMAGE parameter trial record.
        """
        with self.state_condition_lock:
            _, cached_version_record, _ = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            if not isinstance(cached_version_record.cache_input_key, ImageParameterTrialRecord):
                raise ValueError("PREVIEW_UNSUPPORTED")
            source_node_reference = cached_version_record.cache_input_key.source_node_reference
            self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    source_node_reference.canvas_node_identifier,
                ),
                source_node_reference,
            )
            return cached_version_record.cache_input_key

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
                    return candidate_publication_kind, tuple(
                        PublishedNodeReference(
                            target_canvas_identifier,
                            canvas_node_identifier,
                            saved_version_record.result_publication_generation,
                            output_port_identifier,
                        )
                        for output_port_identifier in source_references_by_port
                    )
            publication_generation_value = next(self._publication_index_counter)
            previous_version_record = node_cache_state.current_versions_by_kind.get(result_publication_kind)
            node_cache_state.current_versions_by_kind[result_publication_kind] = CachedResultVersionRecord(
                publication_generation_value,
                {},
                0,
                None,
                result_metadata_by_port,
                source_references_by_port=source_references_by_port.copy(),
            )
            if previous_version_record:
                self._mark_working_files_stale(node_cache_state, previous_version_record)
                if not previous_version_record.active_reader_count:
                    self._drop_version_record(node_cache_state, result_publication_kind, previous_version_record)
            return result_publication_kind, tuple(
                PublishedNodeReference(
                    target_canvas_identifier,
                    canvas_node_identifier,
                    publication_generation_value,
                    output_port_identifier,
                )
                for output_port_identifier in source_references_by_port
            )

    def is_formal_publication(self, node_result_reference: PublishedNodeReference) -> bool:
        """Return whether a reference names the node's current formal output.

        Args:
            node_result_reference: Reference to test against current formal output.

        Returns:
            True when the reference matches the current output generation.
        """
        with self.state_condition_lock:
            cached_version_record = self._get_node_state(
                node_result_reference.target_canvas_identifier,
                node_result_reference.canvas_node_identifier,
            ).current_versions_by_kind.get("output")
            return (
                cached_version_record is not None
                and cached_version_record.result_publication_generation == node_result_reference.result_publication_generation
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
                relative_output_filename = cached_version_record.published_filenames_by_port.get(
                    node_result_reference.output_port_identifier
                )
                if relative_output_filename is None:
                    raise KeyError(node_result_reference.output_port_identifier)
                return (
                    result_publication_kind,
                    cached_version_record,
                    resolve_checked_path(
                        node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record)
                        / relative_output_filename
                    ),
                )
        raise RuntimeError("Stale or incompatible result")

    def read_result_metadata(self, node_result_reference: PublishedNodeReference) -> PublishedResultMetadata:
        """Read display metadata for one published result port.

        Args:
            node_result_reference: Published result reference to inspect.

        Returns:
            Stored metadata or default metadata when the port has none.
        """
        with self.state_condition_lock:
            _, cached_version_record, _ = self._resolve_published_record(
                self._get_node_state(
                    node_result_reference.target_canvas_identifier,
                    node_result_reference.canvas_node_identifier,
                ),
                node_result_reference,
            )
            return cached_version_record.result_metadata_by_port.get(
                node_result_reference.output_port_identifier, PublishedResultMetadata()
            )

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
            if published_result_metadata and published_result_metadata.source_origin_reference_path is not None:
                return published_result_metadata.source_origin_reference_path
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
                    cached_version_record.result_metadata_by_port.get(
                        node_result_reference.output_port_identifier,
                        PublishedResultMetadata(),
                    ).display_file_name
                    or node_result_reference.output_port_identifier
                ]
            return [
                published_result_metadata.display_file_name or cache_identifier_key + ".fits"
                for cache_identifier_key, published_result_metadata in cached_version_record.result_metadata_by_port.items()
                if cache_identifier_key.startswith(port_stem_text + ".")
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
                    and all(
                        resolve_checked_path(
                            node_cache_state.resolve_version_directory(result_publication_kind, cached_version_record)
                            / relative_output_filename
                        ).is_file()
                        for relative_output_filename in cached_version_record.published_filenames_by_port.values()
                    )
                ):
                    return result_publication_kind, tuple(
                        PublishedNodeReference(
                            target_canvas_identifier,
                            canvas_node_identifier,
                            cached_version_record.result_publication_generation,
                            output_port_identifier,
                        )
                        for output_port_identifier in cached_version_record.published_filenames_by_port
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

    def _resolve_leaf_reference(
        self,
        node_result_reference: PublishedNodeReference,
        *,
        is_formal_publication: bool = False,
    ) -> tuple[
        CanvasNodeCacheState,
        NodePublicationKind,
        CachedResultVersionRecord,
        PublishedNodeReference,
        AuthorizedSourceFile | None,
    ]:
        """Follow upstream references to the leaf file or source publication.

        Args:
            node_result_reference: Starting published reference.
            is_formal_publication: Whether only formal outputs may match.

        Returns:
            Leaf cache state, publication kind, version, reference, and source file.
        """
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
            if not isinstance(published_reference_value, PublishedNodeReference):
                return (
                    node_cache_state,
                    result_publication_kind,
                    cached_version_record,
                    node_result_reference,
                    published_reference_value if isinstance(published_reference_value, AuthorizedSourceFile) else None,
                )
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
        pinned_source_leases: list[tuple[CanvasNodeCacheState, NodePublicationKind, CachedResultVersionRecord]] = []
        with self.state_condition_lock:
            source_reference_chain_entries: list[
                tuple[
                    CanvasNodeCacheState,
                    NodePublicationKind,
                    CachedResultVersionRecord,
                    PublishedNodeReference,
                    PublishedResultMetadata,
                ]
            ] = []
            current_result_reference = node_result_reference
            visited_result_references: set[PublishedNodeReference] = set()
            while True:
                if current_result_reference in visited_result_references:
                    raise RuntimeError("Node reference cycle")
                visited_result_references.add(current_result_reference)
                node_cache_state = self._get_node_state(
                    current_result_reference.target_canvas_identifier,
                    current_result_reference.canvas_node_identifier,
                )
                (
                    result_publication_kind,
                    cached_version_record,
                    published_reference_value,
                ) = self._resolve_published_record(
                    node_cache_state,
                    current_result_reference,
                    is_formal_publication=is_formal_publication,
                )
                if cached_version_record.published_native_tensor is not None:
                    raise ValueError("Native IMAGE has no file path")
                local_result_metadata = cached_version_record.result_metadata_by_port.get(
                    current_result_reference.output_port_identifier,
                    PublishedResultMetadata(),
                )
                source_reference_chain_entries.append(
                    (
                        node_cache_state,
                        result_publication_kind,
                        cached_version_record,
                        current_result_reference,
                        local_result_metadata,
                    )
                )
                if isinstance(published_reference_value, PublishedNodeReference):
                    current_result_reference = published_reference_value
                    continue
                if isinstance(published_reference_value, AuthorizedSourceFile):
                    verified_source_path = published_reference_value.read_verified_source_path()
                    published_result_metadata = replace(local_result_metadata, is_unscaled_source=True)
                    leaf_source_file = published_reference_value
                else:
                    verified_source_path = published_reference_value
                    if not verified_source_path.is_file():
                        raise FileNotFoundError("Missing node output")
                    published_result_metadata = local_result_metadata
                    leaf_source_file = None
                break
            for _, _, _, _, outer_result_metadata in reversed(source_reference_chain_entries[:-1]):
                published_result_metadata = replace(
                    published_result_metadata,
                    member_frame_count=outer_result_metadata.member_frame_count,
                    display_file_name=outer_result_metadata.display_file_name,
                )
            for (
                node_cache_state,
                result_publication_kind,
                cached_version_record,
                _,
                _,
            ) in source_reference_chain_entries:
                cached_version_record.active_reader_count += 1
                node_cache_state.active_user_count += 1
                pinned_source_leases.append(
                    (
                        node_cache_state,
                        result_publication_kind,
                        cached_version_record,
                    )
                )
            (
                leaf_node_cache_state,
                leaf_result_publication_kind,
                leaf_cached_version_record,
                leaf_node_result_reference,
                _,
            ) = source_reference_chain_entries[-1]
        try:
            yield PinnedSourceLeaseRecord(
                source_filesystem_path=verified_source_path,
                result_publication_kind=source_reference_chain_entries[0][1],
                leaf_publication_kind=leaf_result_publication_kind,
                published_result_metadata=published_result_metadata,
                node_cache_state=leaf_node_cache_state,
                cached_version_record=leaf_cached_version_record,
                node_result_reference=leaf_node_result_reference,
                leaf_source_file=leaf_source_file,
            )
        finally:
            with self.state_condition_lock:
                for (
                    node_cache_state,
                    result_publication_kind,
                    cached_version_record,
                ) in reversed(pinned_source_leases):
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
                source_lease_record.result_publication_kind,
                source_lease_record.published_result_metadata,
            )

    def _acquire_working_record(
        self, pinned_source_lease_record: PinnedSourceLeaseRecord
    ) -> tuple[Path, ConvertedWorkingFileRecord] | None:
        """Check and pin a converted working file under the cache condition.

        Args:
            pinned_source_lease_record: Pinned source lease owning the conversion.

        Returns:
            Resolved working path and record, or None when no usable conversion exists.
        """
        output_port_identifier = pinned_source_lease_record.node_result_reference.output_port_identifier
        converted_working_record = pinned_source_lease_record.cached_version_record.converted_files_by_port.get(output_port_identifier)
        if converted_working_record is None:
            return None
        cached_filesystem_path = pinned_source_lease_record.node_cache_state.node_working_file_store.resolve_working_file_path(
            pinned_source_lease_record.cached_version_record.result_publication_generation,
            output_port_identifier,
        )
        if not converted_working_record.is_stale_working_file and cached_filesystem_path.is_file():
            converted_working_record.active_reader_count += 1
            return cached_filesystem_path, converted_working_record
        if converted_working_record.active_reader_count:
            raise RuntimeError("Working file unavailable during read")
        self._remove_working_file(
            pinned_source_lease_record.node_cache_state,
            pinned_source_lease_record.cached_version_record,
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
        execution_interrupt_callback: Callable[[], None] | None = None,
    ) -> Iterator[PreparedWorkingImageRecord]:
        """Lease the full reference chain and any decoded file for the same lifetime.

        Args:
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
            if not leased_result_metadata.is_unscaled_source and leased_result_metadata.original_pixel_dimensions is not None:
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
            output_port_identifier = source_lease_record.node_result_reference.output_port_identifier
            with self.state_condition_lock:
                cached_working_record = self._acquire_working_record(source_lease_record)
                if not cached_working_record:
                    self._ensure_cache_capacity(source_lease_record.node_cache_state, estimated_stage_bytes)
                    working_stage_path = source_lease_record.node_cache_state.node_working_file_store.allocate_working_stage_path(
                        next(self._publication_index_counter)
                    )
                    self._reserved_cache_bytes += estimated_stage_bytes
            if cached_working_record:
                (
                    cached_filesystem_path,
                    converted_working_record,
                ) = cached_working_record
                resource_lease_stack.callback(
                    self._release_working_record,
                    source_lease_record,
                    output_port_identifier,
                    converted_working_record,
                )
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
                    self._reserved_cache_bytes -= estimated_stage_bytes
                    estimated_stage_bytes = 0
                    if (
                        self.node_states_by_identifier.get(
                            (
                                source_lease_record.node_result_reference.target_canvas_identifier,
                                source_lease_record.node_result_reference.canvas_node_identifier,
                            )
                        )
                        is not source_lease_record.node_cache_state
                    ):
                        raise RuntimeError("Node removed during calculation")
                    cached_working_record = self._acquire_working_record(source_lease_record)
                    if cached_working_record:
                        (
                            cached_filesystem_path,
                            converted_working_record,
                        ) = cached_working_record
                    else:
                        self._ensure_cache_capacity(
                            source_lease_record.node_cache_state,
                            stored_output_bytes,
                            has_staged_output=True,
                        )
                        cached_filesystem_path = source_lease_record.node_cache_state.node_working_file_store.publish_working_file(
                            working_stage_path,
                            source_lease_record.cached_version_record.result_publication_generation,
                            output_port_identifier,
                        )
                        converted_working_record = ConvertedWorkingFileRecord(stored_output_bytes, active_reader_count=1)
                        source_lease_record.cached_version_record.converted_files_by_port[output_port_identifier] = converted_working_record
                        converted_working_record.is_stale_working_file = (
                            source_lease_record.node_cache_state.current_versions_by_kind.get(source_lease_record.leaf_publication_kind)
                            is not source_lease_record.cached_version_record
                        )
                        self.used_cache_bytes += stored_output_bytes
                    resource_lease_stack.callback(
                        self._release_working_record,
                        source_lease_record,
                        output_port_identifier,
                        converted_working_record,
                    )
            finally:
                with self.state_condition_lock:
                    self._reserved_cache_bytes -= estimated_stage_bytes
                    source_lease_record.node_cache_state.node_working_file_store.remove_working_stage(working_stage_path)
            yield inspected_working_frame._replace(working_filesystem_path=cached_filesystem_path)

    def _mark_working_reference_stale(self, node_result_reference: PublishedNodeReference) -> None:
        """Invalidate any stale working file reachable from a failed source lease.

        Args:
            node_result_reference: Published reference whose conversion is invalidated.
        """
        with self.state_condition_lock:
            try:
                (
                    node_cache_state,
                    _,
                    cached_version_record,
                    leaf_node_result_reference,
                    _,
                ) = self._resolve_leaf_reference(node_result_reference, is_formal_publication=False)
            except (KeyError, OSError, RuntimeError, ValueError):
                return
            converted_working_record = cached_version_record.converted_files_by_port.get(leaf_node_result_reference.output_port_identifier)
            if converted_working_record is not None:
                converted_working_record.is_stale_working_file = True
                if not converted_working_record.active_reader_count:
                    self._remove_working_file(
                        node_cache_state,
                        cached_version_record,
                        leaf_node_result_reference.output_port_identifier,
                        converted_working_record,
                    )

    def _release_working_record(
        self,
        pinned_source_lease_record: PinnedSourceLeaseRecord,
        output_port_identifier: str,
        converted_working_record: ConvertedWorkingFileRecord,
    ) -> None:
        """Release one working-file reader and remove the file after its last lease.

        Args:
            pinned_source_lease_record: Pinned source lease owning the conversion.
            output_port_identifier: Port name identifying the working file.
            converted_working_record: Working-file record whose reader is released.
        """
        with self.state_condition_lock:
            converted_working_record.active_reader_count -= 1
            if converted_working_record.is_stale_working_file and not converted_working_record.active_reader_count:
                self._remove_working_file(
                    pinned_source_lease_record.node_cache_state,
                    pinned_source_lease_record.cached_version_record,
                    output_port_identifier,
                    converted_working_record,
                )
