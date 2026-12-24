from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from sqlalchemy import event, select
from tests.support.media import create_asset_file

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.database.repositories.media_operations import get_media_operation, update_media_operation_item
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.deletion import deletion_impact
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt, lookup_operation, operation_detail
from astrophoto.services.media.runner import OperationControl, OperationQueueFull
from astrophoto.storage.media import publication as media_publication


def test_historical_project_import_receipt_is_readable_but_cannot_retry_to_retired_destination(make_media, tmp_path, fits_probe):
    source = tmp_path / "Light.fit"
    source.write_bytes(b"FITS-CONTENT")
    media, runner = make_media()
    request = MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)]))
    accepted = commit(media, preview(media, request).preview_id, "historic-import")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    with media.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, accepted.operation_id)
        saved = dict(operation.media_operation_receipt)
        saved["request_metadata"] = {**saved["request_metadata"], "project_target": {"project_id": 1, "folder_id": 2}}
        operation.media_operation_receipt = saved
    old = import_receipt(media, accepted.operation_id)
    assert old.status == "completed" and old.created_count == 1
    assert media.assets.get(old.created[0].asset_id).name == "Light"

    with media.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, accepted.operation_id)
        operation.media_operation_status = "failed"
    with pytest.raises(AstroPhotoError) as retry:
        retry_import(
            media,
            accepted.operation_id,
            RetryImportInput(unit_indices=[0], idempotency_key="retired-target"),
            caller_scope="workbench",
        )
    assert retry.value.details == {"reason": "project_target_retired"}


def test_simultaneous_same_preview_commit_returns_one_operation(make_media, tmp_path, fits_probe, monkeypatch):
    source = tmp_path / "Light.fit"
    source.write_bytes(b"FITS-CONTENT")
    service, runner = make_media()
    plan = preview(service, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])))

    start = Barrier(2)
    submissions = []
    enqueue = runner.submit

    def record_submission(operation_id, work):
        submissions.append(operation_id)
        return enqueue(operation_id, work)

    monkeypatch.setattr(runner, "submit", record_submission)

    def submit():
        start.wait(timeout=2)
        return commit(service, plan.preview_id, "same-action")

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = list(executor.map(lambda _index: submit(), range(2)))

    assert second.operation_id == first.operation_id
    assert submissions == [first.operation_id]
    runner.jobs[first.operation_id](OperationControl(Event(), Event()))
    assert import_receipt(service, second.operation_id).created_count == 1


@pytest.fixture
def item_queries(isolated_transaction_manager):
    queries = []

    def record(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and "asset_operation_items" in statement:
            queries.append((connection.engine, statement))

    engines = (isolated_transaction_manager._database_read_engine, isolated_transaction_manager._database_write_engine)
    for engine in engines:
        event.listen(engine, "before_cursor_execute", record)
    try:
        yield queries
    finally:
        for engine in engines:
            event.remove(engine, "before_cursor_execute", record)


def test_failed_import_unit_can_retry_and_receipt_replaces_stale_failure(make_media, tmp_path, monkeypatch, fits_probe, item_queries):
    source = tmp_path / "Light.fit"
    source.write_bytes(b"FITS-CONTENT")
    service, runner = make_media()
    plan = preview(service, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])))
    accepted = commit(service, plan.preview_id, "retryable-import")
    publish = media_publication.publish_asset_stage
    attempts = 0

    def fail_once(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("temporary publication failure")
        return publish(*args, **kwargs)

    monkeypatch.setattr(media_publication, "publish_asset_stage", fail_once)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    item_queries.clear()
    failed = import_receipt(service, accepted.operation_id)
    assert len(item_queries) == 1 and failed.retryable_units == [0]
    assert failed.status == "failed"
    assert failed.failed_count == 1
    assert operation_detail(service, accepted.operation_id, caller_scope="workbench").retryable_units == [0]

    item_queries.clear()
    retry = retry_import(
        service,
        accepted.operation_id,
        RetryImportInput(unit_indices=[0], idempotency_key="retry-once"),
        caller_scope="workbench",
    )
    assert retry.operation_id == accepted.operation_id
    assert [engine for engine, _ in item_queries] == [service.database._database_read_engine, service.database._database_write_engine]
    assert all("unit_index IN" in sql for _, sql in item_queries)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    completed = import_receipt(service, accepted.operation_id)
    assert completed.status == "completed"
    assert completed.created_count == 1
    assert completed.failed_count == 0
    assert completed.remaining == []
    assert (
        lookup_operation(
            service, "import", "retry-once", original_operation_id=accepted.operation_id, caller_scope="workbench"
        ).operation_id
        == accepted.operation_id
    )
    item_queries.clear()
    assert (
        retry_import(
            service, accepted.operation_id, RetryImportInput(unit_indices=[0], idempotency_key="retry-once"), caller_scope="workbench"
        ).status
        == "completed"
    )
    assert not item_queries


def test_retry_rechecks_all_sequence_members_at_write(make_media, tmp_path, monkeypatch, fits_probe):
    from astrophoto.services.media.imports import retry

    service, runner = make_media()
    sources = [tmp_path / name for name in ("A.fit", "B.fit")]
    for source in sources:
        source.write_bytes(b"FITS-CONTENT")
    paths = HostPathsSource(kind="host_paths", paths=[str(source) for source in sources])
    plan = preview(service, MediaImportInput(media_type="sequence", name="Lights", source=paths))
    operation_id = commit(service, plan.preview_id, "sequence").operation_id

    def fail(*args, **kwargs):
        raise OSError("temporary publication failure")

    monkeypatch.setattr(media_publication, "publish_asset_stage", fail)
    runner.jobs.pop(operation_id)(OperationControl(Event(), Event()))
    assert import_receipt(service, operation_id).retryable_units == [0]
    get_plan = retry._get_plan

    def commit_second_member(*args):
        with service.database.open_write_transaction() as tx:
            update_media_operation_item(tx.database_write_session, operation_id, 1, {"result": {"asset_id": 9}})
        return get_plan(*args)

    monkeypatch.setattr(retry, "_get_plan", commit_second_member)
    request = RetryImportInput(unit_indices=[0], idempotency_key="retry-sequence")
    with pytest.raises(AstroPhotoError) as exc:
        retry_import(service, operation_id, request, caller_scope="workbench")
    assert exc.value.code == "REVISION_CONFLICT"
    assert not runner.jobs
    assert operation_detail(service, operation_id).retryable_units == []


def test_retryable_import_failure_does_not_reserve_a_completed_sibling(make_media, tmp_path, monkeypatch, fits_probe):
    service, runner = make_media()
    sources = [tmp_path / name for name in ("A.fit", "B.fit")]
    for source in sources:
        source.write_bytes(b"FITS-CONTENT")
    paths = HostPathsSource(kind="host_paths", paths=[str(source) for source in sources])
    plan = preview(service, MediaImportInput(media_type="image", source=paths))
    accepted = commit(service, plan.preview_id, "partial-import")
    publish = media_publication.publish_asset_stage
    attempts = 0

    def fail_second(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise OSError("temporary publication failure")
        return publish(*args, **kwargs)

    monkeypatch.setattr(media_publication, "publish_asset_stage", fail_second)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = import_receipt(service, accepted.operation_id)
    assert receipt.status == "partial"
    assert receipt.created_count == receipt.failed_count == 1
    assert operation_detail(service, accepted.operation_id, caller_scope="workbench").retryable_units == [1]
    asset_id = receipt.created[0].asset_id
    assert service.assets.get(asset_id).name == "A"
    assert deletion_impact(service, asset_id).allowed
    enqueue = runner.submit

    def reject(*args):
        raise OperationQueueFull

    request = RetryImportInput(unit_indices=[1], idempotency_key="retry-b")
    monkeypatch.setattr(runner, "submit", reject)
    assert retry_import(service, accepted.operation_id, request, caller_scope="workbench").status == "blocked"
    runner.jobs.clear()
    monkeypatch.setattr(runner, "submit", enqueue)
    assert commit(service, plan.preview_id, "partial-import").status == "blocked"
    assert not runner.jobs
    retry_import(service, accepted.operation_id, request, caller_scope="workbench")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    final = import_receipt(service, accepted.operation_id)
    assert final.status == "completed" and final.created_count == 2
    assert final.created[0].asset_id == asset_id and attempts == 3


def test_import_receipt_pages_units_and_keeps_global_counts(make_media, tmp_path, fits_probe):
    first = tmp_path / "Red.fit"
    second = tmp_path / "Blue.fit"
    first.write_bytes(b"FITS-CONTENT-RED")
    second.write_bytes(b"FITS-CONTENT-BLUE")
    service, runner = make_media()
    plan = preview(
        service, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(first), str(second)]))
    )
    accepted = commit(service, plan.preview_id, "paged-import")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    first_page = import_receipt(service, accepted.operation_id, limit=1)
    second_page = import_receipt(service, accepted.operation_id, after=first_page.next_cursor, limit=1)

    assert first_page.created_count == second_page.created_count == 2
    assert len(first_page.created) == len(second_page.created) == 1
    assert first_page.created[0].unit_index != second_page.created[0].unit_index
    assert second_page.next_cursor is None


def test_reselection_replaces_changed_source_only_after_bound_preview(make_media, tmp_path, fits_probe, monkeypatch):
    runtime, runner = make_media()

    def check(path, **options):
        source = HostPathsSource(kind="host_paths", paths=[str(path)])
        return preview(runtime, MediaImportInput(media_type="image", source=source, **options))

    original = tmp_path / "A.fit"
    original.write_bytes(b"original")
    first = check(original, notes="keep this")
    op = commit(runtime, first.preview_id, "first").operation_id

    def retry(key, plan=None):
        data = RetryImportInput(unit_indices=[0], preview_id=plan.preview_id if plan else None, idempotency_key=key)
        return retry_import(runtime, op, data, caller_scope="workbench")

    with monkeypatch.context() as patch:

        def interrupt(*args, **kwargs):
            raise OSError("publication interrupted")

        patch.setattr(media_publication, "publish_asset_stage", interrupt)
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
        original.write_bytes(b"changed source")
        with pytest.raises(AstroPhotoError) as exc:
            retry("stale")
        assert exc.value.details["reason"] == "retry_source_reselection_required"
        runtime._plans.clear()
        other = tmp_path / "B.fit"
        other.write_bytes(b"replacement")
        with pytest.raises(AstroPhotoError):
            retry("unbound", check(other))
        assert not runner.jobs
        replacement = check(other, retry_for={"operation_id": op, "unit_index": 0})
        with pytest.raises(AstroPhotoError):
            commit(runtime, replacement.preview_id, "ordinary")
        retry("confirmed", replacement)
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
        assert import_receipt(runtime, op).failed_count == 1
    retry("again")
    runner.jobs.pop(op)(OperationControl(Event(), Event()))
    receipt = import_receipt(runtime, op)
    assert receipt.created_count == 1
    asset = runtime.assets.get(receipt.created[0].asset_id)
    assert asset.name == "B" and asset.notes == "keep this"
    assert (runtime.files.resolve_asset_directory("image", "B") / "B.fit").read_bytes() == b"replacement"
    assert retry("confirmed", replacement).status == "completed"
    assert not runner.jobs


@pytest.mark.parametrize("media_type", ["image", "sequence"])
def test_reselection_keeps_unit_mapping_and_manifest_order(
    make_media, tmp_path, fits_probe, monkeypatch, isolated_transaction_manager, media_type
):
    runtime, runner = make_media()

    def plan(names, **options):
        source = HostPathsSource(kind="host_paths", paths=[str(tmp_path / name) for name in names])
        return preview(runtime, MediaImportInput(media_type=media_type, source=source, order="explicit", **options))

    def interrupt(*args, **kwargs):
        raise OSError("interrupted")

    for name in ("A.fit", "B.fit", "Z.fit", "C.fit"):
        (tmp_path / name).write_bytes(name.encode())
    sequence = media_type == "sequence"
    first = plan(["A.fit", "B.fit"], name="Lights" if sequence else None)
    op = commit(runtime, first.preview_id, "start").operation_id
    unit = 0 if sequence else 1
    binding = {"operation_id": op, "unit_index": unit}
    with monkeypatch.context() as patch:
        patch.setattr(media_publication, "publish_asset_stage", interrupt)
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
        with pytest.raises(AstroPhotoError):
            plan(["Z.fit"] if sequence else ["Z.fit", "C.fit"], retry_for=binding)
        replacement = plan(["Z.fit", "C.fit"] if sequence else ["Z.fit"], retry_for=binding)
        if not sequence:
            for indices in ([0], [0, 1]):
                invalid = RetryImportInput(unit_indices=indices, preview_id=replacement.preview_id, idempotency_key="wrong")
                with pytest.raises(AstroPhotoError):
                    retry_import(runtime, op, invalid, caller_scope="workbench")
        request = RetryImportInput(unit_indices=[unit], preview_id=replacement.preview_id, idempotency_key="replace")
        retry_import(runtime, op, request, caller_scope="workbench")
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
    direct = RetryImportInput(unit_indices=[0] if sequence else [0, 1], idempotency_key="again")
    retry_import(runtime, op, direct, caller_scope="workbench")
    runner.jobs.pop(op)(OperationControl(Event(), Event()))
    receipt = import_receipt(runtime, op)
    assert receipt.status == "completed"
    assert receipt.created_count == (1 if sequence else 2)
    with isolated_transaction_manager.open_read_session() as session:
        names = session.scalars(
            select(ManagedFileRecord.managed_file_original_filename).order_by(
                ManagedFileRecord.media_asset_id, ManagedFileRecord.managed_file_position
            )
        ).all()
    assert names == (["Z.fit", "C.fit"] if sequence else ["A.fit", "Z.fit"])


def test_retry_cannot_replace_library_reference_with_same_named_file(make_media, isolated_transaction_manager, monkeypatch):
    from astrophoto.schemas.media import LibraryImagesSource

    runtime, runner = make_media()

    def library_source(name):
        asset_id, _, version = create_asset_file(isolated_transaction_manager, runtime.files, name=name)
        return LibraryImagesSource(kind="images", items=[{"asset_id": asset_id, "expected_version": version}])

    first = preview(runtime, MediaImportInput(media_type="sequence", source=library_source("First"), name="Lights"))
    op = commit(runtime, first.preview_id, "library").operation_id

    def interrupt(*args, **kwargs):
        raise OSError("interrupted")

    monkeypatch.setattr(media_publication, "publish_asset_stage", interrupt)
    runner.jobs.pop(op)(OperationControl(Event(), Event()))
    replacement = preview(
        runtime,
        MediaImportInput(media_type="sequence", source=library_source("Second"), retry_for={"operation_id": op, "unit_index": 0}),
    )
    request = RetryImportInput(unit_indices=[0], preview_id=replacement.preview_id, idempotency_key="switch")
    with pytest.raises(AstroPhotoError) as exc:
        retry_import(runtime, op, request, caller_scope="workbench")
    assert exc.value.details["reason"] == "retry_library_source_changed"
    assert not runner.jobs


def test_retry_cannot_redirect_new_import_to_same_named_sequence(
    make_media, isolated_transaction_manager, tmp_path, fits_probe, monkeypatch
):
    from astrophoto.schemas.media import AppendTarget

    runtime, runner = make_media()
    path = tmp_path / "Light.fit"
    path.write_bytes(b"frame")
    source = HostPathsSource(kind="host_paths", paths=[str(path)])
    first = preview(runtime, MediaImportInput(media_type="sequence", name="Ha", source=source))
    op = commit(runtime, first.preview_id, "new").operation_id
    with monkeypatch.context() as patch:

        def interrupt(*args, **kwargs):
            raise OSError("interrupted")

        patch.setattr(media_publication, "publish_asset_stage", interrupt)
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
    target, _, version = create_asset_file(isolated_transaction_manager, runtime.files, media_type="sequence", name="Ha")
    with pytest.raises(AstroPhotoError) as exc:
        preview(
            runtime,
            MediaImportInput(
                media_type="sequence",
                source=source,
                append_to=AppendTarget(asset_id=target, expected_version=version),
                retry_for={"operation_id": op, "unit_index": 0},
            ),
        )
    assert exc.value.details["reason"] == "retry_target_changed"
    assert not runner.jobs and runtime.assets.get(target).file_count == 1
