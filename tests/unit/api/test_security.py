import pytest
from aiohttp.test_utils import make_mocked_request

from astrophoto.api.middleware.security import AccessPolicy, authorize, loopback, trusted_deployment
from astrophoto.core.errors.exceptions import AstroPhotoError


@pytest.mark.parametrize("address", ["localhost", "127.0.0.1", "::1", "::ffff:127.0.0.1"])
def test_loopback_addresses(address):
    assert loopback(address)


def test_single_user_loopback_deployment():
    assert trusted_deployment("::1, 127.0.0.1", multi_user=False, enable_cors_header=None)


@pytest.mark.parametrize(
    "listen,multi,cors", [("", False, None), ("127.0.0.1,0.0.0.0", False, None), ("::1", True, None), ("localhost", False, "*")]
)
def test_deployment_rejects_exposed_or_multiuser_hosts(listen, multi, cors):
    assert not trusted_deployment(listen, multi_user=multi, enable_cors_header=cors)


@pytest.mark.parametrize(
    "headers",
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
def test_local_marker_does_not_override_request_origin(headers):
    request = make_mocked_request("GET", "/", headers={"Host": "localhost", "X-AstroPhoto-Local": "1", **headers}).clone(remote="127.0.0.1")
    with pytest.raises(AstroPhotoError):
        authorize(request, AccessPolicy.STORAGE, trusted_local=True, runtime_id="runtime")


@pytest.mark.parametrize("remote,trusted", [("192.0.2.1", True), ("127.0.0.1", False)])
def test_agent_requires_both_peer_and_deployment_trust(remote, trusted):
    request = make_mocked_request("GET", "/", headers={"Host": "localhost", "X-AstroPhoto-Agent": "1"}).clone(remote=remote)
    with pytest.raises(AstroPhotoError):
        authorize(request, AccessPolicy.CANVAS_AGENT, trusted_local=trusted, runtime_id="runtime")
