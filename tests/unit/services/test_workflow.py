"""Verify page routing, canvas ownership and delivery of workflow replies."""

from concurrent.futures import Future, ThreadPoolExecutor
from queue import Queue
from unittest.mock import patch

import pytest

from astrophoto.schemas.workflow import CloseWorkflowCommand, CreateWorkflowCommand, WorkflowPageSelector, WorkflowReplyDocument
from astrophoto.services.workflow import WorkflowClientRouterService


def test_route_only_to_one_online_page_and_match_reply():
    sent_message_queue = Queue()
    connected_client_ids = {"a", "b"}
    workflow_client_bridge = WorkflowClientRouterService(
        lambda workflow_event_name, workflow_request_payload, workflow_client_id: sent_message_queue.put(
            (workflow_request_payload, workflow_client_id)
        ),
        connected_client_ids.__contains__,
    )
    for workflow_client_id in sorted(connected_client_ids):
        workflow_client_bridge.register_workflow_client(workflow_client_id)
    page_selection_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    assert page_selection_result.failure_message_text == "SELECT_CLIENT"
    first_page_id, second_page_id = page_selection_result.result_payload_mapping["clients"]
    assert 0 < first_page_id < second_page_id
    assert sent_message_queue.empty()
    with ThreadPoolExecutor() as workflow_call_executor:
        pending_workflow_future = workflow_call_executor.submit(
            workflow_client_bridge.dispatch_workflow_request, "list_canvas", WorkflowPageSelector(client_id=first_page_id)
        )
        workflow_request_payload, workflow_client_id = sent_message_queue.get(timeout=2)
        assert workflow_client_id == "a" and workflow_request_payload["arguments"] == {}
        workflow_client_bridge.receive_workflow_reply(
            WorkflowReplyDocument.model_validate(
                {"client_id": "b", "request_id": workflow_request_payload["request_id"], "result": {"ok": True}}
            )
        )
        assert not pending_workflow_future.done()
        workflow_client_bridge.close_workflow_bridge()
        assert pending_workflow_future.result(timeout=1).failure_message_text == "RESULT_UNCONFIRMED"


def test_restart_rejects_old_page_and_canvas_before_dispatch(monkeypatch):
    host_identity_seeds = iter((100, 200))
    monkeypatch.setattr("astrophoto.services.workflow.randbits", lambda random_bit_count: next(host_identity_seeds))
    sent_operation_names = []

    def start_workflow_bridge(native_canvas_id):
        """Simulate a fresh page registration after a host restart.

        Args:
            native_canvas_id: Canvas identifier used internally by the client.
        """

        def send_workflow_message(workflow_event_name, workflow_request_payload, workflow_client_id):
            """Record one dispatch and return its canvas identifier.

            Args:
                workflow_event_name: Transport event name.
                workflow_request_payload: Command and request identifier.
                workflow_client_id: Client chosen by the bridge.
            """
            sent_operation_names.append(workflow_request_payload["operation"])
            workflow_reply_payload = {"ok": True, "data": {"workflows": [{"canvas_id": native_canvas_id}]}}
            workflow_client_bridge.receive_workflow_reply(
                WorkflowReplyDocument.model_validate(
                    {
                        "client_id": workflow_client_id,
                        "request_id": workflow_request_payload["request_id"],
                        "result": workflow_reply_payload,
                    }
                )
            )

        workflow_client_bridge = WorkflowClientRouterService(send_workflow_message, lambda workflow_client_id: True)
        workflow_client_bridge.register_workflow_client("page")
        canvas_list_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
        assigned_canvas_id = canvas_list_result.result_payload_mapping["workflows"][0]["canvas_id"]
        return workflow_client_bridge, assigned_canvas_id

    previous_workflow_bridge, previous_canvas_id = start_workflow_bridge(7)
    previous_workflow_bridge.register_workflow_client("second")
    page_selection_result = previous_workflow_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    previous_page_id = page_selection_result.result_payload_mapping["clients"][0]
    previous_workflow_bridge.close_workflow_bridge()

    current_workflow_bridge, assigned_canvas_id = start_workflow_bridge(8)
    sent_operation_names.clear()
    assert (
        current_workflow_bridge.dispatch_workflow_request(
            "list_canvas", WorkflowPageSelector(client_id=previous_page_id)
        ).failure_message_text
        == "SELECT_CLIENT"
    )
    assert (
        current_workflow_bridge.dispatch_workflow_request(
            "close_workflow",
            CloseWorkflowCommand(canvas_id=previous_canvas_id, expected_version=1, discard_changes=True),
        ).failure_message_text
        == "CANVAS_NOT_FOUND"
    )
    assert not sent_operation_names
    current_canvas_result = current_workflow_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    assert current_canvas_result.result_payload_mapping["workflows"] == [{"canvas_id": assigned_canvas_id}]


def test_canvas_bindings_follow_page_ownership_and_current_tab_list():
    """Keep identical native IDs isolated across pages, then expire closed and disconnected tabs."""
    connected_client_ids = {"left", "middle", "right"}
    native_canvas_ids = [7, 8]
    dispatched_client_ids = []

    def send_workflow_message(workflow_event_name, workflow_request_payload, workflow_client_id):
        """Reply with the native tab list or the closed tab of the addressed page.

        Args:
            workflow_event_name: Host event sent by the router.
            workflow_request_payload: Command with native page arguments.
            workflow_client_id: Browser connection that owns the tab.
        """
        assert workflow_event_name == "astrophoto.workflow"
        dispatched_client_ids.append(workflow_client_id)
        if workflow_request_payload["operation"] == "list_canvas":
            workflow_reply_data = {"workflows": [{"canvas_id": native_canvas_id} for native_canvas_id in native_canvas_ids]}
        else:
            assert workflow_request_payload["arguments"]["canvas_id"] == 7
            workflow_reply_data = {"closed": 7}
        workflow_client_bridge.receive_workflow_reply(
            WorkflowReplyDocument.model_validate(
                {
                    "client_id": workflow_client_id,
                    "request_id": workflow_request_payload["request_id"],
                    "result": {"ok": True, "data": workflow_reply_data},
                }
            )
        )

    workflow_client_bridge = WorkflowClientRouterService(send_workflow_message, connected_client_ids.__contains__)
    for workflow_client_id in sorted(connected_client_ids):
        workflow_client_bridge.register_workflow_client(workflow_client_id)
    page_selection_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    left_page_id, middle_page_id, right_page_id = page_selection_result.result_payload_mapping["clients"]

    def list_public_canvas_ids(selected_page_id):
        """List the public canvas IDs for one page.

        Args:
            selected_page_id: Public page number, or None for the only connected page.
        """
        canvas_list_result = workflow_client_bridge.dispatch_workflow_request(
            "list_canvas", WorkflowPageSelector(client_id=selected_page_id)
        )
        assert canvas_list_result.is_call_successful
        return [canvas_summary_record["canvas_id"] for canvas_summary_record in canvas_list_result.result_payload_mapping["workflows"]]

    def close_public_canvas(selected_page_id, public_canvas_id):
        """Try closing a public canvas in the selected page."""
        return workflow_client_bridge.dispatch_workflow_request(
            "close_workflow", CloseWorkflowCommand(client_id=selected_page_id, canvas_id=public_canvas_id, expected_version=1)
        )

    left_canvas_id, removed_canvas_id = list_public_canvas_ids(left_page_id)
    middle_canvas_id, _ = list_public_canvas_ids(middle_page_id)
    right_canvas_id, _ = list_public_canvas_ids(right_page_id)
    assert len({left_canvas_id, middle_canvas_id, right_canvas_id}) == 3
    assert close_public_canvas(middle_page_id, left_canvas_id).failure_message_text == "CANVAS_NOT_FOUND"
    native_canvas_ids.remove(8)
    assert list_public_canvas_ids(left_page_id) == [left_canvas_id]
    assert close_public_canvas(left_page_id, removed_canvas_id).failure_message_text == "CANVAS_NOT_FOUND"
    assert close_public_canvas(left_page_id, left_canvas_id).result_payload_mapping == {"closed": left_canvas_id, "client_id": left_page_id}
    assert close_public_canvas(left_page_id, left_canvas_id).failure_message_text == "CANVAS_NOT_FOUND"

    connected_client_ids.difference_update({"middle", "right"})
    (reopened_canvas_id,) = list_public_canvas_ids(None)
    assert reopened_canvas_id != left_canvas_id
    connected_client_ids.update({"middle", "right"})
    for reconnected_client_id in ("middle", "right"):
        workflow_client_bridge.register_workflow_client(reconnected_client_id)
    refreshed_page_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    _, reconnected_middle_page_id, reconnected_right_page_id = refreshed_page_result.result_payload_mapping["clients"]
    assert close_public_canvas(reconnected_middle_page_id, middle_canvas_id).failure_message_text == "CANVAS_NOT_FOUND"
    assert close_public_canvas(reconnected_right_page_id, right_canvas_id).failure_message_text == "CANVAS_NOT_FOUND"
    assert dispatched_client_ids == ["left", "middle", "right", "left", "left", "left"]


def test_failed_client_lookup_keeps_prior_disconnections():
    """Forget the first offline page even if a later transport check raises."""
    connected_client_ids = {"a", "b", "c"}

    def is_client_online(browser_client_id: str) -> bool:
        """Simulate a transport error after an earlier disconnection was observed.

        Args:
            browser_client_id: Connection currently checked by the router.
        """
        if browser_client_id == "b" and "a" not in connected_client_ids:
            raise ConnectionError("socket registry unavailable")
        return browser_client_id in connected_client_ids

    workflow_client_bridge = WorkflowClientRouterService(lambda *_: pytest.fail("Unexpected dispatch"), is_client_online)
    for workflow_client_id in sorted(connected_client_ids):
        workflow_client_bridge.register_workflow_client(workflow_client_id)
    initial_selection_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    connected_client_ids.remove("a")
    with pytest.raises(ConnectionError, match="socket registry unavailable"):
        workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    connected_client_ids.add("a")
    remaining_selection_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
    assert remaining_selection_result.result_payload_mapping["clients"] == initial_selection_result.result_payload_mapping["clients"][1:]


def test_rejected_workflow_requests_create_no_reply_waiters():
    """Do not allocate an outstanding reply for an offline, ambiguous or stale request."""
    workflow_client_bridge = WorkflowClientRouterService(lambda *_: None, lambda _: True)
    with patch("astrophoto.services.workflow.Future", wraps=Future) as reply_future_factory:
        offline_call_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
        assert offline_call_result.failure_message_text == "FRONTEND_OFFLINE"
        workflow_client_bridge.register_workflow_client("a")
        unknown_canvas_result = workflow_client_bridge.dispatch_workflow_request(
            "close_workflow", CloseWorkflowCommand(canvas_id=1, expected_version=1)
        )
        assert unknown_canvas_result.failure_message_text == "CANVAS_NOT_FOUND"
        workflow_client_bridge.register_workflow_client("b")
        page_selection_result = workflow_client_bridge.dispatch_workflow_request("list_canvas", WorkflowPageSelector())
        assert page_selection_result.failure_message_text == "SELECT_CLIENT"
        reply_future_factory.assert_not_called()


def test_timeout_never_replays(monkeypatch):
    monkeypatch.setattr("astrophoto.services.workflow.WORKFLOW_TIMEOUT_SECONDS", 0)
    sent_workflow_requests = []
    workflow_client_bridge = WorkflowClientRouterService(
        lambda workflow_event_name, workflow_request_payload, workflow_client_id: sent_workflow_requests.append(workflow_request_payload),
        lambda workflow_client_id: True,
    )
    workflow_client_bridge.register_workflow_client("a")
    creation_call_result = workflow_client_bridge.dispatch_workflow_request("create_workflow", CreateWorkflowCommand(name="M86"))
    assert creation_call_result.failure_message_text == "RESULT_UNCONFIRMED"
    assert len(sent_workflow_requests) == 1
    assert sent_workflow_requests[0]["arguments"] == {"name": "M86"}
