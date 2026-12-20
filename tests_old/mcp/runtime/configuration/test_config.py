import pytest

from astrophoto.mcp.config import resolve_comfy_url


@pytest.mark.parametrize("url", ["", " ", "localhost:8188", "ftp://host", "http:///", "http://host:0",
                                  "http://host:65536", "http://host:abc", "http://user:password@host",
                                  "http://host/path?q=1", "http://host/#anchor", "http://ho st", "http://host\\path"])
def test_invalid_urls(url):
    with pytest.raises(ValueError):
        resolve_comfy_url(url)


def test_ipv6_and_proxy_path():
    assert resolve_comfy_url(" http://[::1]:8188/proxy/comfy ") == "http://[::1]:8188/proxy/comfy/"
