"""Verify host node registration contracts with independent software catalogs."""

import importlib
import sys
from dataclasses import replace
from types import ModuleType, SimpleNamespace

import pytest
from tests.support.nodes.examples import SDK_SOURCE_DEFINITION
from tests.support.nodes.resources import build_file_source_node

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.nodes import (
    ExternalProgramDefinition,
    LocalizedTextValue,
    SoftwareBundleDefinition,
)
from astrophoto.schemas.software import SoftwareEnablementChange
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.services.software import SoftwareRegistryService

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


def test_load_nodes_always_installs_software_and_keeps_core_resources_independent(
    host_node_registry_loader,
    tmp_path,
    monkeypatch,
):
    core_software_bundle = SoftwareBundleDefinition(
        "core",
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
    external_software_bundle = replace(
        algorithm_software_bundle,
        registered_software_identifier="external_fixture",
        declared_node_definitions=(replace(SDK_SOURCE_DEFINITION, node_type_identifier="TestExternal"),),
        external_program_definition=ExternalProgramDefinition(
            download_location_url="https://example.invalid/",
            program_detection_callback=lambda: None,
            program_validation_callback=lambda candidate_program_path: ("not_found", None),
            program_creation_callback=lambda candidate_program_path: object(),
        ),
    )
    environment_settings_service = EnvironmentSettingsService(8188, tmp_path)
    software_registry_service = SoftwareRegistryService(environment_settings_service)
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=False,
        application_runtime_context=SimpleNamespace(is_trusted_local_host=True),
        software_registry_service=software_registry_service,
        registered_node_types=frozenset(),
    )

    loaded_host_node_classes = host_node_registry_loader(
        bound_application_stub,
        core_node_bundle=core_software_bundle,
        installed_software_bundles=(algorithm_software_bundle, external_software_bundle),
    )

    assert bound_application_stub.registered_node_types == {"TestCoreSource", "TestAlgorithm", "TestExternal"}
    software_catalog_snapshot = software_registry_service.build_software_snapshot()
    assert {
        software_package_record.registered_software_identifier: software_package_record.registered_node_identifiers
        for software_package_record in software_catalog_snapshot.software_package_records
    } == {
        "algorithm_fixture": ["TestAlgorithm"],
        "external_fixture": ["TestExternal"],
    }
    registered_host_nodes_by_name = {host_node_class.__name__: host_node_class for host_node_class in loaded_host_node_classes}
    assert set(registered_host_nodes_by_name) == {"TestCoreSource", "TestAlgorithm", "TestExternal", "PreviewTargetNodeAdapter"}
    assert registered_host_nodes_by_name["TestCoreSource"].validate_inputs() is True
    assert registered_host_nodes_by_name["TestAlgorithm"].validate_inputs() is True
    assert (
        registered_host_nodes_by_name["TestExternal"].validate_inputs()
        == "Software disabled or unavailable: external_fixture. Check Settings > Software."
    )
    environment_settings_service.runtime_settings_manager.set_software_enabled_state("algorithm_fixture", False, True, 0)
    disabled_software_message = "Software disabled or unavailable: algorithm_fixture. Check Settings > Software."
    monkeypatch.setitem(sys.modules, "comfy.model_management", SimpleNamespace(throw_exception_if_processing_interrupted=lambda: None))
    with pytest.raises(RuntimeError) as disabled_execution_error:
        registered_host_nodes_by_name["TestAlgorithm"].execute()
    assert str(disabled_execution_error.value) == disabled_software_message
    assert registered_host_nodes_by_name["TestAlgorithm"].validate_inputs() == disabled_software_message
    assert registered_host_nodes_by_name["TestCoreSource"].validate_inputs() is True
    with pytest.raises(AstroPhotoError) as rejected_core_toggle:
        software_registry_service.set_software_enabled("core", SoftwareEnablementChange(enabled=False, expected_revision=1))
    assert rejected_core_toggle.value.application_error_code == "RESOURCE_NOT_FOUND"
    monkeypatch.setattr(software_registry_service, "is_software_enabled", lambda _registered_software_bundle: False)
    assert registered_host_nodes_by_name["TestCoreSource"].validate_inputs() is True


@pytest.mark.parametrize(
    "is_external_program_ready",
    [False, True],
    ids=["unready", "ready"],
)
def test_image_demo_registers_native_nodes_only_when_external_program_is_ready(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    host_node_registry_loader,
    is_external_program_ready: bool,
):
    source_software_bundle = SoftwareBundleDefinition(
        "image_demo_source",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="DemoSource"),),
    )
    demo_executable_path = tmp_path / "program.exe"
    if is_external_program_ready:
        demo_executable_path.touch()
    siril_software_bundle = SoftwareBundleDefinition(
        "image_demo_siril",
        REGISTRY_FIXTURE_LABEL,
        REGISTRY_FIXTURE_DESCRIPTION,
        (replace(SDK_SOURCE_DEFINITION, node_type_identifier="DemoStretch"),),
        external_program_definition=ExternalProgramDefinition(
            download_location_url="https://example.invalid/",
            program_detection_callback=lambda: demo_executable_path,
            program_validation_callback=lambda candidate_program_path: (
                ("ready", "1.0") if candidate_program_path.is_file() else ("not_found", None)
            ),
            program_creation_callback=lambda candidate_program_path: object(),
        ),
    )
    software_registry_service = SoftwareRegistryService(None)
    bound_application_stub = SimpleNamespace(
        is_image_demo_enabled=True,
        software_registry_service=software_registry_service,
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

    assert set(software_registry_service.software_items_by_id) == {"image_demo_siril"}
    assert software_registry_service.software_items_by_id["image_demo_siril"].registered_node_identifiers == ["DemoStretch"]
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
