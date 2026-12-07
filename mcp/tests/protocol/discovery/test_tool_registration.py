import pytest

from astrophoto_mcp.tools.status import register_status


def test_duplicate_registration_fails(server):
    with pytest.raises(ValueError):
        register_status(server, "http://127.0.0.1:8188")
