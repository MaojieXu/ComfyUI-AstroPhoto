"""Unit contracts for explicit MCP domain registration and catalog assembly."""

from types import SimpleNamespace

import pytest
from tests.support.mcp import build_sample_operation

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.operations import node_preview, workflow
from astrophoto.mcp.registry import build_domain_catalog


@pytest.mark.parametrize("workflow_domain_module", [workflow, node_preview])
def test_live_operations_recheck_host_trust_and_shutdown(workflow_domain_module):
    runtime_host_context = SimpleNamespace(is_trusted_local_host=True)
    application_runtime_stub = SimpleNamespace(
        application_runtime_context=runtime_host_context,
        workflow_router_service=None,
        is_image_demo_enabled=True,
        is_stopping_requests=False,
    )
    assert not workflow_domain_module.build_domain_operations(application_runtime_stub)
    application_runtime_stub.workflow_router_service = SimpleNamespace(dispatch_workflow_request=lambda *_: pytest.fail("Unexpected edit"))
    live_operation_definitions = workflow_domain_module.build_domain_operations(application_runtime_stub)
    assert live_operation_definitions
    for is_trusted_host, is_stopping_requests, is_expected_available in (
        (True, False, True),
        (False, False, False),
        (True, True, False),
    ):
        runtime_host_context.is_trusted_local_host = is_trusted_host
        application_runtime_stub.is_stopping_requests = is_stopping_requests
        for live_operation_definition in live_operation_definitions:
            assert live_operation_definition.operation_visibility_predicate() is is_expected_available
            assert live_operation_definition.operation_allowed_predicate() is is_expected_available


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
            build_domain_operations=lambda application_runtime_owner: (
                build_sample_operation(f"{provider_domain_name}_get", domain_owner_name),
            ),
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
