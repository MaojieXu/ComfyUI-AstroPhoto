"""Shared HTTPX transport and request surface for public API consumers."""

from contextlib import asynccontextmanager
import logging
import re
from time import monotonic

import httpx
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ..config import HTTP_TIMEOUT
from ..protocol.pagination import page_with_cursor, prepare_query
from ..runtime.runlog import record_request, trace_headers
from .contracts import OpaquePage
from .errors import HostTransportError, http_error

PREFIX = "astrophoto/v1/"
INSTANCE_HEADER = "X-AstroPhoto-Instance-ID"
RUNTIME_HEADER = "X-AstroPhoto-Runtime-ID"


class _PrivateRouteFilter(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        redacted = re.sub(r'(/astrophoto-instance/)[^/\s]+/', r'\1[redacted]/', message)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


_httpx_logger = logging.getLogger('httpx')
if not any(isinstance(item, _PrivateRouteFilter) for item in _httpx_logger.filters):
    _httpx_logger.addFilter(_PrivateRouteFilter())


class HTTPSession:
    def __init__(self, transport=None, *, host_instance_id=None, route_prefix=None):
        self.transport = transport
        self.host_instance_id = host_instance_id
        self.route_prefix = route_prefix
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

    def route(self, path):
        return self.session.route_prefix.lstrip("/") + path if self.session.route_prefix else path

    def verify_runtime(self, response):
        identity = self.session.host_instance_id
        if identity is not None and response.headers.get(RUNTIME_HEADER) != identity:
            raise HostTransportError("TARGET_INSTANCE_MISMATCH: host identity not confirmed; "
                                     "a write may be unconfirmed, query the original host before retrying")

    async def get(self, path, *, timeout=HTTP_TIMEOUT):
        identity = self.session.host_instance_id
        if identity is not None and not path.startswith(PREFIX):
            raise HostTransportError("TARGET_INSTANCE_MISMATCH: native host endpoint cannot confirm identity")
        async with self.session.session() as client:
            headers = {RUNTIME_HEADER: identity, "X-AstroPhoto-Agent": "1"} if identity is not None else None
            response = await self.send(client, "GET", self.base_url, self.route(path), headers=headers, timeout=timeout)
            self.verify_runtime(response)
            return response

    async def _response(self, method, path, *, params=None, body=None, expected_instance=None):
        headers = {"X-Astrophoto-Agent": "1"}
        if self.session.host_instance_id is not None:
            headers[RUNTIME_HEADER] = self.session.host_instance_id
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
                if self.session.host_instance_id is not None and method.upper() not in {"GET", "HEAD", "OPTIONS"}:
                    probe = await self.send(client, "GET", base_url, self.route(PREFIX + "status"), headers=headers, timeout=1.0)
                    self.verify_runtime(probe)
                    probe.raise_for_status()
                response = await self.send(client, method, base_url, self.route(path), params=params, body=body, headers=headers)
                self.verify_runtime(response)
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

    async def request_runtime_object(self, method, route, *, body=None, timeout=2.0):
        """Call a read-only diagnostic route bound to the built-in host runtime."""
        identity = self.session.host_instance_id
        if identity is None:
            raise ToolError("INSTANCE_UNAVAILABLE: diagnostics require the built-in AstroPhoto host")
        headers = {RUNTIME_HEADER: identity, "X-AstroPhoto-Agent": "1"}
        try:
            async with self.session.session() as client:
                response = await self.send(client, method, self.base_url, self.route(PREFIX + route),
                                           body=body, headers=headers, timeout=timeout)
        except httpx.TimeoutException:
            raise HostTransportError("TIMEOUT: the AstroPhoto host did not answer the diagnostic request") from None
        except httpx.HTTPError:
            raise HostTransportError("NETWORK_ERROR: the AstroPhoto host could not be reached") from None
        self.verify_runtime(response)
        if response.status_code >= 400:
            raise self._http_error(response)
        return self.json_object(response)

    async def request_object(self, method, route, *, params=None, body=None, expected_instance=None):
        response = await self._response(method, PREFIX + route, params=params, body=body,
                                        expected_instance=expected_instance)
        return self.json_object(response)


class PublicAPI(PublicHTTP):
    """A public API group with one route namespace and one page contract."""

    prefix = ''
    page_error = 'AstroPhoto returned an unexpected page'

    def route_path(self, route):
        return self.prefix + route

    async def call(self, method, route, *, params=None, body=None, expected_instance=None):
        response = await self._response(method, PREFIX + self.route_path(route), params=params, body=body,
                                        expected_instance=expected_instance)
        return self.json_object(response)

    async def page(self, route, params, cursor, limit, *, body=None, expected_instance=None):
        scope = [route, params, body]
        query = prepare_query(params, limit, cursor, scope)
        result = await self.call('POST' if body is not None else 'GET', route, params=query, body=body,
                                 expected_instance=expected_instance)
        validate_page(result, self.page_error)
        return page_with_cursor(result, scope)

    async def update(self, route, row, changes, *, expected_instance=None):
        if not changes:
            raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
        return await self.call("PATCH", route, body={"revision": row["revision"], **changes},
                               expected_instance=expected_instance)


def validate_page(payload, message):
    try:
        OpaquePage.model_validate(payload)
    except ValidationError:
        raise ToolError('INVALID_RESPONSE: ' + message) from None
