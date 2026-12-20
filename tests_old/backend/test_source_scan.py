import os
from pathlib import Path

import pytest

from astrophoto.assets.imports.schemas import ImportPreview
from astrophoto.core.errors import StorageError
from astrophoto.app import AstroPhotoRuntime


@pytest.mark.parametrize(("exception", "code"), [
    (PermissionError, "SOURCE_UNREADABLE"), (FileNotFoundError, "SOURCE_NOT_FOUND"),
])
def test_import_scan_classifies_source_root_failure(tmp_path, monkeypatch, exception, code):
    root = tmp_path / "captures"
    root.mkdir()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    scan_plan = storage.imports._selection({"sources": [str(root)], "settings_revision": 0})

    def fail(_path):
        raise exception("injected root failure")

    try:
        monkeypatch.setattr(storage.imports, "validate_selected_source_path", fail)
        items = storage.imports._files(scan_plan)
        assert items == [{"source": str(root), "error": code}]
    finally:
        storage.close()


@pytest.mark.parametrize(("exception", "code"), [
    (PermissionError, "SOURCE_UNREADABLE"), (FileNotFoundError, "SOURCE_NOT_FOUND"),
])
def test_import_scan_reports_inaccessible_directory_and_continues_other_sources(tmp_path, monkeypatch, exception, code):
    root = tmp_path / "captures"
    blocked = root / "blocked"
    good = root / "good"
    blocked.mkdir(parents=True)
    good.mkdir()
    frame = good / "frame.fit"
    frame.write_bytes(b"data")
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    scan_plan = storage.imports._selection({"sources": [str(root)], "settings_revision": 0})
    scandir = os.scandir

    def denied(path):
        if Path(path) == blocked:
            raise exception("injected inaccessible directory")
        return scandir(path)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "scandir", denied)
            items = storage.imports._files(scan_plan)
            assert any(item.get("source") == str(blocked) and item.get("error") == code for item in items)
            assert any(item.get("source") == str(frame) and "stat" in item for item in items)
            preview = storage.imports.preview(ImportPreview(sources=[str(root)], settings_revision=0))
            assert preview["file_count"] == 2 and preview["failed"] == 1
            assert [error["code"] for error in preview["errors"]] == [code]
            with pytest.raises(exception):
                list(storage.imports._walk(root))
            with pytest.raises(StorageError) as error:
                storage.imports.inspect_folder(str(root))
            assert error.value.code == code
    finally:
        storage.close()


def test_import_scan_reports_rejected_subdirectory_without_treating_it_as_a_file(tmp_path, monkeypatch):
    root = tmp_path / "captures"
    blocked = root / "blocked"
    blocked.mkdir(parents=True)
    (root / "frame.fit").write_bytes(b"data")
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    scan_plan = storage.imports._selection({"sources": [str(root)], "settings_revision": 0})
    validate = storage.imports.validate_selected_source_path

    def reject(path):
        if Path(path) == blocked:
            raise StorageError("SOURCE_NOT_AUTHORIZED")
        return validate(path)

    try:
        monkeypatch.setattr(storage.imports, "validate_selected_source_path", reject)
        items = storage.imports._files(scan_plan)
        assert any(item.get("source") == str(blocked) and item.get("error") == "SOURCE_NOT_AUTHORIZED" for item in items)
        assert any(item.get("source") == str(root / "frame.fit") and "stat" in item for item in items)
        with pytest.raises(StorageError) as error:
            storage.imports.inspect_folder(str(root))
        assert error.value.code == "SOURCE_NOT_AUTHORIZED"
    finally:
        storage.close()


@pytest.mark.parametrize("target_kind", ["file", "directory"])
def test_import_scan_propagates_internal_storage_errors(tmp_path, monkeypatch, target_kind):
    root = tmp_path / "captures"
    subdirectory = root / "nested"
    subdirectory.mkdir(parents=True)
    file = root / "frame.fit"
    file.write_bytes(b"data")
    target = file if target_kind == "file" else subdirectory
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    scan_plan = storage.imports._selection({"sources": [str(root)], "settings_revision": 0})
    validate = storage.imports.validate_selected_source_path

    def fail(path):
        if Path(path) == target:
            raise StorageError("INTERNAL_STORAGE_ERROR")
        return validate(path)

    try:
        monkeypatch.setattr(storage.imports, "validate_selected_source_path", fail)
        with pytest.raises(StorageError) as error:
            storage.imports._files(scan_plan)
        assert error.value.code == "INTERNAL_STORAGE_ERROR"
    finally:
        storage.close()


def test_destination_planning_propagates_internal_errors(monkeypatch, tmp_path):
    from astrophoto.assets.imports.service import AssetImportService
    from astrophoto.core.errors import StorageError

    def fail(*_args):
        raise StorageError('INTERNAL_STORAGE_ERROR')

    monkeypatch.setattr('astrophoto.assets.imports.service.managed_destination', fail)
    plan = {'sources': [str(tmp_path / 'image.fit')], 'attributes': {}, 'catalog': None,
            'files': [{'source': str(tmp_path / 'image.fit'), 'stat': (1, 1)}]}
    with pytest.raises(StorageError, match='INTERNAL_STORAGE_ERROR'):
        AssetImportService.__new__(AssetImportService)._assign_destinations(plan, tmp_path)
    assert 'stat' in plan['files'][0] and 'error' not in plan['files'][0]


def test_destination_planning_keeps_per_file_conflict(tmp_path):
    from astrophoto.assets.imports.service import AssetImportService

    source = str(tmp_path / 'image.fit')
    plan = {'sources': [source], 'attributes': {}, 'catalog': None,
            'files': [{'source': source, 'stat': (1, 1)}, {'source': source, 'stat': (1, 1)}]}
    result = AssetImportService.__new__(AssetImportService)._assign_destinations(plan, tmp_path)
    assert result['files'][1]['error'] == 'OBJECT_CONFLICT'
    assert 'stat' not in result['files'][1]


@pytest.mark.parametrize('code', ['INTERNAL_STORAGE_ERROR', 'WORKSPACE_IDENTITY_MISMATCH'])
def test_copy_import_propagates_non_source_errors(monkeypatch, tmp_path, code):
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    service = AssetImportService.__new__(AssetImportService)
    def fail(_path):
        raise StorageError(code)
    monkeypatch.setattr(service, 'validate_selected_source_path', fail)
    monkeypatch.setattr('astrophoto.assets.imports.service.remove_stage', lambda _path: None)
    item = {'source': 'image.fit', 'relative_key': 'objects/images/a/image.fit', 'id': 'file', 'stat': (1, 1)}
    with pytest.raises(StorageError, match=code):
        service.import_copy('operation', tmp_path, tmp_path, item, {'workspace_id': 'workspace'}, {},
                            SimpleNamespace(phase='preparing'), None)


def test_copy_import_records_source_failure(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    service = AssetImportService.__new__(AssetImportService)
    def fail(_path):
        raise StorageError('SOURCE_NOT_FOUND')
    monkeypatch.setattr(service, 'validate_selected_source_path', fail)
    monkeypatch.setattr('astrophoto.assets.imports.service.remove_stage', lambda _path: None)
    monkeypatch.setattr(service, '_record', lambda *args, log_index=None: args)
    item = {'source': 'image.fit', 'relative_key': 'objects/images/a/image.fit', 'id': 'file', 'stat': (1, 1)}
    outcome, failure = service.import_copy('operation', tmp_path, tmp_path, item, {'workspace_id': 'workspace'}, {},
                                           SimpleNamespace(phase='preparing'), None)[-2:]
    assert outcome == 'failed'
    assert failure.code == 'SOURCE_NOT_FOUND'


def test_copy_import_propagates_workspace_failure(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    service = AssetImportService.__new__(AssetImportService)
    service.ops = SimpleNamespace(checkpoint=lambda _id: None)
    monkeypatch.setattr(service, 'validate_selected_source_path', lambda path: path)
    def fail(*_args):
        raise StorageError('WORKSPACE_IDENTITY_MISMATCH')
    monkeypatch.setattr('astrophoto.assets.imports.service.stage_copy', fail)
    item = {'source': str(tmp_path / 'source.fit'), 'relative_key': 'objects/images/a/source.fit',
            'id': 'file', 'stat': (1, 1)}
    with pytest.raises(StorageError, match='WORKSPACE_IDENTITY_MISMATCH'):
        service.import_copy('operation', tmp_path, tmp_path, item, {'workspace_id': 'workspace'}, {},
                            SimpleNamespace(phase='preparing'), None)


def test_import_cleanup_failure_keeps_the_completed_result(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    advances, events = [], []
    service = AssetImportService.__new__(AssetImportService)
    service.ops = SimpleNamespace(advance=lambda *args, **kwargs: advances.append((args, kwargs)))
    service.registry = SimpleNamespace(instance_id='instance')
    (tmp_path / '.staging').mkdir()

    def fail(_staging, _owner, _plan):
        raise OSError(28, 'injected staging cleanup failure')

    monkeypatch.setattr(AssetImportService, '_clear_staging', staticmethod(fail))
    monkeypatch.setattr('astrophoto.assets.imports.service.runlog.record',
                        lambda *args, **kwargs: events.append((args, kwargs)))
    operation = SimpleNamespace(id='operation', phase='publishing')
    receipt = {'processed': 2, 'total': 2, 'failed': 0, 'copied': 2, 'errors': []}
    service._process_files(operation, {'catalog': None, 'files': []}, tmp_path, receipt, [], None)

    assert advances[0][1]['phase'] == 'completed'
    assert advances[1][1]['receipt']['cleanup_pending'] is True
    assert events[0][0] == ('operation.transition', 'finished')
    assert events[0][1]['reason_code'] == 'temporary_cleanup_failed'
    assert events[0][1]['error_code'] == 'INSUFFICIENT_DISK_SPACE'
    assert events[0][1]['operation_id'] == 'operation'


def test_import_does_not_report_missing_collection_as_complete(tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from astrophoto.assets.imports.service import AssetImportService

    service = AssetImportService.__new__(AssetImportService)
    service.ops = SimpleNamespace(advance=lambda *_args, **_kwargs: None)
    service.db = SimpleNamespace(session=lambda **_kwargs: nullcontext(SimpleNamespace(get=lambda *_args: None)))
    service.registry = SimpleNamespace(instance_id='instance')
    (tmp_path / '.staging').mkdir()
    operation = SimpleNamespace(id='operation', phase='publishing')
    plan = {'catalog': {'asset_type': 'subframe_collection'}, 'group_id': 'missing', 'files': []}
    receipt = {'processed': 1, 'total': 1, 'failed': 0, 'copied': 1}
    with pytest.raises(StorageError) as error:
        service._process_files(operation, plan, tmp_path, receipt, [], None)
    assert error.value.code == 'RECOVERY_REQUIRED'
