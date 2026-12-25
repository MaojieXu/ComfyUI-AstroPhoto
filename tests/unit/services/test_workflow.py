"""Unit behavior of the WorkflowBridge queue and page selection."""

from concurrent.futures import ThreadPoolExecutor
from queue import Queue

from astrophoto.schemas.workflow import CloseWorkflowCommand, WorkflowPageSelector, WorkflowReplyDocument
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
    sent_workflow_messages = []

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
            sent_workflow_messages.append(workflow_request_payload["operation"])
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
        assigned_canvas_id = workflow_client_bridge.dispatch_workflow_request(
            "list_canvas", WorkflowPageSelector()
        ).result_payload_mapping["workflows"][0]["canvas_id"]
        return workflow_client_bridge, assigned_canvas_id

    previous_workflow_bridge, previous_canvas_id = start_workflow_bridge(7)
    previous_workflow_bridge.register_workflow_client("second")
    previous_page_id = previous_workflow_bridge.dispatch_workflow_request(
        "list_canvas", WorkflowPageSelector()
    ).result_payload_mapping["clients"][0]
    previous_workflow_bridge.close_workflow_bridge()

    current_workflow_bridge, assigned_canvas_id = start_workflow_bridge(8)
    sent_workflow_messages.clear()
    assert (
        current_workflow_bridge.dispatch_workflow_request(
            "list_canvas", WorkflowPageSelector(client_id=previous_page_id)
        ).failure_message_text
        == "SELECT_CLIENT"
    )
    assert (
        current_workflow_bridge.dispatch_workflow_request(
            "close_workflow",
            CloseWorkflowCommand(canvas_id=previous_canvas_id, discard_changes=True),
        ).failure_message_text
        == "CANVAS_NOT_FOUND"
    )
    assert not sent_workflow_messages
    assert current_workflow_bridge.dispatch_workflow_request(
        "list_canvas", WorkflowPageSelector()
    ).result_payload_mapping["workflows"] == [{"canvas_id": assigned_canvas_id}]


def test_timeout_never_replays(monkeypatch):
    monkeypatch.setattr("astrophoto.services.workflow.WORKFLOW_TIMEOUT_SECONDS", 0)
    sent_workflow_messages = []
    workflow_client_bridge = WorkflowClientRouterService(
        lambda workflow_event_name, workflow_request_payload, workflow_client_id: sent_workflow_messages.append(workflow_request_payload),
        lambda workflow_client_id: True,
    )
    workflow_client_bridge.register_workflow_client("a")
    assert (
        workflow_client_bridge.dispatch_workflow_request(
            "create_workflow", WorkflowPageSelector()
        ).failure_message_text
        == "RESULT_UNCONFIRMED"
    )
    assert len(sent_workflow_messages) == 1
