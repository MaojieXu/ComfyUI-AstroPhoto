"""Verify host node registration contracts with independent software catalogs."""

import importlib
import sys
from dataclasses import replace
from types import ModuleType, SimpleNamespace

import pytest
from tests.support.nodes.examples import source
from tests.support.nodes.resources import file_source

from astrophoto.nodes import ExternalProgram, SoftwareBundle, Text

LABEL = Text("Fixture", "Fixture")
DESCRIPTION = Text("Independent test bundle.", "Independent test bundle.")


@pytest.fixture
def load_nodes(monkeypatch):
    """Import the registry with a minimal host API for the duration of this test."""
    monkeypatch.setitem(sys.modules, "comfy_api.latest", SimpleNamespace(io=SimpleNamespace(ComfyNode=object)))
    from astrophoto.host.nodes.registry import load_nodes as load

    return load


class _Software:
    """Record installations and model availability independently of installed programs."""

    def __init__(self, *, ready=(), disabled=()):
        """Set up independent readiness and enablement state for this test."""
        self.ready = set(ready)
        self.disabled = set(disabled)
        self.items: dict[str, bool] = {}
        self.install_calls = []

    def register_software_bundles(self, installed_software_bundles, registered_node_entries):
        """Capture the catalog installed by the host.

        Args:
            installed_software_bundles: Software bundles exposed to the host.
            registered_node_entries: Node registrations produced from those bundles.
        """
        self.install_calls.append((installed_software_bundles, registered_node_entries))
        self.items.update({software_feature_bundle.id: True for software_feature_bundle in installed_software_bundles})

    def is_software_enabled(self, software_feature_bundle):
        """Apply fixture readiness to external software and local preferences to other bundles.

        Args:
            software_feature_bundle: Software bundle whose enabled state is requested.
        """
        if software_feature_bundle.external is not None:
            return software_feature_bundle.id in self.ready
        if software_feature_bundle.id in self.disabled:
            return False
        return software_feature_bundle.enabled_by_default


def _external(node_id):
    """Construct a fixture with a controllable external program requirement."""
    return SoftwareBundle(
        "external_fixture",
        LABEL,
        DESCRIPTION,
        (replace(source, node_id=node_id),),
        external=ExternalProgram(
            download_url="https://example.invalid/",
            detect=lambda: None,
            validate=lambda path: ("not_found", None),
            create=lambda path: object(),
        ),
    )


def test_load_nodes_always_installs_software_and_keeps_core_resources_independent(load_nodes):
    core = SoftwareBundle("core_fixture", LABEL, DESCRIPTION, (file_source("TestCoreSource"),))
    algorithm = SoftwareBundle("algorithm_fixture", LABEL, DESCRIPTION, (replace(source, node_id="TestAlgorithm"),))
    external = _external("TestExternal")
    software = _Software()
    app = SimpleNamespace(
        image_demo=False,
        runtime=SimpleNamespace(trusted_local=True),
        software=software,
        node_types=frozenset(),
    )

    nodes = load_nodes(app, core_bundle=core, installed_bundles=(algorithm, external))

    assert [node.__name__ for node in nodes] == [
        "TestCoreSource",
        "PreviewTarget",
        "TestAlgorithm",
        "TestExternal",
    ]
    assert app.node_types == frozenset({"TestCoreSource", "TestAlgorithm", "TestExternal"})
    assert len(software.install_calls) == 1
    bundles, entries = software.install_calls[0]
    assert bundles == (algorithm, external)
    assert [entry.node.node_id for entry in entries] == ["TestAlgorithm", "TestExternal"]
    by_name = {node.__name__: node for node in nodes}
    assert by_name["TestCoreSource"].validate_inputs() is True
    assert by_name["TestAlgorithm"].validate_inputs() is True
    assert by_name["TestExternal"].validate_inputs() == "Software disabled or unavailable: external_fixture. Check Settings > Software."
    software.disabled.add("algorithm_fixture")
    assert by_name["TestAlgorithm"].validate_inputs() == "Software disabled or unavailable: algorithm_fixture. Check Settings > Software."
    assert by_name["TestCoreSource"].validate_inputs() is True


def test_duplicate_resource_id_fails_before_install(load_nodes):
    core = SoftwareBundle("core_fixture", LABEL, DESCRIPTION, (file_source("TestCoreSource"),))
    duplicate = _external("TestCoreSource")
    app = SimpleNamespace(image_demo=False, runtime=SimpleNamespace(trusted_local=True), software=_Software())

    with pytest.raises(ValueError, match="TestCoreSource"):
        load_nodes(app, core_bundle=core, installed_bundles=(duplicate,))

    assert app.software.install_calls == []


def test_load_nodes_omits_core_resources_and_preview_target_when_host_is_untrusted(load_nodes):
    core = SoftwareBundle("core_fixture", LABEL, DESCRIPTION, (file_source("TestCoreSource"),))
    algorithm = SoftwareBundle("algorithm_fixture", LABEL, DESCRIPTION, (replace(source, node_id="TestAlgorithm"),))
    software = _Software()
    app = SimpleNamespace(
        image_demo=False,
        runtime=SimpleNamespace(trusted_local=False),
        software=software,
        node_types=frozenset(),
    )

    nodes = load_nodes(app, core_bundle=core, installed_bundles=(algorithm,))

    assert [node.__name__ for node in nodes] == ["TestAlgorithm"]
    assert app.node_types == frozenset({"TestAlgorithm"})
    assert len(software.install_calls) == 1


@pytest.mark.parametrize("ready", [False, True], ids=["unready", "ready"])
def test_image_demo_registers_native_nodes_only_when_external_program_is_ready(monkeypatch: pytest.MonkeyPatch, load_nodes, ready: bool):
    source_bundle = SoftwareBundle("image_demo_source", LABEL, DESCRIPTION, (replace(source, node_id="DemoSource"),))
    siril_bundle = SoftwareBundle(
        "image_demo_siril",
        LABEL,
        DESCRIPTION,
        (replace(source, node_id="DemoStretch"),),
        external=ExternalProgram(
            download_url="https://example.invalid/",
            detect=lambda: None,
            validate=lambda path: ("not_found", None),
            create=lambda path: object(),
        ),
    )
    software = _Software(ready={"image_demo_siril"} if ready else ())
    app = SimpleNamespace(image_demo=True, software=software, node_types=frozenset())
    module = ModuleType("astrophoto_software.image_demo")
    module.image_bundles = lambda: (source_bundle, siril_bundle)
    package = importlib.import_module("astrophoto_software")
    monkeypatch.setitem(sys.modules, "astrophoto_software.image_demo", module)
    monkeypatch.setattr(package, "image_demo", module, raising=False)

    nodes = load_nodes(app)

    assert len(software.install_calls) == 1
    bundles, entries = software.install_calls[0]
    assert bundles == (siril_bundle,)
    assert [entry.node.node_id for entry in entries] == ["DemoSource", "DemoStretch"]
    if ready:
        assert [node.__name__ for node in nodes] == ["DemoSource", "DemoStretch", "PreviewTarget"]
        assert app.node_types == frozenset({"DemoSource", "DemoStretch"})
    else:
        assert nodes == ()
        assert app.node_types == frozenset()
