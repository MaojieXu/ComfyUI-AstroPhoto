"""Handle the browser WebSocket without owning canvas command receipts."""

from uuid import uuid4

from aiohttp import WSMsgType, web

from ..system.runlog import record


class CanvasBridge:
    def __init__(self):
        self.pages = {}
        self.scoped_node_pages: set[str] = set()

    async def connect(self, request, read_reply, disconnect, *, max_message):
        page = web.WebSocketResponse(heartbeat=15, max_msg_size=max_message)
        session = str(uuid4())
        self.pages[session] = page
        try:
            await page.prepare(request)
            if request.query.get("scoped_nodes") == "2":
                self.scoped_node_pages.add(session)
            await page.send_json({"session_id": session})
            async for message in page:
                if message.type == WSMsgType.ERROR:
                    break
                if message.type != WSMsgType.TEXT:
                    continue
                try:
                    result = message.json()
                except (ValueError, RecursionError):
                    continue
                await read_reply(session, result, len(message.data.encode()))
            if page.exception() is not None or page.close_code == 1006:
                record("canvas.connection", "observed", source="host.api", outcome="failed",
                       stage="read_canvas_socket", reason_code="canvas_socket_error",
                       error_code="CANVAS_UNAVAILABLE", failure_role="primary",
                       attrs={"session_id": session, "close_code": page.close_code,
                              "missing_evidence": "peer_close_reason"})
        except Exception as exc:
            record("canvas.connection", "observed", source="host.api", outcome="failed",
                   stage="read_canvas_socket" if page.prepared else "establish_canvas_session",
                   reason_code="canvas_socket_error" if page.prepared else "canvas_handshake_failed",
                   error_code="CANVAS_UNAVAILABLE", failure_role="primary",
                   attrs={"session_id": session, "exception_type": type(exc).__name__})
            raise
        finally:
            self.pages.pop(session, None)
            self.scoped_node_pages.discard(session)
            await disconnect(session)
        return page
