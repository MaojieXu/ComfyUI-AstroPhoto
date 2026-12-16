"""Exercise the switch against the real library, registrations and shared previews."""

import asyncio
from types import SimpleNamespace

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.software.lifecycle import SoftwareLifecycle
from astrophoto.storage.config import load_storage_settings
from astrophoto.workflow.preview.service import Link, Node
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle

KEY = BasicNodesBundle.id


@pytest.fixture
def control(graph):
    storage = graph[0].storage
    queue = ([], [])
    storage.software = SoftwareLifecycle(storage, (BasicNodesBundle,), lambda: queue)
    return storage.software, queue


def test_switch_persistence_and_failed_write(control, monkeypatch):
    service, queue = control
    initial = service.status(KEY)
    assert initial["enabled"] and initial["node_ids"] == [item.node_id for item in BasicNodesBundle.registrations]
    service.set_enabled(KEY, False)
    revision = load_storage_settings(service.storage.root)["revision"]
    reopened = SoftwareLifecycle(service.storage, (BasicNodesBundle,), lambda: queue)
    assert not reopened.status(KEY)["enabled"]
    reopened.set_enabled(KEY, False)
    assert load_storage_settings(service.storage.root)["revision"] == revision

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("astrophoto.software.lifecycle.write_storage_settings", fail)
    with pytest.raises(OSError):
        reopened.set_enabled(KEY, True)
    assert not reopened.status(KEY)["enabled"]
    with pytest.raises(StorageError) as error:
        reopened.set_enabled("core", False)
    assert error.value.code == "SOFTWARE_NOT_FOUND"


@pytest.mark.parametrize("group", [0, 1])
def test_only_output_dependencies_block_disable(control, group):
    service, queue = control
    prompt = {"1": {"class_type": "AstroPhotoCrop", "inputs": {}},
              "2": {"class_type": "Consumer", "inputs": {"image": ["1", 0]}},
              "3": {"class_type": "Independent", "inputs": {}}}
    targets = ["2", "3"]
    queue[group].append((0, "prompt", prompt, {}, targets))
    with pytest.raises(StorageError) as error:
        service.set_enabled(KEY, False)
    assert error.value.code == "SOFTWARE_BUSY" and service.status(KEY)["enabled"]
    targets.remove("2")
    assert not service.set_enabled(KEY, False)["enabled"]


def test_validation_holds_until_submission_finishes(control, extension, monkeypatch):
    service, _ = control
    node = BasicNodesBundle.registrations[0].node_type
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=service.storage, trusted_local=True))

    async def submit():
        assert node.validate_inputs() is True
        with pytest.raises(StorageError) as error:
            service.set_enabled(KEY, False)
        assert error.value.code == "SOFTWARE_BUSY"

    asyncio.run(submit())
    service.set_enabled(KEY, False)
    assert "SOFTWARE_DISABLED" in node.validate_inputs()


def test_disabled_blocks_cached_preview_and_execution(control, graph, execute, sky, write, monkeypatch):
    service, _ = control
    svc, tab = graph
    path = write("input.fit", sky)
    svc.update(tab, {"1": Node("AstroPhotoFileSource", {"source": path}),
                     "4": Node("AstroPhotoCrop", {"image": Link("1", "file_path")})})
    original = svc._render

    def render(*args):
        with pytest.raises(StorageError) as error:
            service.set_enabled(KEY, False)
        assert error.value.code == "SOFTWARE_BUSY"
        return original(*args)

    monkeypatch.setattr(svc, "_render", render)
    first = asyncio.run(svc.request(tab, "4", "result"))
    svc.set_best(first)
    assert asyncio.run(svc.compare(first)) == (first.png, first.png)
    service.set_enabled(KEY, False)
    with pytest.raises(StorageError) as error:
        asyncio.run(svc.request(tab, "4", "result"))
    assert error.value.code == "SOFTWARE_DISABLED"
    with pytest.raises(StorageError) as error:
        asyncio.run(svc.compare(first))
    assert error.value.code == "SOFTWARE_DISABLED"
    with pytest.raises(StorageError) as error:
        execute("AstroPhotoCrop", image=path)
    assert error.value.code == "SOFTWARE_DISABLED"
    assert svc.inspect(tab, "1", "file_path") == 1
    service.set_enabled(KEY, True)
    assert asyncio.run(svc.request(tab, "4", "result")).png == first.png
