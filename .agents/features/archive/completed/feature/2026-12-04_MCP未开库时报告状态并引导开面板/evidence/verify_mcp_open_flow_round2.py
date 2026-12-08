"""Round 2: real host + real Streamable HTTP client with session trace."""

import asyncio
import datetime
import hashlib
import json
import os
import sys
from importlib.metadata import version

import fastmcp
import httpx
import httpx2
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

HOST = os.environ.get("VERIFY_HOST", "http://127.0.0.1:8188")
MCP = "http://127.0.0.1:8765/mcp"
PANEL = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


def session_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()[:12] if value else None


class RecordingTransport(httpx2.AsyncBaseTransport):
    def __init__(self):
        self.inner = httpx2.AsyncHTTPTransport()
        self.records = []

    async def handle_async_request(self, request):
        response = await self.inner.handle_async_request(request)
        self.records.append({
            "method": request.method, "path": request.url.path, "status": response.status_code,
            "request_session": session_hash(request.headers.get("mcp-session-id")),
            "response_session": session_hash(response.headers.get("mcp-session-id")),
        })
        return response

    async def aclose(self):
        await self.inner.aclose()


def factory(**kwargs):
    kwargs.setdefault("timeout", httpx2.Timeout(30.0, read=300.0))
    return httpx2.AsyncClient(transport=RECORDING, **kwargs)


RECORDING = RecordingTransport()


async def main(output):
    trace = []

    def note(step, **data):
        trace.append({"at": stamp(), "step": step, **data})

    async with Client(StreamableHttpTransport(MCP, httpx_client_factory=factory), mode="legacy") as client:
        protocol = client.protocol_version
        note("initialize", protocol=protocol,
             session=session_hash(client.transport.get_session_id()))
        connected = await client.call_tool("connect", {"role": "open-flow-verification"})
        note("connect", result=connected.data, session=session_hash(client.transport.get_session_id()))

        before = await client.call_tool("connection_status", {})
        note("connection_status before open", result=before.structured_content,
             session=session_hash(client.transport.get_session_id()))
        if before.structured_content.get("storage_status") != "not_open":
            raise SystemExit("RACE: the library was already open before the first query")

        blocked = await client.call_tool("library_list", {}, raise_on_error=False)
        note("library_list before open", is_error=blocked.is_error,
             error=blocked.content[0].text if blocked.is_error else None,
             session=session_hash(client.transport.get_session_id()))
        if not blocked.is_error or "INSTANCE_UNAVAILABLE" not in blocked.content[0].text \
                or "Open the AstroPhoto panel" not in blocked.content[0].text:
            raise SystemExit("MISMATCH: library_list did not report the known not_open phase")

        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as http:
            opened = await http.post(f"{HOST}/astrophoto/v1/storage/open", headers=PANEL, json={})
            note("panel open request", status=opened.status_code, body_status=opened.json().get("status"),
                 request_id=opened.json().get("request_id"))
            if opened.status_code != 202:
                raise SystemExit(f"RACE: panel open did not start a new attempt ({opened.status_code})")
            transitions, phase = [], None
            for _ in range(240):
                lifecycle = await http.get(f"{HOST}/astrophoto/v1/storage/lifecycle", headers=PANEL)
                phase = lifecycle.json()["status"]
                if not transitions or transitions[-1] != phase:
                    transitions.append(phase)
                if phase in {"ready", "waiting_user"}:
                    break
                await asyncio.sleep(0.25)
            note("storage lifecycle", transitions=transitions, final=phase)

        after = await client.call_tool("connection_status", {})
        note("connection_status after open", result=after.structured_content,
             session=session_hash(client.transport.get_session_id()))

        listed = await client.call_tool("library_list", {})
        note("library_list after open", result=listed.data,
             session=session_hash(client.transport.get_session_id()))

    evidence = {
        "mcp_endpoint": MCP,
        "host": HOST,
        "client": {"mode": "legacy", "protocol": protocol},
        "client_versions": {"fastmcp": fastmcp.__version__, "httpx": httpx.__version__,
                            "httpx2": version("httpx2")},
        "session_ids": {"request": sorted({item["request_session"] for item in RECORDING.records
                                           if item["request_session"]}),
                        "response": sorted({item["response_session"] for item in RECORDING.records
                                            if item["response_session"]})},
        "mcp_http_requests": RECORDING.records,
        "trace": trace,
    }
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(evidence, handle, ensure_ascii=False, indent=2)
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


asyncio.run(main(sys.argv[1]))
