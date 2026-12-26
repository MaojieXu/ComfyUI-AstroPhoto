"""Check loopback deployment checks and request access authorization."""

import pytest
from aiohttp.test_utils import make_mocked_request

from astrophoto.api.middleware.security import (
    BrowserTargetKind,
    RequestAccessPolicy,
    check_http_request_access,
    is_loopback_address,
    is_trusted_local_deployment,
)
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError


@pytest.mark.parametrize("peer_address_text", ["localhost", "127.0.0.1", "::1", "::ffff:127.0.0.1"])
def test_loopback_address_classification_accepts_loopback_forms(peer_address_text):
    """Recognize localhost and loopback IPv4 or IPv6 address forms."""
    assert is_loopback_address(peer_address_text)


def test_single_user_loopback_deployment():
    """Accept one trusted single-user loopback-only host deployment."""
    assert is_trusted_local_deployment(
        "::1, 127.0.0.1",
        is_multi_user_deployment=False,
        configured_cors_header=None,
    )


@pytest.mark.parametrize(
    "listen_address_text,is_multi_user_deployment,configured_cors_header",
    [
        ("", False, None),
        ("127.0.0.1,0.0.0.0", False, None),
        ("::1", True, None),
        ("localhost", False, "*"),
    ],
)
def test_deployment_rejects_exposed_or_multi_user_hosts(
    listen_address_text,
    is_multi_user_deployment,
    configured_cors_header,
):
    """Reject exposed listeners, multi-user hosts, and configured CORS headers."""
    assert not is_trusted_local_deployment(
        listen_address_text,
        is_multi_user_deployment=is_multi_user_deployment,
        configured_cors_header=configured_cors_header,
    )


@pytest.mark.parametrize(
    "request_header_values",
    [
        {"Host": "example.org"},
        {"Host": "127.0.0.1:99999"},
        {"Host": "[::1]extra"},
        {"Origin": "http://other"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Forwarded": "for=localhost"},
        {"X-Forwarded-Host": "localhost"},
        {"Origin": "null"},
    ],
)
def test_local_marker_does_not_override_request_origin(request_header_values):
    """Reject local markers when request host, origin, or forwarding headers are unsafe."""
    incoming_http_request = make_mocked_request(
        "GET",
        "/",
        headers={
            "Host": "localhost",
            "X-AstroPhoto-Local": "1",
            **request_header_values,
        },
    ).clone(remote="127.0.0.1")
    with pytest.raises(AstroPhotoError):
        check_http_request_access(
            incoming_http_request,
            RequestAccessPolicy.STORAGE,
            is_trusted_local_host=True,
            application_runtime_id="runtime",
        )


@pytest.mark.parametrize(
    "remote_address_text,is_trusted_local_host",
    [("192.0.2.1", True), ("127.0.0.1", False)],
)
def test_agent_requires_both_peer_and_deployment_trust(remote_address_text, is_trusted_local_host):
    """Require both loopback peer and trusted local deployment for agent access."""
    incoming_http_request = make_mocked_request("GET", "/", headers={"Host": "localhost", "X-AstroPhoto-Agent": "1"}).clone(
        remote=remote_address_text
    )
    with pytest.raises(AstroPhotoError):
        check_http_request_access(
            incoming_http_request,
            RequestAccessPolicy.CANVAS_AGENT,
            is_trusted_local_host=is_trusted_local_host,
            application_runtime_id="runtime",
        )


@pytest.mark.parametrize(
    "request_header_values",
    [
        {"Origin": "http://localhost", "X-AstroPhoto-Agent": "1"},
        {"Sec-Fetch-Site": "same-origin"},
    ],
)
def test_canvas_socket_requires_browser_origin_without_agent_marker(request_header_values):
    """Require a matching Origin even when the browser reports a same-origin fetch."""
    incoming_http_request = make_mocked_request("GET", "/", headers={"Host": "localhost", **request_header_values}).clone(
        remote="127.0.0.1"
    )
    with pytest.raises(AstroPhotoError) as denied_request_error:
        check_http_request_access(
            incoming_http_request, RequestAccessPolicy.CANVAS_SOCKET, is_trusted_local_host=True, application_runtime_id="runtime"
        )
    assert denied_request_error.value.application_error_code == ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION


def test_browser_target_rejects_even_an_inactive_agent_header():
    """Reject any agent header when targeting a browser-only route."""
    incoming_http_request = make_mocked_request(
        "GET", "/", headers={"Host": "localhost", "X-AstroPhoto-Local": "1", "X-AstroPhoto-Agent": "0"}
    ).clone(remote="127.0.0.1")
    with pytest.raises(AstroPhotoError) as denied_request_error:
        check_http_request_access(
            incoming_http_request,
            RequestAccessPolicy.LOCAL,
            is_trusted_local_host=True,
            application_runtime_id="runtime",
            target_kind_requirement=BrowserTargetKind.DISCOVERY,
        )
    assert denied_request_error.value.application_error_code == ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION
