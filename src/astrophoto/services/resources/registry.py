"""Index live scalar ownership without retaining files, arrays or process handles."""

from datetime import UTC, datetime
from itertools import count
from threading import RLock
from uuid import UUID, uuid5

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...core.logging.resource_events import ResourceEventWriter
from ...schemas.resources import ResourceDetailsPage, ResourceDetailsQueryModel, ResourceTraceStatus


def _describe_execution_owner(execution_owner_key: str, resource_execution_id: int) -> dict:
    """Decode internal owner keys into public identifiers.

    Args:
        execution_owner_key: Task or node key.
        resource_execution_id: Runtime execution sequence.
    """
    execution_owner_attributes = {"execution_id":resource_execution_id}
    match execution_owner_key.split(":",2):
        case ["node",target_canvas_id,canvas_node_id] if target_canvas_id.isdecimal():
            execution_owner_attributes.update(canvas_id=int(target_canvas_id),node_id=canvas_node_id)
        case ["asset", media_asset_id] if media_asset_id.isdecimal():
            execution_owner_attributes.update(asset_id=int(media_asset_id))
        case ["operation",media_operation_id] if media_operation_id.isdecimal():
            execution_owner_attributes.update(operation_id=int(media_operation_id))
    return execution_owner_attributes


class RuntimeResourceRegistry:
    """Serialize scalar observations and snapshots for one application."""

    def __init__(self, application_runtime_id: str) -> None:
        """Create an empty runtime index.

        Args:
            application_runtime_id: Current application UUID.
        """
        self.resource_event_writer = ResourceEventWriter(application_runtime_id)
        self._resource_registry_lock = RLock()
        self._resource_identity_counter = count(1)
        self._runtime_resources_by_id: dict[int,dict] = {}
        self._process_ids_by_generation: dict[int,int] = {}

    def record_resource_event(self, resource_event_name: str, **resource_event_attributes: object) -> None:
        """Serialize budget events with lifecycle changes.

        Args:
            resource_event_name: Internal event key.
            resource_event_attributes: Scalar evidence.
        """
        with self._resource_registry_lock:
            self.resource_event_writer.record_resource_event(resource_event_name,**resource_event_attributes)

    def record_resource_change(self, execution_owner_key: str, resource_execution_id: int,
                               lifecycle_action_name: str, runtime_resource_attributes: dict) -> int:
        """Accept a confirmed transition without adopting the resource.

        Args:
            execution_owner_key: Stable node or operation key.
            resource_execution_id: Execution generation.
            lifecycle_action_name: Confirmed owner action.
            runtime_resource_attributes: Scalar identity, size and parent.
        """
        with self._resource_registry_lock:
            execution_owner_attributes = _describe_execution_owner(execution_owner_key,resource_execution_id)
            runtime_resource_id = runtime_resource_attributes.get("resource_id")
            if lifecycle_action_name == "create":
                runtime_resource_id = next(self._resource_identity_counter)
                runtime_resource_kind = runtime_resource_attributes["resource_kind"]
                if runtime_resource_kind == "process":
                    self._process_ids_by_generation[runtime_resource_attributes["process_execution_generation"]] = runtime_resource_id
                self._runtime_resources_by_id[runtime_resource_id] = dict(runtime_resource_attributes,**execution_owner_attributes,
                    resource_id=runtime_resource_id,resource_state="active",created_at=datetime.now(UTC).isoformat(),readers={})
                lifecycle_action_name = {"mmap":"map","memory":"allocate","process":"start"}.get(runtime_resource_kind,"create")
            runtime_resource_record = self._runtime_resources_by_id.get(runtime_resource_id)
            if not runtime_resource_record:
                return 0
            active_resource_readers = runtime_resource_record["readers"]
            resource_event_family = "process" if runtime_resource_record["resource_kind"] == "process" else "lifecycle"
            if lifecycle_action_name == "acquire":
                resource_borrow_id = next(self._resource_identity_counter)
                active_resource_readers[resource_borrow_id] = execution_owner_attributes
                self.record_resource_event("resource.borrow.acquire",resource_id=runtime_resource_id,borrow_id=resource_borrow_id,
                                           reader_count=len(active_resource_readers),**execution_owner_attributes)
                return resource_borrow_id
            if lifecycle_action_name == "return":
                resource_borrow_id = runtime_resource_attributes["borrow_id"]
                resource_borrower_attributes = active_resource_readers.pop(resource_borrow_id,None)
                if resource_borrower_attributes is None:
                    return 0
                self.record_resource_event("resource.borrow.release",resource_id=runtime_resource_id,borrow_id=resource_borrow_id,
                                           reader_count=len(active_resource_readers),**resource_borrower_attributes)
                if active_resource_readers or "pending_action" not in runtime_resource_record:
                    return resource_borrow_id
                lifecycle_action_name = runtime_resource_record.pop("pending_action")
            if lifecycle_action_name in ("release","unmap","delete","exit","handoff"):
                if active_resource_readers:
                    runtime_resource_record.update(pending_action=lifecycle_action_name,resource_state="retiring")
                    return runtime_resource_id
                del self._runtime_resources_by_id[runtime_resource_id]
                if runtime_resource_record["resource_kind"]=="process":
                    self._process_ids_by_generation.pop(runtime_resource_record["process_execution_generation"],None)
            elif lifecycle_action_name in ("idle","busy","publish","cleanup_failed","ready","write_complete"):
                runtime_resource_record["resource_state"] = lifecycle_action_name
                if lifecycle_action_name=="cleanup_failed":
                    resource_event_family="diagnostic"
                    write_fallback_message(f"stage=resource_cleanup resource_id={runtime_resource_id}")
                if lifecycle_action_name=="busy":
                    for owner_field_name in ("canvas_id","node_id","operation_id","asset_id"):
                        runtime_resource_record.pop(owner_field_name,None)
                    runtime_resource_record.update(execution_owner_attributes)
            runtime_resource_record["last_used_at"]=datetime.now(UTC).isoformat()
            self.record_resource_event(f"resource.{resource_event_family}.{lifecycle_action_name}",**runtime_resource_record)
            return runtime_resource_id

    def update_process_state(self, process_execution_generation: int, execution_owner_key: str,
                             resource_execution_id: int, managed_process_state: str) -> None:
        """Ignore late completion once another request owns the session.

        Args:
            process_execution_generation: Child group identity.
            execution_owner_key: Task or node key.
            resource_execution_id: Lease sequence.
            managed_process_state: Confirmed transition.
        """
        with self._resource_registry_lock:
            runtime_resource_id = self._process_ids_by_generation.get(process_execution_generation)
            if runtime_resource_id and (managed_process_state!="idle" or self._runtime_resources_by_id[runtime_resource_id]["execution_id"]==resource_execution_id):
                self.record_resource_change(execution_owner_key,resource_execution_id,managed_process_state,{"resource_id":runtime_resource_id})

    def update_process_samples(self, private_bytes_by_generation: dict[int,int]) -> None:
        """Attach measurements without adding them twice.

        Args:
            private_bytes_by_generation: Child group measurements.
        """
        with self._resource_registry_lock:
            for process_execution_generation,runtime_resource_id in self._process_ids_by_generation.items():
                self._runtime_resources_by_id[runtime_resource_id]["allocated_bytes"]=private_bytes_by_generation.get(process_execution_generation)

    def _read_trace_status(self) -> ResourceTraceStatus:
        """Expose diagnostic health independently of live registration."""
        return ResourceTraceStatus(enabled=self.resource_event_writer.is_tracing_enabled,available=self.resource_event_writer.is_writer_available,
                                   dropped_event_count=self.resource_event_writer.dropped_event_count)

    def set_resource_tracing(self, is_tracing_enabled: bool) -> ResourceTraceStatus:
        """Record a baseline before streaming subsequent changes.

        Args:
            is_tracing_enabled: Temporary choice for this application.
        """
        with self._resource_registry_lock:
            if self.resource_event_writer.is_tracing_enabled != is_tracing_enabled:
                if is_tracing_enabled:
                    self.resource_event_writer.is_tracing_enabled=True
                    for runtime_resource_record in self._runtime_resources_by_id.values():
                        self.record_resource_event("resource.diagnostic.baseline",**runtime_resource_record,reader_count=len(runtime_resource_record["readers"]))
                        for resource_borrow_id,resource_borrower_attributes in runtime_resource_record["readers"].items():
                            self.record_resource_event("resource.diagnostic.baseline",resource_id=runtime_resource_record["resource_id"],
                                borrow_id=resource_borrow_id,**resource_borrower_attributes)
                else:
                    self.record_resource_event("resource.diagnostic.stop")
                    self.resource_event_writer.is_tracing_enabled=False
            return self._read_trace_status()

    def read_resource_details(self, resource_details_query: ResourceDetailsQueryModel) -> ResourceDetailsPage:
        """Read a bounded window without accessing pixel storage.

        Args:
            resource_details_query: Validated selectors and page size.
        """
        application_runtime_id = self.resource_event_writer.application_runtime_id
        resource_page_cursor = resource_details_query.resource_page_cursor
        resource_view_kind = resource_details_query.resource_view_kind
        selected_resource_kinds = {"memory": ("memory", "mmap"), "disk": ("disk", "temporary_file"), "process": ("process",)}[resource_view_kind]
        resource_query_filters = resource_details_query.model_dump(
            by_alias=True, exclude_none=True, exclude={"resource_view_kind", "resource_page_item_count", "resource_page_cursor"}
        )
        page_scope_id = uuid5(UUID(application_runtime_id), f"{resource_view_kind}:{resource_query_filters}").hex
        page_after_id = 0
        page_upper_id = None
        if resource_page_cursor:
            cursor_scope_id, upper_id_text, after_id_text = resource_page_cursor.split(":")
            if cursor_scope_id != page_scope_id:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            page_after_id = int(after_id_text)
            page_upper_id = int(upper_id_text)
        matching_resource_items = []
        next_resource_cursor = None
        with self._resource_registry_lock:
            if page_upper_id is None:
                page_upper_id = next(reversed(self._runtime_resources_by_id), 0)
                if resource_details_query.runtime_resource_id:
                    selected_resource_record = self._runtime_resources_by_id.get(resource_details_query.runtime_resource_id)
                    if selected_resource_record:
                        page_upper_id = next(reversed(selected_resource_record["readers"]), 0)
            for runtime_resource_id, runtime_resource_record in self._runtime_resources_by_id.items():
                if not resource_details_query.runtime_resource_id and not page_after_id < runtime_resource_id <= page_upper_id:
                    continue
                if runtime_resource_record["resource_kind"] not in selected_resource_kinds:
                    continue
                if any(runtime_resource_record.get(filter_field_name) != filter_field_value for filter_field_name, filter_field_value in resource_query_filters.items()):
                    continue
                if len(matching_resource_items) == resource_details_query.resource_page_item_count:
                    next_resource_cursor = f"{page_scope_id}:{page_upper_id}:{matching_resource_items[-1]['resource_id']}"
                    break
                active_resource_readers = runtime_resource_record["readers"]
                selected_reader_records = []
                if resource_details_query.runtime_resource_id:
                    for resource_borrow_id, resource_reader_attributes in active_resource_readers.items():
                        if not page_after_id < resource_borrow_id <= page_upper_id:
                            continue
                        if len(selected_reader_records) == resource_details_query.resource_page_item_count:
                            next_resource_cursor = f"{page_scope_id}:{page_upper_id}:{selected_reader_records[-1]['borrow_id']}"
                            break
                        selected_reader_records.append(dict(resource_reader_attributes, borrow_id=resource_borrow_id))
                matching_resource_items.append(dict(runtime_resource_record, reader_count=len(active_resource_readers), readers=selected_reader_records))
            return ResourceDetailsPage(runtime_id=application_runtime_id,snapshot_sequence=self.resource_event_writer.resource_event_sequence,
                sampled_at=datetime.now(UTC).isoformat(),items=matching_resource_items,next_cursor=next_resource_cursor,diagnostics=self._read_trace_status())

    def close_resource_registry(self) -> None:
        """Report remaining ownership without claiming disk deletion."""
        with self._resource_registry_lock:
            for runtime_resource_record in self._runtime_resources_by_id.values():
                self.record_resource_event("resource.diagnostic.interrupted",**runtime_resource_record)
            self._runtime_resources_by_id.clear()
            self._process_ids_by_generation.clear()
            self.set_resource_tracing(False)
        self.resource_event_writer.close_event_writer()
