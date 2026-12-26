"""Verify host node registration contracts with independent software catalogs."""

import importlib
import sys
from dataclasses import replace
from types import ModuleType, SimpleNamespace

import pytest
from tests.support.nodes.examples import SDK_SOURCE_DEFINITION
from tests.support.nodes.resources import build_file_source_node

from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
)

REGISTRY_FIXTURE_LABEL = LocalizedTextValue("Fixture", "Fixture")
REGISTRY_FIXTURE_DESCRIPTION = LocalizedTextValue("Independent test bundle.", "Independent test bundle.")


@pytest.fixture
def host_node_registry_loader(monkeypatch):
    """Import the registry with a minimal host API for the duration of this test.

    Args:
        monkeypatch: Pytest fixture used to install the host module double.
    """
    monkeypatch.setitem(sys.modules, "comfy_api.latest", SimpleNamespace(io=SimpleNamespace(ComfyNode=object)))
    from astrophoto.host.nodes.registry import load_host_node_types as load_registered_host_nodes

    return load_registered_host_nodes


class FakeSoftwareRegistryService:
    """Record installations and model availability independently of installed programs."""

    def __init__(self, *, ready_software_identifiers=(), disabled_software_identifiers=()):
        """Set up independent readiness and enablement state for this test.

        Args:
            ready_software_identifiers: External software identifiers reported available.
            disabled_software_identifiers: Non-external software identifiers reported disabled.
        """
        self.available_software_identifiers = set(ready_software_identifiers)
        self.disabled_software_identifiers = set(disabled_software_identifiers)
        self.software_items_by_id: dict[str, bool] = {}
        self.install_call_records = []

    def register_software_bundles(self, installed_software_bundles, registered_node_entries):
        """Capture the catalog installed by the host.

        Args:
            installed_software_bundles: Software bundles exposed to the host.
            registered_node_entries: Node registrations produced from those bundles.
        """
        self.install_call_records.append((installed_software_bundles, registered_node_entries))
        self.software_items_by_id.update(
            {software_feature_bundle.registered_software_identifier: True for software_feature_bundle in installed_software_bundles}
        )

    def is_software_enabled(self, software_feature_bundle):
        """Apply fixture readiness to external software and local preferences to other bundles.

        Args:
            software_feature_bundle: Software bundle whose enabled state is requested.
        """
        if software_feature_bundle.external_program_definition is not None:
            return software_feature_bundle.registered_software_identifier in self.available_software_identifiers
        if software_feature_bundle.registered_software_identifier in self.disabled_software_identifiers:
            return False
        return software_feature_bundle.is_enabled_by_default


def _build_external_bundle(node_type_identifier):
    """Construct a fixture with a controllable external program requirement.

    Args:
        node_type_identifier: Node type declared by the external software bundle.

    Returns:
        Software bundle requiring an external program.
    """
    return SoftwareBundleDefinition(
        "external_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier=node_type_identifier),),
        external_program_definition=ExternalProgramDefinition(
            download_location_url="https://example.invalid/",
            program_detection_callback=lambda: None,
            program_validation_callback=lambda candidate_program_path: ("not_found", None),
            program_creation_callback=lambda candidate_program_path: object(),
        ),
    )


def test_load_nodes_always_installs_software_and_keeps_core_resources_independent(
    host_node_registry_loader,
    monkeypatch,
):
    core_software_bundle = SoftwareBundleDefinition(
        "core_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (build_file_source_node("TestCoreSource"),),
    )
    algorithm_software_bundle = SoftwareBundleDefinition(
        "algorithm_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="TestAlgorithm"),),
    )
    external_software_bundle = _build_external_bundle("TestExternal")
    software_registry_double = FakeSoftwareRegistryService()
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=False,
        application_runtime_context=SimpleNamespace(is_trusted_local_host=True),
        software_registry_service=software_registry_double,
        registered_node_types=frozenset(),
    )

    loaded_host_node_classes = host_node_registry_loader(
        bound_application_stub,
        core_node_bundle=core_software_bundle,
        installed_software_bundles=(algorithm_software_bundle, external_software_bundle),
    )

    assert [host_node_class.__name__ for host_node_class in loaded_host_node_classes] == [
        "TestCoreSource",
        "PreviewTargetNodeAdapter",
        "TestAlgorithm",
        "TestExternal",
    ]
    assert bound_application_stub.registered_node_types == frozenset({"TestCoreSource", "TestAlgorithm", "TestExternal"})
    assert len(software_registry_double.install_call_records) == 1
    installed_software_bundles, registered_node_entries = software_registry_double.install_call_records[0]
    assert installed_software_bundles == (algorithm_software_bundle, external_software_bundle)
    assert [registered_node_entry.declared_node_definition.node_type_identifier for registered_node_entry in registered_node_entries] == [
        "TestAlgorithm",
        "TestExternal",
    ]
    registered_host_nodes_by_name = {host_node_class.__name__: host_node_class for host_node_class in loaded_host_node_classes}
    assert registered_host_nodes_by_name["TestCoreSource"].validate_inputs() is True
    assert registered_host_nodes_by_name["TestAlgorithm"].validate_inputs() is True
    assert (
        registered_host_nodes_by_name["TestExternal"].validate_inputs()
        == "Software disabled or unavailable: external_fixture. Check Settings > Software."
    )
    software_registry_double.disabled_software_identifiers.add("algorithm_fixture")
    disabled_software_message = "Software disabled or unavailable: algorithm_fixture. Check Settings > Software."
    monkeypatch.setitem(sys.modules, "comfy.model_management", SimpleNamespace(throw_exception_if_processing_interrupted=lambda: None))
    with pytest.raises(RuntimeError) as disabled_execution_error:
        registered_host_nodes_by_name["TestAlgorithm"].execute()
    assert str(disabled_execution_error.value) == disabled_software_message
    assert registered_host_nodes_by_name["TestAlgorithm"].validate_inputs() == disabled_software_message
    assert registered_host_nodes_by_name["TestCoreSource"].validate_inputs() is True


def test_duplicate_resource_id_fails_before_install(host_node_registry_loader):
    core_software_bundle = SoftwareBundleDefinition(
        "core_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (build_file_source_node("TestCoreSource"),),
    )
    duplicate_software_bundle = _build_external_bundle("TestCoreSource")
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=False,
        application_runtime_context=SimpleNamespace(is_trusted_local_host=True),
        software_registry_service=FakeSoftwareRegistryService(),
    )

    with pytest.raises(ValueError, match="TestCoreSource"):
        host_node_registry_loader(
            bound_application_stub,
            core_node_bundle=core_software_bundle,
            installed_software_bundles=(duplicate_software_bundle,),
        )

    assert bound_application_stub.software_registry_service.install_call_records == []


def test_load_nodes_omits_core_resources_and_preview_target_when_host_is_untrusted(
    host_node_registry_loader,
):
    core_software_bundle = SoftwareBundleDefinition(
        "core_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (build_file_source_node("TestCoreSource"),),
    )
    algorithm_software_bundle = SoftwareBundleDefinition(
        "algorithm_fixture",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="TestAlgorithm"),),
    )
    software_registry_double = FakeSoftwareRegistryService()
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=False,
        application_runtime_context=SimpleNamespace(is_trusted_local_host=False),
        software_registry_service=software_registry_double,
        registered_node_types=frozenset(),
    )

    loaded_host_node_classes = host_node_registry_loader(
        bound_application_stub,
        core_node_bundle=core_software_bundle,
        installed_software_bundles=(algorithm_software_bundle,),
    )

    assert [host_node_class.__name__ for host_node_class in loaded_host_node_classes] == ["TestAlgorithm"]
    assert bound_application_stub.registered_node_types == frozenset({"TestAlgorithm"})
    assert len(software_registry_double.install_call_records) == 1


@pytest.mark.parametrize(
    "is_external_program_ready",
    [False, True],
    ids=["unready", "ready"],
)
def test_image_demo_registers_native_nodes_only_when_external_program_is_ready(
    monkeypatch: pytest.MonkeyPatch,
    host_node_registry_loader,
    is_external_program_ready: bool,
):
    source_software_bundle = SoftwareBundleDefinition(
        "image_demo_source",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="DemoSource"),),
    )
    siril_software_bundle = SoftwareBundleDefinition(
        "image_demo_siril",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="DemoStretch"),),
        external_program_definition=ExternalProgramDefinition(
            download_location_url="https://example.invalid/",
            program_detection_callback=lambda: None,
            program_validation_callback=lambda candidate_program_path: ("not_found", None),
            program_creation_callback=lambda candidate_program_path: object(),
        ),
    )
    software_registry_double = FakeSoftwareRegistryService(
        ready_software_identifiers={"image_demo_siril"} if is_external_program_ready else ()
    )
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=True,
        software_registry_service=software_registry_double,
        registered_node_types=frozenset(),
    )
    image_demo_module = ModuleType("astrophoto_software.image_demo")
    image_demo_module.load_image_bundles = lambda: (
        source_software_bundle,
        siril_software_bundle,
    )
    astrophoto_software_package = importlib.import_module("astrophoto_software")
    monkeypatch.setitem(sys.modules, "astrophoto_software.image_demo", image_demo_module)
    monkeypatch.setattr(
        astrophoto_software_package,
        "image_demo",
        image_demo_module,
        raising=False,
    )

    loaded_host_node_classes = host_node_registry_loader(bound_application_stub)

    assert len(software_registry_double.install_call_records) == 1
    installed_software_bundles, registered_node_entries = software_registry_double.install_call_records[0]
    assert installed_software_bundles == (siril_software_bundle,)
    assert [registered_node_entry.declared_node_definition.node_type_identifier for registered_node_entry in registered_node_entries] == [
        "DemoSource",
        "DemoStretch",
    ]
    if is_external_program_ready:
        assert [host_node_class.__name__ for host_node_class in loaded_host_node_classes] == [
            "DemoSource",
            "DemoStretch",
            "PreviewTargetNodeAdapter",
        ]
        assert bound_application_stub.registered_node_types == frozenset({"DemoSource", "DemoStretch"})
    else:
        assert loaded_host_node_classes == ()
        assert bound_application_stub.registered_node_types == frozenset()
