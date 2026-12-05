"""Shared HTTPX transport for independently packaged public API consumers."""

from contextlib import asynccontextmanager
from time import monotonic

import httpx
from fastmcp.exceptions import ToolError

from ..config import HTTP_TIMEOUT
from ..runtime.runlog import record_request, trace_headers
from .errors import HostTransportError, http_error

PREFIX = "astrophoto/v1/"
INSTANCE_HEADER = "X-AstroPhoto-Instance-ID"


class HTTPSession:
    def __init__(self, transport=None):
        self.transport = transport
        self.client = None

    @asynccontextmanager
    async def lifespan(self, _server=None):
        async with self.session() as client:
            self.client = client
            try:
                yield
            finally:
                self.client = None

    @asynccontextmanager
    async def session(self):
        if self.client is not None:
            yield self.client
        else:
            async with httpx.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False) as client:
                yield client


class PublicHTTP:
    _http_error = staticmethod(http_error)

    def __init__(self, base_url, transport=None, *, session=None):
        self.base_url = base_url
        self.transport = transport
        self.session = session if session is not None else HTTPSession(transport)

    @staticmethod
    async def send(client, method, base_url, path, *, params=None, body=None, headers=None, timeout=HTTP_TIMEOUT):
        base = httpx.URL(base_url.rstrip("/") + "/")
        relative = httpx.URL(path)
        if not relative.is_relative_url or relative.raw_path.startswith(b"/"):
            raise ToolError("INVALID_REQUEST: AstroPhoto clients require a relative public route")
        url = base.join(relative)
        try:
            request = client.build_request(method, url, params=params, json=body,
                                           headers={**(headers or {}), **trace_headers()}, timeout=timeout)
        except (ValueError, TypeError, RecursionError):
            raise ToolError("INVALID_REQUEST: AstroPhoto requires serializable JSON fields") from None
        # Session pooling spans multiple ports on localhost. Business requests
        # use the instance header and must never inherit a host's session cookies.
        if "Cookie" in request.headers:
            del request.headers["Cookie"]
        started = monotonic()
        record_request("started", method)
        try:
            response = await client.send(request)
        except httpx.TimeoutException:
            record_request("finished", method, started=started, error="TIMEOUT")
            raise
        except httpx.HTTPError:
            record_request("finished", method, started=started, error="NETWORK_ERROR")
            raise
        record_request("finished", method, started=started, status=response.status_code,
                       request_id=response.headers.get("X-Request-ID"))
        return response

    async def get(self, path, *, timeout=HTTP_TIMEOUT):
        async with self.session.session() as client:
            return await self.send(client, "GET", self.base_url, path, timeout=timeout)

    async def _response(self, method, path, *, params=None, body=None, expected_instance=None):
        headers = {"X-AstroPhoto-Agent": "1"}
        binding = self.instance_key()
        if isinstance(binding, tuple):
            base_url, identity = binding
            if expected_instance is not None and identity != expected_instance:
                raise ToolError("TARGET_INSTANCE_MISMATCH: selected AstroPhoto instance changed")
            headers[INSTANCE_HEADER] = identity
        else:
            base_url = binding
            if expected_instance is not None:
                headers[INSTANCE_HEADER] = expected_instance
        try:
            async with self.session.session() as client:
                response = await self.send(client, method, base_url, path, params=params, body=body, headers=headers)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise self._http_error(exc.response) from None
        except httpx.TimeoutException:
            raise HostTransportError("TIMEOUT: AstroPhoto did not respond in time") from None
        except httpx.HTTPError:
            raise HostTransportError("NETWORK_ERROR: AstroPhoto could not be reached") from None
        return response

    def instance_key(self):
        return self.base_url if isinstance(self.base_url, str) else self.base_url.binding()

    @staticmethod
    def json_object(response):
        try:
            payload = response.json()
        except (ValueError, RecursionError):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected host response")
        return payload

    async def request_object(self, method, route, *, params=None, body=None, expected_instance=None):
        response = await self._response(method, PREFIX + route, params=params, body=body,
                                        expected_instance=expected_instance)
        return self.json_object(response)
