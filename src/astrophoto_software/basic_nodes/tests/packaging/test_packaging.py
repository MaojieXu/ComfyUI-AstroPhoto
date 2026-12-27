"""Basic Nodes packaging keeps declarations and runtime resources in the Registry."""

from pathlib import Path

from scripts.release import allowed_file, contract_files, registry_files

from astrophoto.nodes import SoftwareBundleDefinition, register_software_bundles
from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
from astrophoto_software.core_nodes.bundle import CORE_RESOURCE_BUNDLE

PROJECT_ROOT_PATH = Path(__file__).resolve().parents[5]


def test_runtime_files_are_selected_and_tests_are_excluded():
    """Include runtime declarations in release contracts while excluding tests."""
    basic_nodes_root = PROJECT_ROOT_PATH / "src/astrophoto_software/basic_nodes"
    runtime_file_paths = set()
    for source_file_path in basic_nodes_root.rglob("*.py"):
        project_relative_path = source_file_path.relative_to(PROJECT_ROOT_PATH)
        if not {"tests", "docs", "__pycache__"}.intersection(project_relative_path.parts):
            runtime_file_paths.add(project_relative_path.as_posix())
    declaration_file_paths = {
        "src/astrophoto_software/basic_nodes/__init__.py",
        "src/astrophoto_software/basic_nodes/bundle.py",
        "src/astrophoto_software/basic_nodes/environment.py",
        "src/astrophoto_software/basic_nodes/registry.py",
    }
    selected_release_paths = set(registry_files(PROJECT_ROOT_PATH))
    selected_contract_paths = set(contract_files(PROJECT_ROOT_PATH))

    assert declaration_file_paths <= runtime_file_paths
    core_node_paths = {
        source_file_path.relative_to(PROJECT_ROOT_PATH).as_posix()
        for source_file_path in (PROJECT_ROOT_PATH / "src/astrophoto_software/core_nodes").rglob("*.py")
        if not {"tests", "__pycache__"}.intersection(source_file_path.relative_to(PROJECT_ROOT_PATH).parts)
    }
    assert core_node_paths <= selected_release_paths
    assert core_node_paths <= selected_contract_paths
    assert runtime_file_paths <= selected_release_paths
    assert runtime_file_paths <= selected_contract_paths
    assert not allowed_file("src/astrophoto_software/basic_nodes/tests/contract/test_bundle.py")
    assert not any(
        selected_release_path.startswith("src/astrophoto_software/basic_nodes/tests/") for selected_release_path in selected_release_paths
    )


def test_basic_nodes_entries_register_resources_and_nodes():
    """Register the resource bundle and Basic Nodes bundle under distinct IDs."""
    assert isinstance(CORE_RESOURCE_BUNDLE, SoftwareBundleDefinition)
    assert isinstance(BASIC_NODES_BUNDLE, SoftwareBundleDefinition)
    registered_node_entries = register_software_bundles(CORE_RESOURCE_BUNDLE, BASIC_NODES_BUNDLE)

    assert {
        registered_node_entry.software_bundle_definition.registered_software_identifier for registered_node_entry in registered_node_entries
    } == {"core", "basic_nodes"}
    assert "AstroPhotoFileSource" in {
        registered_node_entry.declared_node_definition.node_type_identifier for registered_node_entry in registered_node_entries
    }
