"""Verify asset operations against their stored files and committed records."""

import json
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from tests.support.logging import read_session_snapshot
from tests.support.media import create_test_asset_directory

from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.repositories.assets.equipment import list_equipment_usage_assets
from astrophoto.database.repositories.media_operations import MediaOperationInput, MediaOperationItemInput, create_media_operation
from astrophoto.schemas.assets import (
    AssetPatch,
    AssetQuery,
    AssetStatisticsQuery,
    EquipmentBasis,
    EquipmentDeviceVersion,
    FileQuery,
    FramePatch,
)
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_setup import SetupCreate
from astrophoto.services.assets.rename import AssetRename, recover_asset_renames
from astrophoto.storage.media import reading as media_reading


@pytest.mark.parametrize("direction", ["asc", "desc"])
@pytest.mark.parametrize("field", ["exposure_s", "gain", "temperature_c"])
def test_numeric_pages(isolated_transaction_manager, asset_service, direction, field):
    samples = [None, 300, 60, 300, 0.05, 600, None, 10] * 15
    with isolated_transaction_manager.open_write_transaction() as tx:
        for i, value in enumerate(samples):
            tx.database_write_session.add(
                MediaAssetRecord(
                    media_asset_name=str(i),
                    asset_name_key=str(i),
                    asset_media_type="image",
                    media_asset_origin="imported",
                    **{
                        {"exposure_s": "asset_exposure_seconds", "gain": "media_asset_gain", "temperature_c": "sensor_temperature_celsius"}[
                            field
                        ]: value
                    },
                )
            )
    descending = direction == "desc"
    expected = sorted((i for i, v in enumerate(samples) if v is not None), key=lambda i: (samples[i], i), reverse=descending)
    expected.extend(sorted((i for i, v in enumerate(samples) if v is None), reverse=descending))
    query = AssetQuery(sort=field, direction=direction, limit=7)
    page = asset_service.list(query)
    with pytest.raises(AstroPhotoError):
        asset_service.list(AssetQuery(sort=field, direction=direction, limit=7, bin=1, after=page.next_cursor))
    actual = []
    while True:
        assert page.total == 120
        actual.extend(int(row.name) for row in page.items)
        if not page.next_cursor:
            break
        assert len(actual) < 120
        page = asset_service.list(query.model_copy(update={"after": page.next_cursor}))
    assert actual == expected


@pytest.mark.parametrize("media_type", ["sequence", "video"])
def test_update_rejects_master_role_for_non_image_assets(media_type, asset_service, asset_factory):
    asset_id = asset_factory(media_type=media_type, name="Master candidate")

    with pytest.raises(AstroPhotoError) as caught:
        asset_service.update(asset_id, AssetPatch(expected_version=1, role="master"))

    assert caught.value.code is ApplicationErrorCode.INVALID_REQUEST
    assert caught.value.details == {"reason": "master_image_only"}
    assert asset_service.get(asset_id).role == "capture"


def test_update_assigns_master_role_to_image(asset_service, asset_factory):
    asset_id = asset_factory()

    saved = asset_service.update(asset_id, AssetPatch(expected_version=1, role="master", frame_type="dark"))

    assert isinstance(saved, CommittedWriteReceipt)
    assert (saved.confirmed_write_result.role, saved.confirmed_write_result.frame_type) == ("master", "dark")


def test_master_role_filter_returns_matching_image(asset_service, asset_factory):
    image_id = asset_factory(name="Master")
    asset_factory(name="Capture")
    asset_service.update(image_id, AssetPatch(expected_version=1, role="master", frame_type="dark"))

    page = asset_service.list(AssetQuery(frame_type=["dark"], role=["master"]))

    assert page.total == 1
    assert [item.id for item in page.items] == [image_id]


def test_list_get_files_and_statistics_share_current_asset_rows(asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", name="Ha Night", exposure_s=30.0, files=2)

    page = asset_service.list(AssetQuery(media_type=["sequence"], q="frame-2"))
    assert page.total == 1
    assert page.items[0].id == asset_id
    assert page.items[0].file_count == 2
    assert page.items[0].match.name == "frame-2.fits"

    detail = asset_service.get(asset_id)
    assert detail.id == asset_id
    assert detail.read_state == "unchecked"
    assert detail.size_bytes == 200

    files = asset_service.files(asset_id, FileQuery(expected_version=1, limit=1))
    assert files.total == 2
    assert files.items[0].position == 0
    assert files.next_cursor

    stats = asset_service.statistics(AssetStatisticsQuery(media_type=["sequence"]))
    assert stats.totals.asset_count == 1
    assert stats.totals.file_count == 2
    assert stats.totals.total_exposure_s == 60


def test_detail_aggregates_files_and_page_reads_parent_once(isolated_transaction_manager, asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", files=2)
    asset_factory(name="Other")
    asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=1, excluded=True))
    reads = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        sql = " ".join(statement.lower().split())
        if sql.startswith("select") and ("from assets " in sql or "from managed_files " in sql):
            reads.append(sql)

    event.listen(isolated_transaction_manager._database_read_engine, "before_cursor_execute", observe)
    try:
        detail = asset_service.get(asset_id)
        assert (detail.file_count, detail.excluded_count, detail.size_bytes) == (2, 1, 200)
        assert len(reads) == 2
        assert "from assets " in reads[0]
        assert "from managed_files " in reads[1] and "sum(" in reads[1] and "original_filename" not in reads[1]
        reads.clear()
        page = asset_service.files(asset_id, FileQuery(expected_version=2, start_position=0, limit=1))
        assert (page.row_version, page.total, page.excluded_count, page.items[0].position) == (2, 2, 1, 0)
        assert sum("from assets " in sql for sql in reads) == 1
        assert sum("from managed_files " in sql for sql in reads) == 2
    finally:
        event.remove(isolated_transaction_manager._database_read_engine, "before_cursor_execute", observe)

    following = asset_service.files(asset_id, FileQuery(expected_version=2, after=page.next_cursor))
    assert [item.position for item in following.items] == [1]


def test_empty_file_totals_and_missing_owner_are_distinct(asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", files=0)
    detail = asset_service.get(asset_id)
    assert (detail.file_count, detail.excluded_count, detail.size_bytes) == (0, 0, 0)
    page = asset_service.files(asset_id, FileQuery(expected_version=1))
    assert (page.total, page.excluded_count, page.items) == (0, 0, [])
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.files(asset_id + 1, FileQuery(expected_version=1))
    assert caught.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND


def test_exact_name_read_reports_ambiguity_across_media_types(asset_service, asset_factory):
    asset_factory(name="Shared", media_type="image")
    asset_factory(name="Shared", media_type="sequence")
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.get("Shared")
    assert caught.value.code is ApplicationErrorCode.INVALID_REQUEST
    assert caught.value.details["reason"] == "ambiguous_name"


def test_metadata_update_is_versioned_and_notifies_after_commit(asset_service, asset_factory, committed_change_scopes):
    asset_id = asset_factory(name="Before")
    committed_change_scopes.clear()
    result = asset_service.update(asset_id, AssetPatch(expected_version=1, notes="Observed"))
    assert isinstance(result, CommittedWriteReceipt)
    assert result.confirmed_write_result.name == "Before"
    assert result.confirmed_write_result.row_version == 2
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]


def test_capture_update_preserves_schema_utc_normalization(asset_service, asset_factory):
    asset_id = asset_factory()
    patch = AssetPatch(
        expected_version=1,
        capture_fields={"captured_at": "2026-10-01T22:00:00.123456+08:00"},
    )

    saved = asset_service.update(asset_id, patch)

    expected = "2026-10-01T14:00:00.123456Z"
    assert isinstance(saved, CommittedWriteReceipt)
    assert saved.confirmed_write_result.capture_fields.captured_at == expected
    assert asset_service.get(asset_id).capture_fields.captured_at == expected


@pytest.fixture
def rename_asset(asset_factory, services, isolated_transaction_manager):
    asset_id = asset_factory(name="Before")
    directory = create_test_asset_directory(services.files, "image", "Before")
    file_path = directory / "frame-1.fits"
    file_path.write_bytes(b"verified frame")
    identity = media_reading.read_managed_file_identity(services.files, "storage/images/Before/frame-1.fits")
    with isolated_transaction_manager.open_write_transaction() as tx:
        file = tx.database_write_session.scalar(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == asset_id))
        file.managed_file_size_bytes = identity.media_size_bytes
        file.managed_file_registered_fingerprint = identity.encode_file_identity()
    return asset_id


def test_name_change_renames_verified_managed_directory_and_rolls_back_database_conflict(
    rename_asset, asset_service, asset_factory, services, committed_change_scopes
):
    asset_id = rename_asset

    committed_change_scopes.clear()
    result = asset_service.update(asset_id, AssetPatch(expected_version=1, name="After"))
    assert isinstance(result, CommittedWriteReceipt)
    assert result.confirmed_write_result.name == "After" and result.confirmed_write_result.row_version == 2
    assert not services.files.resolve_asset_directory("image", "Before").exists()
    assert (services.files.resolve_asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]

    asset_factory(name="Taken")
    with pytest.raises(AstroPhotoError):
        asset_service.update(asset_id, AssetPatch(expected_version=2, name="Taken"))
    assert asset_service.get(asset_id).name == "After"
    assert (services.files.resolve_asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert not services.files.resolve_asset_directory("image", "Taken").exists()

    cased = asset_service.update(asset_id, AssetPatch(expected_version=2, name="after"))
    assert isinstance(cased, CommittedWriteReceipt)
    assert cased.confirmed_write_result.name == "after" and cased.confirmed_write_result.row_version == 3
    assert [path.name for path in services.files.resolve_asset_directory("image", "after").parent.iterdir()] == ["after"]


@pytest.mark.parametrize("stage", ["prepared", "case_sibling", "case_target", "moved", "committed"])
def test_rename_recovery_follows_database_and_exact_directory_spelling(
    stage, rename_asset, isolated_transaction_manager, asset_files, asset_service, committed_change_scopes, monkeypatch
):
    original = asset_files.resolve_asset_directory("image", "Before")
    target = "before" if stage.startswith("case") else "After"
    committed_change_scopes.clear()
    if stage == "committed":
        monkeypatch.setattr(AssetRename, "committed", lambda self: None)
        asset_service.update(rename_asset, AssetPatch(expected_version=1, name=target))
    else:
        with isolated_transaction_manager.open_write_transaction() as tx:
            asset = tx.database_write_session.get(MediaAssetRecord, rename_asset)
            record = AssetRename.prepare(tx.database_write_session, isolated_transaction_manager, asset_files, asset, target)
            if stage == "case_sibling":
                original.rename(original.with_name(record.intent.temporary_name))
            elif stage != "prepared":
                record.move(tx.database_write_session)
    marker = asset_files.library_storage_root / "runtime" / "staging" / "renames" / f"{rename_asset}.json"
    assert marker.exists() and str(asset_files.library_storage_root) not in marker.read_text()
    recover_asset_renames(isolated_transaction_manager, asset_files)
    assert not marker.exists()
    expected = target if stage == "committed" else "Before"
    assert [entry.name for entry in original.parent.iterdir()] == [expected]
    assert (original.with_name(expected) / "frame-1.fits").read_bytes() == b"verified frame"
    current = asset_service.get(rename_asset)
    assert (current.name, current.row_version) == (expected, 2 if stage == "committed" else 1)
    assert committed_change_scopes == ([DatabaseChangeScope.LIBRARY] if stage == "committed" else [])


@pytest.mark.parametrize("conflict", ["old_occupied", "directory_replaced", "file_replaced", "other_instance", "version"])
def test_rename_recovery_preserves_conflicting_entries(conflict, rename_asset, isolated_transaction_manager, asset_files, asset_service):
    original = asset_files.resolve_asset_directory("image", "Before")
    target = original.with_name("After")
    with isolated_transaction_manager.open_write_transaction() as tx:
        asset = tx.database_write_session.get(MediaAssetRecord, rename_asset)
        record = AssetRename.prepare(tx.database_write_session, isolated_transaction_manager, asset_files, asset, "After")
        record.move(tx.database_write_session)
        if conflict == "version":
            asset.asset_row_version += 1
    if conflict == "old_occupied":
        original.mkdir()
    elif conflict == "directory_replaced":
        moved = target.rename(target.with_name("moved"))
        target.mkdir()
        (moved / "frame-1.fits").rename(target / "frame-1.fits")
    elif conflict == "file_replaced":
        (target / "frame-1.fits").write_bytes(b"replacement")
    elif conflict == "other_instance":
        record.marker.write_text(record.intent.model_copy(update={"instance_id": "other"}).model_dump_json())
    recover_asset_renames(isolated_transaction_manager, asset_files)
    assert original.exists() == (conflict == "old_occupied")
    assert record.marker.exists()
    expected = b"replacement" if conflict == "file_replaced" else b"verified frame"
    assert (target / "frame-1.fits").read_bytes() == expected
    with pytest.raises(WriteUnconfirmedError):
        asset_service.update(rename_asset, AssetPatch(expected_version=asset_service.get(rename_asset).row_version, name="Next"))


def test_rename_recovery_logs_only_verified_marker_ids(tmp_path, rename_asset, isolated_transaction_manager, asset_files):
    with isolated_transaction_manager.open_write_transaction() as tx:
        asset = tx.database_write_session.get(MediaAssetRecord, rename_asset)
        record = AssetRename.prepare(tx.database_write_session, isolated_transaction_manager, asset_files, asset, "PrivateName")
        asset.asset_row_version += 1
    invalid = record.marker.with_name(f"{rename_asset + 1}.json")
    invalid.write_bytes(record.marker.read_bytes())
    session = configure_runtime_logging(RuntimeAppSettings(data_home=tmp_path / "diagnostics"), str(uuid4()))

    try:
        recover_asset_renames(isolated_transaction_manager, asset_files)
        events = read_session_snapshot(session)[1]
    finally:
        session.close()

    conflicts = [json.loads(line) for line in events.splitlines() if b"asset.rename_recovery_conflict" in line]
    assert len(conflicts) == 2
    assert {row["attributes"].get("resource_id") for row in conflicts} == {rename_asset, None}
    assert all(row["attributes"]["error_code"] == "INTERNAL_ERROR" for row in conflicts)
    assert b"PrivateName" not in events and b".json" not in events
    assert record.marker.exists() and invalid.exists()


@pytest.mark.parametrize("committed", [False, True])
def test_rename_commit_failure_checks_database_before_rollback(
    committed, rename_asset, isolated_transaction_manager, asset_files, asset_service, monkeypatch
):
    from astrophoto.database.connection import transactions

    commit = transactions._commit_write_transaction

    def fail_once(tx):
        """Inject a single failure at the commit boundary."""
        monkeypatch.setattr(transactions, "_commit_write_transaction", commit)
        if committed:
            commit(tx)
        raise WriteUnconfirmedError(details=tx.write_receipt_reference)

    monkeypatch.setattr(transactions, "_commit_write_transaction", fail_once)
    with pytest.raises(WriteUnconfirmedError):
        asset_service.update(rename_asset, AssetPatch(expected_version=1, name="After"))
    current = asset_service.get(rename_asset)
    assert (current.name, current.row_version) == (("After", 2) if committed else ("Before", 1))
    directory = asset_files.resolve_asset_directory("image", current.name)
    assert [entry.name for entry in directory.parent.iterdir()] == [current.name]
    assert not list((asset_files.library_storage_root / "runtime" / "staging" / "renames").iterdir())


@pytest.mark.parametrize("link", ["target", "item", "source", "cleanup", "completed", "unconfirmed", "export", "blocked"])
def test_rename_uses_outstanding_operations_only(link, rename_asset, isolated_transaction_manager, asset_service, asset_files):
    status = {
        "completed": "completed",
        "cleanup": "completed",
        "unconfirmed": "unconfirmed",
        "export": "unconfirmed",
        "blocked": "blocked",
    }.get(link, "running")
    with isolated_transaction_manager.open_write_transaction() as tx:
        create_media_operation(
            tx.database_write_session,
            MediaOperationInput(
                media_operation_kind="export" if link == "export" else "import",
                media_operation_caller_scope="agent",
                media_operation_idempotency_key="rename",
                media_operation_request_digest="a" * 64,
                media_operation_status=status,
                target_asset_id=rename_asset if link not in ("item", "source") else None,
                is_cleanup_pending=link == "cleanup",
            ),
            [
                MediaOperationItemInput(
                    operation_item_index=0,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    asset_record_id=rename_asset if link == "item" else None,
                    operation_intent_record={"source_asset_id": rename_asset} if link == "source" else None,
                )
            ],
        )
    patch = AssetPatch(expected_version=1, name="After")
    if link in ("completed", "export", "blocked"):
        assert asset_service.update(rename_asset, patch).confirmed_write_result.name == "After"
    else:
        with pytest.raises(AstroPhotoError) as error:
            asset_service.update(rename_asset, patch)
        assert error.value.code is ApplicationErrorCode.REVISION_CONFLICT and error.value.details == {"reason": "in_use"}
        assert asset_files.resolve_asset_directory("image", "Before").is_dir()
        assert not asset_files.resolve_asset_directory("image", "After").exists()


def test_setup_snapshot_reads_and_reverse_usage_include_real_members(
    services, asset_service, asset_factory, isolated_transaction_manager, committed_change_scopes
):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).confirmed_write_result
    optics = services.equipment.create(
        EquipmentCreate(name="Scope", product_name="Model", equipment_type="primary_optics")
    ).confirmed_write_result
    accessory = services.equipment.create(
        EquipmentCreate(name="Reducer", product_name="Model", equipment_type="optical_accessory")
    ).confirmed_write_result
    filt = services.equipment.create(EquipmentCreate(name="Ha", product_name="Model", equipment_type="filter")).confirmed_write_result
    setup = services.equipment_setups.create(
        SetupCreate(
            name="Night",
            camera_id=camera.id,
            primary_optics_id=optics.id,
            optical_accessory_ids=[accessory.id],
            filter_ids=[filt.id],
        )
    ).confirmed_write_result
    asset_id = asset_factory(name="Observed", files=1)
    basis = EquipmentBasis(
        setup_version=setup.row_version,
        devices=[EquipmentDeviceVersion(id=item.id, row_version=item.row_version) for item in (camera, optics, accessory)],
    )
    committed_change_scopes.clear()
    saved = asset_service.update(asset_id, AssetPatch(expected_version=1, equipment_setup_id=setup.id, equipment_basis=basis))
    assert isinstance(saved, CommittedWriteReceipt)
    detail = asset_service.get(asset_id)
    members = detail.equipment_snapshot.members
    assert [member.equipment_type for member in members] == ["camera", "primary_optics", "optical_accessory"]
    assert all(member.position == 0 and member.row_version == 1 for member in members)
    with isolated_transaction_manager.open_read_session() as session:
        assert list_equipment_usage_assets(session, "camera", camera.id).matched_record_count == 1
        assert list_equipment_usage_assets(session, "primary_optics", optics.id).matched_record_count == 1
        assert list_equipment_usage_assets(session, "optical_accessory", accessory.id).matched_record_count == 1
        assert list_equipment_usage_assets(session, "filter", filt.id).matched_record_count == 0


def test_same_equipment_identity_does_not_rewrite_historical_snapshot(services, asset_service, asset_factory, committed_change_scopes):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).confirmed_write_result
    optics = services.equipment.create(
        EquipmentCreate(name="Scope", product_name="Model", equipment_type="primary_optics")
    ).confirmed_write_result
    setup = services.equipment_setups.create(
        SetupCreate(name="Night", camera_id=camera.id, primary_optics_id=optics.id)
    ).confirmed_write_result
    asset_id = asset_factory(name="Observed", files=1)
    basis = EquipmentBasis(
        setup_version=setup.row_version,
        devices=[EquipmentDeviceVersion(id=item.id, row_version=item.row_version) for item in (camera, optics)],
    )
    asset_service.update(asset_id, AssetPatch(expected_version=1, equipment_setup_id=setup.id, equipment_basis=basis))
    services.equipment.update(camera.id, EquipmentPatch(expected_version=1, name="Renamed"))
    latest_camera = services.equipment.get(camera.id)
    committed_change_scopes.clear()
    same_basis = EquipmentBasis(
        setup_version=setup.row_version,
        devices=[
            EquipmentDeviceVersion(id=latest_camera.id, row_version=latest_camera.row_version),
            EquipmentDeviceVersion(id=optics.id, row_version=optics.row_version),
        ],
    )
    result = asset_service.update(
        asset_id, AssetPatch(expected_version=2, camera_id=camera.id, notes="Added note", equipment_basis=same_basis)
    )
    assert isinstance(result, CommittedWriteReceipt)
    detail = asset_service.get(asset_id)
    assert detail.equipment_snapshot.members[0].name == "Camera"
    assert detail.equipment_snapshot.members[0].row_version == 1
    assert detail.camera_name == asset_service.list(AssetQuery()).items[0].camera_name == "Camera"


def test_detach_last_camera_uses_sql_null(isolated_transaction_manager, services, asset_service, asset_factory):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).confirmed_write_result
    asset_id = asset_factory()
    basis = EquipmentBasis(devices=[EquipmentDeviceVersion(id=camera.id, row_version=camera.row_version)])
    asset_service.update(asset_id, AssetPatch(expected_version=1, camera_id=camera.id, equipment_basis=basis))
    asset_service.update(asset_id, AssetPatch(expected_version=2, camera_id=None, equipment_basis=EquipmentBasis(devices=[])))
    with isolated_transaction_manager.open_read_session() as session:
        assert (
            session.scalar(select(MediaAssetRecord.media_asset_id).where(MediaAssetRecord.media_asset_equipment_snapshot.is_(None)))
            == asset_id
        )
    assert asset_service.get(asset_id).camera_id is None
    assert services.equipment.deletion_impact(camera.id).allowed


@pytest.mark.parametrize("kind", ["image", "video"])
def test_exposure_totals_are_sequence_only(asset_service, asset_factory, kind):
    asset_id = asset_factory(media_type=kind, exposure_s=30)
    for value in (asset_service.get(asset_id), asset_service.list(AssetQuery()).items[0]):
        assert value.exposure_s == 30
        assert value.total_exposure_s is value.unexcluded_exposure_s is None
    assert asset_service.statistics(AssetStatisticsQuery()).totals.total_exposure_s == (30 if kind == "image" else None)


def test_frame_exclusion_updates_parent_once_and_same_value_is_a_noop(asset_service, asset_factory, committed_change_scopes):
    asset_id = asset_factory(media_type="sequence", files=2)
    committed_change_scopes.clear()
    result = asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=1, excluded=True))
    assert isinstance(result, CommittedWriteReceipt)
    assert result.confirmed_write_result.excluded_count == 1
    assert result.confirmed_write_result.row_version == 2
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]

    committed_change_scopes.clear()
    noop = asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=2, excluded=True))
    assert not isinstance(noop, CommittedWriteReceipt)
    assert noop.row_version == 2
    assert committed_change_scopes == []


def test_file_and_frame_writes_reject_stale_versions(asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", files=1)
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.files(asset_id, FileQuery(expected_version=2))
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=2, excluded=True))
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
