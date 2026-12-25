"""Siril packaging includes adapter and i18n resources without the future template."""

from pathlib import Path

from scripts.release import allowed_file, contract_files, registry_files

from astrophoto.nodes import SoftwareBundleDefinition, register_software_bundles
from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[5]
EXCLUDED_STRETCH_TEMPLATE_PATH = (
    "src/astrophoto_software/siril/nodes/stretch/auto_stretch.py"
)
EXCLUDED_STRETCH_TEMPLATE_RESOURCES = {
    "src/astrophoto_software/siril/i18n/en/stretch/auto_stretch.json",
    "src/astrophoto_software/siril/i18n/zh-CN/stretch/auto_stretch.json",
}


def test_runtime_and_i18n_resources_are_selected_but_future_template_and_docs_are_excluded():
    """Select runtime and i18n files while excluding the future template and docs."""
    siril_software_path = REPOSITORY_ROOT_PATH / "src/astrophoto_software/siril"
    runtime_python_paths = {
        runtime_file_path.relative_to(REPOSITORY_ROOT_PATH).as_posix()
        for runtime_file_path in siril_software_path.rglob("*.py")
        if not {"tests", "docs", "__pycache__"}
        & set(runtime_file_path.relative_to(REPOSITORY_ROOT_PATH).parts)
    }
    runtime_python_paths.discard(EXCLUDED_STRETCH_TEMPLATE_PATH)
    adapter_python_paths = {
        adapter_file_path.relative_to(REPOSITORY_ROOT_PATH).as_posix()
        for adapter_file_path in (siril_software_path / "adapter").glob("*.py")
    }
    i18n_resource_paths = {
        resource_file_path.relative_to(REPOSITORY_ROOT_PATH).as_posix()
        for resource_file_path in (siril_software_path / "i18n").rglob("*.json")
    }
    packaged_resource_paths = (
        i18n_resource_paths - EXCLUDED_STRETCH_TEMPLATE_RESOURCES
    )
    selected_release_files = set(registry_files(REPOSITORY_ROOT_PATH))
    expected_contract_files = set(contract_files(REPOSITORY_ROOT_PATH))

    assert adapter_python_paths and adapter_python_paths <= runtime_python_paths
    assert i18n_resource_paths and all(
        (REPOSITORY_ROOT_PATH / i18n_resource_path).stat().st_size > 0
        for i18n_resource_path in i18n_resource_paths
    )
    assert runtime_python_paths <= selected_release_files
    assert runtime_python_paths <= expected_contract_files
    assert packaged_resource_paths <= selected_release_files
    assert packaged_resource_paths <= expected_contract_files
    assert allowed_file(EXCLUDED_STRETCH_TEMPLATE_PATH) is False
    assert EXCLUDED_STRETCH_TEMPLATE_PATH not in selected_release_files
    assert EXCLUDED_STRETCH_TEMPLATE_PATH not in expected_contract_files
    assert EXCLUDED_STRETCH_TEMPLATE_RESOURCES.isdisjoint(selected_release_files)
    assert EXCLUDED_STRETCH_TEMPLATE_RESOURCES.isdisjoint(expected_contract_files)
    assert all(
        not allowed_file(excluded_resource_name)
        for excluded_resource_name in EXCLUDED_STRETCH_TEMPLATE_RESOURCES
    )
    assert not allowed_file("src/astrophoto_software/siril/docs/README.md")
    assert not allowed_file(
        "src/astrophoto_software/siril/tests/performance/architecture_probe.py"
    )
    assert not any(
        selected_release_file.startswith(
            (
                "src/astrophoto_software/siril/docs/",
                "src/astrophoto_software/siril/tests/",
            )
        )
        for selected_release_file in selected_release_files
    )


def test_siril_bundle_registers_without_launching_cli():
    """Register the Siril bundle and confirm every entry uses that bundle."""
    assert isinstance(SIRIL_SOFTWARE_BUNDLE, SoftwareBundleDefinition)
    registered_node_entries = register_software_bundles(SIRIL_SOFTWARE_BUNDLE)

    assert SIRIL_SOFTWARE_BUNDLE.registered_software_identifier == "siril"
    assert registered_node_entries and all(
        registered_node_entry.software_bundle_definition is SIRIL_SOFTWARE_BUNDLE
        for registered_node_entry in registered_node_entries
    )
