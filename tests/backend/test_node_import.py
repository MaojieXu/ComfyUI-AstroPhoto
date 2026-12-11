from pathlib import Path

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.host.node_import import import_source
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain


def _runtime(tmp_path, monkeypatch):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    monkeypatch.setattr(runtime.operations, "submit", lambda _operation: None)
    return runtime


def _status(runtime, operation_id):
    return runtime.operations.status(operation_id, "import")


def test_file_import_queues_the_node_settings(tmp_path, monkeypatch):
    source = tmp_path / "M42_Ha_120s.fit"
    source.write_bytes(b"image bytes")
    runtime = _runtime(tmp_path, monkeypatch)
    try:
        operation_id = import_source(runtime, str(source), '{"catalog": {"kind": "image_result", "name": "M42"}}')
        status = _status(runtime, operation_id)
        assert status["kind"] == "import"
        assert status["origin"] == "browser"
        assert status["phase"] == "queued"
        request = runtime.operations.get(operation_id, "import").request
        assert request["sources"] == [str(source)]
        assert request["catalog"] == {"kind": "image_result", "name": "M42"}
    finally:
        runtime.close()


def test_folder_import_queues_a_subframe_collection(tmp_path, monkeypatch):
    folder = tmp_path / "frames"
    folder.mkdir()
    (folder / "light-001.fit").write_bytes(b"image bytes")
    runtime = _runtime(tmp_path, monkeypatch)
    try:
        camera = runtime.equipment.create_equipment(CreateDevice(
            equipment_type="camera", name="Camera", product_name="Fixture",
        ))
        runtime.optical_trains.create_train(CreateTrain(name="Imaging group", camera_id=camera["id"]))
        settings = '{"catalog": {"kind": "subframe_collection", "name": "M42 lights", "frame_type": "light", "equipment_group": "Imaging group"}}'
        operation_id = import_source(runtime, str(folder), settings)
        request = runtime.operations.get(operation_id, "import").request
        assert request["sources"] == [str(folder)]
        assert request["catalog"]["kind"] == "subframe_collection"
        assert request["catalog"]["frame_type"] == "light"
    finally:
        runtime.close()


@pytest.mark.parametrize("catalog", [
    '{"catalog": {"kind": "image_result", "name": "Lights"}}',
    '{"catalog": {"kind": "subframe_collection", "name": "Result"}}',
])
def test_catalog_kind_must_match_the_connected_path(tmp_path, monkeypatch, catalog):
    file = tmp_path / "result.fit"
    file.write_bytes(b"image bytes")
    folder = tmp_path / "frames"
    folder.mkdir()
    runtime = _runtime(tmp_path, monkeypatch)
    try:
        source = folder if '"image_result"' in catalog else file
        with pytest.raises(StorageError) as mismatch:
            import_source(runtime, str(source), catalog)
        assert mismatch.value.code == "INVALID_REQUEST"
        assert runtime.operations.recent() == []
    finally:
        runtime.close()


def test_missing_or_invalid_settings_are_rejected(tmp_path, monkeypatch):
    source = tmp_path / "result.fit"
    source.write_bytes(b"image bytes")
    runtime = _runtime(tmp_path, monkeypatch)
    try:
        for settings in ("", "{}", '{"catalog": {"kind": "unknown", "name": "x"}}'):
            with pytest.raises(StorageError) as invalid:
                import_source(runtime, str(source), settings)
            assert invalid.value.code == "INVALID_REQUEST"
    finally:
        runtime.close()


def test_missing_source_keeps_the_library_untouched(tmp_path, monkeypatch):
    runtime = _runtime(tmp_path, monkeypatch)
    try:
        with pytest.raises(StorageError):
            import_source(runtime, str(Path(tmp_path) / "missing.fit"), '{"catalog": {"kind": "image_result", "name": "x"}}')
        assert runtime.operations.recent() == []
    finally:
        runtime.close()
