"""Handle the browser WebSocket without owning canvas command receipts."""

from uuid import uuid4

from aiohttp import WSMsgType, web


class CanvasBridge:
    def __init__(self):
        self.pages = {}

    async def connect(self, request, read_reply, disconnect, *, max_message):
        page = web.WebSocketResponse(heartbeat=15, max_msg_size=max_message)
        session = str(uuid4())
        self.pages[session] = page
        try:
            await page.prepare(request)
            await page.send_json({"session_id": session})
            async for message in page:
                if message.type != WSMsgType.TEXT:
                    continue
                try:
                    result = message.json()
                except (ValueError, RecursionError):
                    continue
                await read_reply(session, result, len(message.data.encode()))
        finally:
            self.pages.pop(session, None)
            await disconnect(session)
        return page
