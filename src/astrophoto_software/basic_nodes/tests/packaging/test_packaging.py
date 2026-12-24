"""Basic Nodes packaging keeps declarations and runtime resources in the Registry."""

from pathlib import Path

from scripts.release import allowed_file, contract_files, registry_files

from astrophoto.nodes import SoftwareBundle, register
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes

ROOT = Path(__file__).resolve().parents[5]


def test_runtime_files_are_selected_and_tests_are_excluded():
    runtime = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src/astrophoto_software/basic_nodes").rglob("*.py")
        if not {"tests", "docs", "__pycache__"} & set(path.relative_to(ROOT).parts)
    }
    declarations = {
        "src/astrophoto_software/basic_nodes/__init__.py",
        "src/astrophoto_software/basic_nodes/bundle.py",
        "src/astrophoto_software/basic_nodes/environment.py",
        "src/astrophoto_software/basic_nodes/registry.py",
        "src/astrophoto_software/basic_nodes/nodes/resources/bundle.py",
    }
    selected = set(registry_files(ROOT))
    expected = set(contract_files(ROOT))

    assert declarations <= runtime
    assert runtime <= selected
    assert runtime <= expected
    assert not allowed_file("src/astrophoto_software/basic_nodes/tests/contract/test_bundle.py")
    assert not any(name.startswith("src/astrophoto_software/basic_nodes/tests/") for name in selected)


def test_basic_nodes_entries_register_resources_and_nodes():
    assert isinstance(core_nodes, SoftwareBundle)
    assert isinstance(BasicNodesBundle, SoftwareBundle)
    registered = register(core_nodes, BasicNodesBundle)

    assert {entry.bundle.id for entry in registered} == {"core", "basic_nodes"}
    assert "AstroPhotoFileSource" in {entry.node.node_id for entry in registered}
