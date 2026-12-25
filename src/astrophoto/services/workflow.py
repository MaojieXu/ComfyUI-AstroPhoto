"""Route MCP worker calls to exactly one live ComfyUI client."""

from collections.abc import Callable
from concurrent.futures import Future
from itertools import count
from secrets import randbits
from threading import Lock

from ..schemas.schema_models import ProtocolInputModel
from ..schemas.workflow import WorkflowCallResult, WorkflowReplyDocument

WORKFLOW_TIMEOUT_SECONDS = 15


class WorkflowClientRouterService:
    """Route workflow requests and scope public canvas identifiers to one host lifetime."""

    def __init__(
        self, workflow_send_callback: Callable[[str, dict[str, object], str], None], client_online_predicate: Callable[[str], bool]
    ) -> None:
        """Prepare the client and request registries for one host lifetime.

        Args:
            workflow_send_callback: Host transport for a single addressed message.
            client_online_predicate: Predicate for a live frontend connection.
        """
        self._workflow_send_callback = workflow_send_callback
        self._client_online_predicate = client_online_predicate
        self._page_ids_by_client: dict[str, int] = {}
        # Avoid replaying the same public page and canvas numbers after a host restart.
        self._public_identifier_sequence = count(1 + randbits(26))
        self._canvas_bindings_by_id: dict[int, tuple[str, int]] = {}
        self._request_id_sequence = count(1)
        self._pending_requests_by_id: dict[int, tuple[str, Future[WorkflowCallResult]]] = {}
        self._workflow_state_lock = Lock()
        self._is_bridge_closed = False

    def register_workflow_client(self, workflow_client_id: str) -> None:
        """Assign a page identifier to a connected client exactly once.

        Args:
            workflow_client_id: Host transport identifier for this page.
        """
        with self._workflow_state_lock:
            if (
                not self._is_bridge_closed
                and self._client_online_predicate(workflow_client_id)
                and workflow_client_id not in self._page_ids_by_client
            ):
                self._page_ids_by_client[workflow_client_id] = next(self._public_identifier_sequence)

    def _project_canvas_identifiers(
        self,
        target_client_id: str,
        workflow_operation_name: str,
        workflow_call_result: WorkflowCallResult,
    ) -> WorkflowCallResult:
        # Keep host graph JSON opaque. Only the tab summaries carry bridge IDs.
        """Translate canvas identifiers while leaving the graph payload opaque.

        Args:
            target_client_id: Owner of the native identifiers.
            workflow_operation_name: Operation that determines the response shape.
            workflow_call_result: Reply received from the selected frontend.
        """
        if not workflow_call_result.is_call_successful:
            return workflow_call_result
        workflow_response_payload = workflow_call_result.result_payload_mapping
        canvas_summary_rows = (
            workflow_response_payload.get("workflows") if workflow_operation_name == "list_canvas" else [workflow_response_payload]
        )
        if not isinstance(canvas_summary_rows, list):
            return workflow_call_result
        public_ids_by_canvas = {
            native_canvas_id: public_canvas_id
            for public_canvas_id, (registered_client_id, native_canvas_id) in self._canvas_bindings_by_id.items()
            if registered_client_id == target_client_id
        }
        canvas_identifier_field = "closed" if workflow_operation_name == "close_workflow" else "canvas_id"
        for canvas_summary_record in canvas_summary_rows:
            if not isinstance(canvas_summary_record, dict):
                continue
            native_canvas_id = canvas_summary_record.get(canvas_identifier_field)
            if type(native_canvas_id) is not int:
                continue
            public_canvas_id = public_ids_by_canvas.pop(native_canvas_id, None)
            if public_canvas_id is None:
                public_canvas_id = next(self._public_identifier_sequence)
                self._canvas_bindings_by_id[public_canvas_id] = (target_client_id, native_canvas_id)
            canvas_summary_record[canvas_identifier_field] = public_canvas_id
            if canvas_identifier_field == "closed":
                self._canvas_bindings_by_id.pop(public_canvas_id)
        if workflow_operation_name == "list_canvas":
            for stale_canvas_id in public_ids_by_canvas.values():
                del self._canvas_bindings_by_id[stale_canvas_id]
        return workflow_call_result

    def receive_workflow_reply(self, client_workflow_reply: WorkflowReplyDocument) -> None:
        """Accept a reply only from the client that owns the outstanding request.

        Args:
            client_workflow_reply: Validated reply with request and client identities.
        """
        with self._workflow_state_lock:
            pending_workflow_request = self._pending_requests_by_id.get(client_workflow_reply.workflow_request_id)
            if (
                pending_workflow_request
                and pending_workflow_request[0] == client_workflow_reply.browser_client_identifier
                and not pending_workflow_request[1].done()
            ):
                pending_workflow_request[1].set_result(client_workflow_reply.workflow_call_result)

    def dispatch_workflow_request(
        self,
        workflow_operation_name: str,
        workflow_request_model: ProtocolInputModel,
    ) -> WorkflowCallResult:
        """Dispatch once and report an unknown outcome when the client times out.

        Args:
            workflow_operation_name: Requested workflow command.
            workflow_request_model: Validated arguments including optional page selection.
        """
        workflow_request_arguments = workflow_request_model.model_dump(mode="json", by_alias=True, exclude_unset=True)
        selected_page_id = workflow_request_arguments.pop("client_id", None)
        workflow_reply_future: Future[WorkflowCallResult] = Future()
        with self._workflow_state_lock:
            for registered_client_id in list(self._page_ids_by_client):
                if not self._client_online_predicate(registered_client_id):
                    del self._page_ids_by_client[registered_client_id]
                    self._canvas_bindings_by_id = {
                        known_canvas_id: known_canvas_binding
                        for known_canvas_id, known_canvas_binding in self._canvas_bindings_by_id.items()
                        if known_canvas_binding[0] != registered_client_id
                    }
            if self._is_bridge_closed or not self._page_ids_by_client:
                return WorkflowCallResult(is_call_successful=False, failure_message_text="FRONTEND_OFFLINE")
            if selected_page_id is None and len(self._page_ids_by_client) == 1:
                selected_page_id = next(iter(self._page_ids_by_client.values()))
            target_client_id = next(
                (
                    registered_client_id
                    for registered_client_id, known_page_id in self._page_ids_by_client.items()
                    if known_page_id == selected_page_id
                ),
                None,
            )
            if target_client_id is None:
                return WorkflowCallResult(
                    is_call_successful=False,
                    failure_message_text="SELECT_CLIENT",
                    result_payload_mapping={"clients": list(self._page_ids_by_client.values())},
                )
            if "canvas_id" in workflow_request_arguments:
                target_canvas_binding = self._canvas_bindings_by_id.get(workflow_request_arguments["canvas_id"])
                if target_canvas_binding is None or target_canvas_binding[0] != target_client_id:
                    return WorkflowCallResult(is_call_successful=False, failure_message_text="CANVAS_NOT_FOUND")
                workflow_request_arguments["canvas_id"] = target_canvas_binding[1]
            workflow_request_id = next(self._request_id_sequence)
            self._pending_requests_by_id[workflow_request_id] = (target_client_id, workflow_reply_future)
        try:
            self._workflow_send_callback(
                "astrophoto.workflow",
                {"request_id": workflow_request_id, "operation": workflow_operation_name, "arguments": workflow_request_arguments},
                target_client_id,
            )
            workflow_call_result = workflow_reply_future.result(timeout=WORKFLOW_TIMEOUT_SECONDS)
            with self._workflow_state_lock:
                return self._project_canvas_identifiers(target_client_id, workflow_operation_name, workflow_call_result)
        except TimeoutError:
            return WorkflowCallResult(is_call_successful=False, failure_message_text="RESULT_UNCONFIRMED")
        finally:
            with self._workflow_state_lock:
                del self._pending_requests_by_id[workflow_request_id]

    def close_workflow_bridge(self) -> None:
        """Stop new requests and unblock pending callers without replaying writes."""
        with self._workflow_state_lock:
            self._is_bridge_closed = True
            for _, workflow_reply_future in self._pending_requests_by_id.values():
                if not workflow_reply_future.done():
                    workflow_reply_future.set_result(
                        WorkflowCallResult(is_call_successful=False, failure_message_text="RESULT_UNCONFIRMED")
                    )
