"""Exercise import terminals through real node execution and an isolated catalogue."""

import asyncio
import json
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from astropy.io import fits
import numpy as np
import pytest
from sqlalchemy import select

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.nodes.registry import NODE_DEFINITIONS
from astrophoto.workflow.execution.executor import execute_node
from astrophoto.workflow.preview.service import Link, Node, PreviewService
from astrophoto_software.test.bundle import TestBundle as Bundle


def wait_for(storage, operation, phases):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        status = storage.imports.catalog_status(operation)
        if status["phase"] in phases:
            return status
        sleep(0.02)
    raise AssertionError(status)


@pytest.mark.parametrize("folder", [False, True])
def test_preview_never_imports_and_execution_copies_only_top_level(tmp_path, folder):
    storage = AstroPhotoRuntime.initialize(tmp_path / "db", {})
    try:
        tab = str(uuid4())
        storage.node_results.sync_page("test", 1, {tab: ["1", "2"]})
        svc = PreviewService(storage, NODE_DEFINITIONS)
        source = tmp_path / "source"
        source.mkdir()
        count = 17 if folder else 1
        for i in range(count):
            fits.writeto(source / f"{i}.fit", np.full((8, 8), i, dtype="float32"))
        (source / "nested").mkdir()
        fits.writeto(source / "nested/unwanted.fit", np.ones((8, 8)))
        if folder:
            storage.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="Fixture"))
            catalog = {"kind": "subframe_collection", "name": "Frames", "frame_type": "dark", "camera": "Camera"}
            producer, terminal, port = "AstroPhotoFolderSource", "AstroPhotoCollectFolder", "folder_path"
        else:
            source = source / "0.fit"
            catalog = {"kind": "image_result", "name": "Result"}
            producer, terminal, port = "AstroPhotoFileSource", "AstroPhotoCollectResult", "file_path"
        settings = json.dumps({"catalog": catalog})
        svc.update(tab, {"1": Node(producer, {"source": str(source)}),
                         "2": Node(terminal, {"source": Link("1", port), "catalog": settings})})
        for index in range(10):
            assert asyncio.run(svc.request(tab, "2", "source", direction="input", index=index % count)).png

        def run(value):
            return execute_node(svc.registry[terminal], {"source": str(source), "catalog": value}, storage,
                                node_id="2", metadata=None, checkpoint=lambda: None)

        with pytest.raises(StorageError):
            run("{}")
        assert not storage.operations.recent()
        operation, = run(settings).ui["astrophoto_import_task"]
        status = wait_for(storage, operation, {"completed", "failed"})
        assert status["phase"] == "completed" and status["receipt"]["copied"] == count
        assert len(storage.operations.recent()) == 1
        storage.node_results.sync_page("test", 2, {})
        with storage.db.session() as db:
            ids = list(db.scalars(select(Asset.id)))
        copies = [storage.assets.resolve_asset(key) for key in ids]
        assert all(path.is_relative_to(storage.root) for path in copies)
        assert sorted(fits.getdata(path)[0, 0] for path in copies) == list(range(count))
    finally:
        storage.close()


def test_pending_import_pins_old_published_result_through_retry(tmp_path, monkeypatch):
    storage = AstroPhotoRuntime.initialize(tmp_path / "db", {})
    try:
        src = tmp_path / "image.fit"
        fits.writeto(src, np.ones((8, 8), dtype="float32"))
        registry = {item.node_id: item for item in (*NODE_DEFINITIONS, *Bundle.registrations)}

        def run(name, **inputs):
            return execute_node(registry[name], inputs, storage, node_id="3",
                                metadata={"workflow": {"id": "demo"}}, checkpoint=lambda: None)

        old, = run("TestMultiplyPixels", image=str(src), factor=2).values
        with monkeypatch.context() as patch:
            patch.setattr(storage.operations, "submit", lambda _key: None)
            receipt = run("AstroPhotoCollectResult", source=old, catalog='{"catalog":{"kind":"image_result","name":"original"}}')
            operation, = receipt.ui["astrophoto_import_task"]

            def offline(_row):
                raise StorageError("WORKSPACE_OFFLINE")

            patch.setattr(storage.imports, "run", offline)
            storage.operations._run_worker(storage.operations.get(operation))
            assert storage.imports.catalog_status(operation)["error"]["code"] == "WORKSPACE_OFFLINE"
        new, = run("TestMultiplyPixels", image=str(src), factor=3).values
        assert old != new and Path(old).exists()
        storage.operations.retry(operation, "import")
        assert wait_for(storage, operation, {"completed", "failed"})["phase"] == "completed"
        storage.operations.pool.shutdown()
        assert not Path(old).exists() and Path(new).exists()
        with storage.db.session() as db:
            key, = db.scalars(select(Asset.id))
        np.testing.assert_array_equal(fits.getdata(storage.assets.resolve_asset(key)), 2)
    finally:
        storage.close()
