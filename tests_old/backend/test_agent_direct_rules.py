from uuid import uuid4

import pytest
from sqlalchemy import event, select

from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain
from astrophoto.app import AstroPhotoRuntime


def test_import_alias_write_failure_rolls_back_operation(tmp_path):
    from astrophoto.database.library_models import LibraryRecord
    from astrophoto.database.models import StorageOperation

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    def fail_alias(_mapper, _connection, row):
        if row.kind == "catalog_task":
            raise RuntimeError("injected alias write failure")

    event.listen(LibraryRecord, "before_insert", fail_alias)
    try:
        with pytest.raises(RuntimeError, match="alias write failure"):
            runtime.operations.create("import", "key", {}, {}, short_task=True)
        with runtime.db.session(transaction="read") as session:
            assert session.scalars(select(StorageOperation)).all() == []
            assert session.scalars(select(LibraryRecord).where(LibraryRecord.kind == "catalog_task")).all() == []
    finally:
        event.remove(LibraryRecord, "before_insert", fail_alias)
        runtime.close()


def test_catalog_import_client_id_recovers_original_operation(tmp_path, monkeypatch):
    from astrophoto.assets.imports.schemas import AgentCatalogImport
    from astrophoto.database.models import StorageOperation

    source = tmp_path / "original.avi"
    source.write_bytes(b"video sample")
    operation_id = str(uuid4())
    request = AgentCatalogImport.model_validate({"operation_id": operation_id, "sources": [str(source)],
                                                 "catalog": {"kind": "video", "name": "Original"}})
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        monkeypatch.setattr(runtime.operations, "submit", lambda _operation: None)
        response = runtime.imports.import_catalog(request.sources, request.catalog, operation_id=request.operation_id)
        assert response["operation_id"] == operation_id
        assert runtime.imports.catalog_status(operation_id)["phase"] == "queued"
        assert runtime.imports.import_catalog(request.sources, request.catalog, operation_id=operation_id) == response
        with runtime.db.session(transaction="read") as session:
            assert [row.id for row in session.scalars(select(StorageOperation))] == [operation_id]
    finally:
        runtime.close()


@pytest.mark.parametrize(('plan', 'payload', 'expected'), [
    ({}, {'catalog': {'name': 'test'}}, 'RECOVERY_REQUIRED'),
    ({'catalog': None}, {'catalog': {'name': 'test'}}, 'RECOVERY_REQUIRED'),
    ({'catalog': None}, {'sources': ['image.fit']}, 'OPERATION_NOT_FOUND'),
])
def test_agent_import_status_distinguishes_missing_plan_data(plan, payload, expected):
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    operation_id = str(uuid4())
    operation = SimpleNamespace(plan=plan, request=payload, phase="importing")
    imports = AssetImportService.__new__(AssetImportService)
    imports.ops = SimpleNamespace(get=lambda *_args: operation, catalog_task_reference=lambda *_args: None)
    with pytest.raises(StorageError) as error:
        imports.catalog_status(operation_id)
    assert error.value.code == expected


def test_a_compacted_catalog_task_is_readable_only_through_its_alias():
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    operation_id = str(uuid4())
    operation = SimpleNamespace(phase="completed", request={"workspace_id": "w"}, plan={"workspace_id": "w"})
    status = {"operation_id": operation_id, "phase": "completed", "status": "completed", "receipt": {"total": 1}}
    aliases = {operation_id: "IMP-" + operation_id.replace("-", "")[:8].upper()}
    imports = AssetImportService.__new__(AssetImportService)
    imports.ops = SimpleNamespace(get=lambda *_args: operation, catalog_task_reference=aliases.get,
                                  status_from_row=lambda row: status)
    assert imports.catalog_status(operation_id) == {**status, "compacted": True}
    aliases.clear()
    with pytest.raises(StorageError) as error:
        imports.catalog_status(operation_id)
    assert error.value.code == "OPERATION_NOT_FOUND"


def test_ordinary_master_requires_an_explicit_purpose():
    from pydantic import TypeAdapter
    from astrophoto.assets.catalog.planning import prepare
    from astrophoto.assets.imports.schemas import ImportCatalog

    schema = TypeAdapter(ImportCatalog)
    config = {"kind": "image_result", "asset_type": "master_frame", "name": "Master"}
    for body in (config, {**config, "master_type": None}):
        with pytest.raises(StorageError) as error:
            prepare(None, schema.validate_python(body).model_dump(exclude_unset=True))
        assert error.value.code == "INVALID_REQUEST"
        assert error.value.details == {"field": "master_type", "reason": "required"}

def test_missing_historical_camera_is_not_replaced_with_current_device():
    from types import SimpleNamespace
    from astrophoto.assets.catalog.queries import inherited_camera_binding

    camera_id = str(uuid4())
    session = SimpleNamespace(get=lambda *_args: pytest.fail('must reject incomplete snapshot before lookup'))
    with pytest.raises(StorageError) as error:
        inherited_camera_binding(session, {'camera_id': camera_id, 'components': []})
    assert error.value.code == 'RECOVERY_REQUIRED'
    assert inherited_camera_binding(session, None) == (None, None)
    session = SimpleNamespace(get=lambda *_args: None)
    with pytest.raises(StorageError) as error:
        inherited_camera_binding(session, {'camera_id': camera_id,
                                           'components': [{'id': camera_id, 'equipment_type': 'filter'}]})
    assert error.value.code == 'RECOVERY_REQUIRED'


def test_filter_comparison_requires_historical_snapshot_for_selected_filter():
    from astrophoto.assets.catalog.rules import capture_filter

    filter_id = str(uuid4())
    with pytest.raises(StorageError) as error:
        capture_filter('selected', filter_id, None)
    assert error.value.code == 'RECOVERY_REQUIRED'
    assert capture_filter('unknown', None, {'id': filter_id}) == filter_id
    assert capture_filter('unknown', None, None) == 'unknown'


def test_calibration_comparison_rejects_missing_camera_snapshot():
    from types import SimpleNamespace
    from astrophoto.assets.catalog.rules import comparison

    master = SimpleNamespace(type='dark', camera_id=str(uuid4()), camera_snapshot=None)
    with pytest.raises(StorageError) as error:
        comparison({'frame_type': 'light', 'equipment_snapshot': None}, master)
    assert error.value.code == 'RECOVERY_REQUIRED'
    master.camera_id = None
    with pytest.raises(StorageError) as error:
        comparison({'frame_type': 'light', 'equipment_snapshot': {}}, master)
    assert error.value.code == 'RECOVERY_REQUIRED'


def test_master_import_rejects_retired_source_field():
    from pydantic import TypeAdapter, ValidationError
    from astrophoto.assets.imports.schemas import ImportCatalog

    config = {'kind': 'image_result', 'asset_type': 'master_frame', 'name': 'Master', 'master_type': 'light',
              'source_collection_id': str(uuid4())}
    with pytest.raises(ValidationError) as error:
        TypeAdapter(ImportCatalog).validate_python(config)
    assert any(item['type'] == 'extra_forbidden' and item['loc'][-1] == 'source_collection_id'
               for item in error.value.errors())


@pytest.mark.parametrize("kind,data", [
    ("catalog_dates", {}),
    ("catalog_dates", {"updated_at_utc": "now"}),
    ("catalog_dates", {"updated_at_utc": None}),
    ("catalog_dates", {"updated_at_utc": "now", "id": "other"}),
    ("other", {"updated_at_utc": "now"}),
    ("catalog_dates", {"created_at_utc": "bad", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
    ("catalog_dates", {"created_at_utc": "2026-01-01T00:00:00+01:00", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
    ("catalog_dates", {"created_at_utc": "2026-01-01T00:00:00Z", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
])
def test_catalog_dates_rejects_invalid_persistent_records(kind, data):
    from types import SimpleNamespace
    from astrophoto.assets.catalog.rules import date_fields

    with pytest.raises(StorageError) as error:
        date_fields(SimpleNamespace(kind=kind, data=data))
    assert error.value.code == "RECOVERY_REQUIRED"


def test_catalog_date_cleanup_removes_only_requested_records(tmp_path):
    from astrophoto.assets.catalog.writes import forget_dates
    from astrophoto.database.library_models import LibraryRecord

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            for key in ("first", "second", "keep"):
                session.add(LibraryRecord(id="catalog_dates_" + key, kind="catalog_dates",
                                          data={"updated_at_utc": "2026-01-01T00:00:00+00:00"}))
        with runtime.db.session(transaction="write") as session:
            forget_dates(session, ["first", "second"])
        with runtime.db.session() as session:
            assert session.get(LibraryRecord, "catalog_dates_first") is None
            assert session.get(LibraryRecord, "catalog_dates_second") is None
            assert session.get(LibraryRecord, "catalog_dates_keep") is not None
    finally:
        runtime.close()


@pytest.mark.parametrize("data", [{}, {"operation_id": "bad"},
                                  {"operation_id": "12345678-1234-4123-8123-123456789abc"}])
def test_import_alias_corruption_is_not_a_different_task(tmp_path, data):
    from astrophoto.database.library_models import LibraryRecord

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(LibraryRecord(id="IMP-ABCDEF12", kind="catalog_task", data=data))
        with pytest.raises(StorageError) as error:
            runtime.operations.resolve_catalog_task("IMP-ABCDEF12")
        assert error.value.code == "RECOVERY_REQUIRED"
        with pytest.raises(StorageError, match="OPERATION_NOT_FOUND"):
            runtime.operations.resolve_catalog_task("IMP-00000000")
    finally:
        runtime.close()


def test_import_alias_with_missing_operation_requires_recovery(tmp_path):
    from astrophoto.database.library_models import LibraryRecord

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(LibraryRecord(id="IMP-12345678", kind="catalog_task",
                                      data={"operation_id": "12345678-1234-4123-8123-123456789abc"}))
        with pytest.raises(StorageError) as error:
            runtime.operations.resolve_catalog_task("IMP-12345678")
        assert error.value.code == "RECOVERY_REQUIRED"
    finally:
        runtime.close()


def test_idempotent_import_with_missing_alias_requires_recovery(tmp_path):
    from astrophoto.database.library_models import LibraryRecord

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        from astrophoto.assets.imports.schemas import ImportSubmission

        payload = {"idempotency_key": "existing-import", "sources": [str(tmp_path / "image.fit")]}
        operation = runtime.operations.create("import", payload["idempotency_key"], payload, {}, short_task=True)
        runtime.operations.advance(operation.id, phase="failed")
        task = "IMP-" + operation.id.replace("-", "")[:8].upper()
        with runtime.db.session(transaction="write") as session:
            session.delete(session.get(LibraryRecord, task))
        with pytest.raises(StorageError) as error:
            runtime.imports.import_assets(ImportSubmission.model_validate(payload), short_task=True)
        assert error.value.code == "RECOVERY_REQUIRED"
    finally:
        runtime.close()


def test_deleting_equipment_unlinks_group_and_preserves_other_members(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="P"))
        optics = runtime.equipment.create_equipment(CreateDevice(equipment_type="primary_optics", name="Lens", product_name="P"))
        group = runtime.optical_trains.create_train(CreateTrain(name="Group", camera_id=camera["id"], primary_optics_id=optics["id"]))
        impact = runtime.equipment.deletion_impact(camera["id"])
        runtime.equipment.delete_equipment(camera["id"], impact["token"])
        result = runtime.optical_trains.get_train(group["id"])
        assert result["camera_id"] is None
        assert result["primary_optics_id"] == optics["id"]
    finally:
        runtime.operations.pool.shutdown(wait=True)


def test_image_result_role_must_be_explicit():
    from astrophoto.assets.catalog.rules import result_type_from_attributes

    assert result_type_from_attributes({"role": "processed"}) == "image_result"
    assert result_type_from_attributes({"role": "master_frame", "master_type": "unknown"}) == "master_frame"
    for value in (None, {}, {"role": "unknown"}, {"role": []}, {"role": {}}, {"role": None},
                  {"role": "master_frame"}, {"role": "master_frame", "master_type": None}):
        with pytest.raises(StorageError) as error:
            result_type_from_attributes(value)
        assert error.value.code == "RECOVERY_REQUIRED"
