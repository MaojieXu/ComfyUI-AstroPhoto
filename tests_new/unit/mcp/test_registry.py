from types import SimpleNamespace

import pytest
from tests_new.support.mcp import sample_operation

from astrophoto_new.app import Application
from astrophoto_new.core.config import AppSettings
from astrophoto_new.mcp.registry import assemble


def test_explicit_domains_validate_ownership_without_opening_storage(tmp_path):
    app = Application(AppSettings(extension_id="test", version="test", data_home=tmp_path), trusted_local=True)

    def domain(key, owner):
        return SimpleNamespace(CATEGORY=key, DESCRIPTION=key, operations=lambda app: (sample_operation(f"{key}_get", owner),))

    a, b = domain("a", "a"), domain("b", "b")
    catalog = assemble(app, (a, b))
    assert [c["name"] for c in catalog.available()] == ["a", "b"]
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="duplicate category"):
        assemble(app, (a, a))
    with pytest.raises(ValueError, match="another category"):
        assemble(app, (a, domain("b", "a")))
