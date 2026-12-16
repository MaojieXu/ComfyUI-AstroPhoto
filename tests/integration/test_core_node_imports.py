"""Exercise import terminals through real node execution and an isolated catalogue."""

import asyncio
import json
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
        count = 3 if folder else 1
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
        for index in range(3):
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
