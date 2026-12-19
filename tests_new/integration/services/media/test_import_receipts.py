from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto_new.services.media.deletion import deletion_impact
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.imports.retry import retry_import
from astrophoto_new.services.media.receipts import import_receipt, lookup_operation, operation_detail
from astrophoto_new.services.media.runner import OperationControl, OperationQueueFull
from astrophoto_new.storage.media import publication as media_publication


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


def test_failed_import_unit_can_retry_and_receipt_replaces_stale_failure(make_media, tmp_path, monkeypatch, fits_probe):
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
    failed = import_receipt(service, accepted.operation_id)
    assert failed.status == "failed"
    assert failed.failed_count == 1
    assert operation_detail(service, accepted.operation_id, caller_scope="workbench").retryable_units == [0]

    retry = retry_import(
        service,
        accepted.operation_id,
        RetryImportInput(unit_indices=[0], idempotency_key="retry-once"),
        caller_scope="workbench",
    )
    assert retry.operation_id == accepted.operation_id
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
    assert (
        retry_import(
            service, accepted.operation_id, RetryImportInput(unit_indices=[0], idempotency_key="retry-once"), caller_scope="workbench"
        ).status
        == "completed"
    )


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


def test_duplicate_wrong_reselections_never_replace_original_bytes(make_media, tmp_path, fits_probe, monkeypatch):
    runtime, runner = make_media()

    def check(folder, content):
        path = tmp_path / folder / "A.fit"
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            path.write_bytes(content)
        return preview(runtime, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(path)])))

    first = check("original", b"original")
    op = commit(runtime, first.preview_id, "first").operation_id
    with monkeypatch.context() as patch:

        def interrupt(*args, **kwargs):
            raise OSError("publication interrupted")

        patch.setattr(media_publication, "publish_asset_stage", interrupt)
        runner.jobs[op](OperationControl(Event(), Event()))
    runtime._plans.clear()
    for i, folder in enumerate(("wrong", "wrong", "correct")):
        replacement = check(folder, b"wrong" if i < 2 else b"original")
        data = RetryImportInput(unit_indices=[0], preview_id=replacement.preview_id, idempotency_key=f"retry-{i}")
        retry_import(runtime, op, data, caller_scope="workbench")
        with pytest.raises(AstroPhotoError):
            commit(runtime, replacement.preview_id, "ordinary")
        runner.jobs[op](OperationControl(Event(), Event()))
        receipt = import_receipt(runtime, op)
        assert receipt.created_count == int(i == 2)
    assert (runtime.files.asset_directory("image", "A") / "A.fit").read_bytes() == b"original"


def test_retry_cannot_redirect_new_import_to_same_named_sequence(make_media, database, tmp_path, fits_probe, monkeypatch):
    from tests_new.integration.services.media.helpers import create_asset_file

    from astrophoto_new.schemas.media import AppendTarget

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
    target, _, version = create_asset_file(database, runtime.files, media_type="sequence", name="Ha")
    plan = preview(
        runtime, MediaImportInput(media_type="sequence", source=source, append_to=AppendTarget(asset_id=target, expected_version=version))
    )
    assert plan.allowed
    with pytest.raises(AstroPhotoError):
        retry_import(
            runtime,
            op,
            RetryImportInput(unit_indices=[0], preview_id=plan.preview_id, idempotency_key="redirect"),
            caller_scope="workbench",
        )
    assert not runner.jobs and runtime.assets.get(target).file_count == 1
