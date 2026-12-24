"""Unit behavior of the WorkflowBridge queue and page selection."""

from concurrent.futures import ThreadPoolExecutor
from queue import Queue

from astrophoto.schemas.workflow import Close, Page, Reply
from astrophoto.services.workflow import WorkflowBridge


def test_route_only_to_one_online_page_and_match_reply():
    sent = Queue()
    online = {"a", "b"}
    bridge = WorkflowBridge(lambda event, msg, sid: sent.put((msg, sid)), online.__contains__)
    for sid in sorted(online):
        bridge.register(sid)
    selection = bridge.call("list_canvas", Page())
    assert selection.error == "SELECT_CLIENT"
    first, second = selection.data["clients"]
    assert 0 < first < second
    assert sent.empty()
    with ThreadPoolExecutor() as worker:
        pending = worker.submit(bridge.call, "list_canvas", Page(client_id=first))
        msg, sid = sent.get(timeout=2)
        assert sid == "a" and msg["arguments"] == {}
        bridge.reply(Reply.model_validate({"client_id": "b", "request_id": msg["request_id"], "result": {"ok": True}}))
        assert not pending.done()
        bridge.close()
        assert pending.result(timeout=1).error == "RESULT_UNCONFIRMED"


def test_restart_rejects_old_page_and_canvas_before_dispatch(monkeypatch):
    starts = iter((100, 200))
    monkeypatch.setattr("astrophoto.services.workflow.randbits", lambda bits: next(starts))
    sent = []

    def start(native):
        """Start a fresh workflow binding for the simulated page."""

        def send(event, message, sid):
            """Record dispatches to the simulated page."""
            sent.append(message["operation"])
            result = {"ok": True, "data": {"workflows": [{"canvas_id": native}]}}
            bridge.reply(Reply.model_validate({"client_id": sid, "request_id": message["request_id"], "result": result}))

        bridge = WorkflowBridge(send, lambda sid: True)
        bridge.register("page")
        canvas = bridge.call("list_canvas", Page()).data["workflows"][0]["canvas_id"]
        return bridge, canvas

    old, old_canvas = start(7)
    old.register("second")
    old_page = old.call("list_canvas", Page()).data["clients"][0]
    old.close()

    current, canvas = start(8)
    sent.clear()
    assert current.call("list_canvas", Page(client_id=old_page)).error == "SELECT_CLIENT"
    assert current.call("close_workflow", Close(canvas_id=old_canvas, discard_changes=True)).error == "CANVAS_NOT_FOUND"
    assert not sent
    assert current.call("list_canvas", Page()).data["workflows"] == [{"canvas_id": canvas}]


def test_timeout_never_replays(monkeypatch):
    monkeypatch.setattr("astrophoto.services.workflow.WORKFLOW_TIMEOUT_SECONDS", 0)
    sent = []
    bridge = WorkflowBridge(lambda event, msg, sid: sent.append(msg), lambda sid: True)
    bridge.register("a")
    assert bridge.call("create_workflow", Page()).error == "RESULT_UNCONFIRMED"
    assert len(sent) == 1
