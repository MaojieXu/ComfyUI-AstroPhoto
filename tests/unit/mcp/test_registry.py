"""Unit contracts for explicit MCP domain registration and catalog assembly."""

from types import SimpleNamespace

import pytest
from tests.support.mcp import build_sample_operation

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.registry import build_domain_catalog


def test_explicit_domains_validate_ownership_without_opening_storage(tmp_path):
    application_runtime_owner = AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=tmp_path),
        is_trusted_local_host=True,
    )

    def build_domain_provider(provider_domain_name, domain_owner_name):
        """Build one synthetic MCP domain provider for catalog ownership tests."""
        return SimpleNamespace(
            OPERATION_CATEGORY_NAME=provider_domain_name,
            OPERATION_DESCRIPTION_TEXT=provider_domain_name,
            build_domain_operations=lambda application_runtime_owner: (build_sample_operation(f"{provider_domain_name}_get", domain_owner_name),),
        )

    first_domain_provider = build_domain_provider("a", "a")
    second_domain_provider = build_domain_provider("b", "b")
    public_operation_catalog = build_domain_catalog(
        application_runtime_owner,
        (first_domain_provider, second_domain_provider),
    )
    assert [
        category_description_record["name"] for category_description_record in public_operation_catalog.list_available_categories()
    ] == ["a", "b"]
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="duplicate category"):
        build_domain_catalog(
            application_runtime_owner,
            (first_domain_provider, first_domain_provider),
        )
    with pytest.raises(ValueError, match="another category"):
        build_domain_catalog(
            application_runtime_owner,
            (first_domain_provider, build_domain_provider("b", "a")),
        )
