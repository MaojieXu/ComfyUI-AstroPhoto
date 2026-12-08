import pytest

from astrophoto_mcp.discovery import register_discovery


def test_duplicate_registration_fails(server):
    with pytest.raises(ValueError):
        register_discovery(server, server.local_provider.transforms[0])
