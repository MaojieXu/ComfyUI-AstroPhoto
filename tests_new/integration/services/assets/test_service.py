import pytest
from sqlalchemy import event, select

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError, WriteUnconfirmedError
from astrophoto_new.core.receipts import Committed
from astrophoto_new.database import ChangeScope
from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.database.repositories.assets.equipment import equipment_usage
from astrophoto_new.database.repositories.assets.operations import OperationCreate, OperationItemCreate, create_operation
from astrophoto_new.schemas.assets import (
    AssetPatch,
    AssetQuery,
    AssetStatisticsQuery,
    EquipmentBasis,
    EquipmentDeviceVersion,
    FileQuery,
    FramePatch,
)
from astrophoto_new.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto_new.schemas.equipment_setup import SetupCreate
from astrophoto_new.services.assets.rename import AssetRename, recover_asset_renames
from astrophoto_new.storage.media import directories as media_directories
from astrophoto_new.storage.media import reading as media_reading


@pytest.mark.parametrize("direction", ["asc", "desc"])
@pytest.mark.parametrize("field", ["exposure_s", "gain", "temperature_c"])
def test_numeric_pages(database, asset_service, direction, field):
    samples = [None, 300, 60, 300, 0.05, 600, None, 10] * 15
    with database.write() as tx:
        for i, value in enumerate(samples):
            tx.session.add(Asset(name=str(i), name_key=str(i), media_type="image", origin="imported", **{field: value}))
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


def test_calibration_reclassification(asset_service, asset_factory):
    image = asset_factory()
    sequence = asset_factory(media_type="sequence", name="Sequence")
    patch = AssetPatch(expected_version=1, role="master", frame_type="dark")
    asset_service.update(image, patch)
    with pytest.raises(AstroPhotoError) as failure:
        asset_service.update(sequence, patch)
    assert failure.value.code == ErrorCode.INVALID_REQUEST
    assert asset_service.get(sequence).role == "capture"
    assert asset_service.list(AssetQuery(frame_type=["dark"], role=["master"])).items[0].id == image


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


def test_detail_aggregates_files_and_page_reads_parent_once(database, asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", files=2)
    asset_factory(name="Other")
    asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=1, excluded=True))
    reads = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        sql = " ".join(statement.lower().split())
        if sql.startswith("select") and ("from assets " in sql or "from managed_files " in sql):
            reads.append(sql)

    event.listen(database._reader, "before_cursor_execute", observe)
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
        event.remove(database._reader, "before_cursor_execute", observe)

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
    assert caught.value.code is ErrorCode.RESOURCE_NOT_FOUND


def test_exact_name_read_reports_ambiguity_across_media_types(asset_service, asset_factory):
    asset_factory(name="Shared", media_type="image")
    asset_factory(name="Shared", media_type="sequence")
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.get("Shared")
    assert caught.value.code is ErrorCode.INVALID_REQUEST
    assert caught.value.details["reason"] == "ambiguous_name"


def test_metadata_update_is_versioned_and_notifies_after_commit(asset_service, asset_factory, notifications):
    asset_id = asset_factory(name="Before")
    notifications.clear()
    result = asset_service.update(asset_id, AssetPatch(expected_version=1, notes="Observed"))
    assert isinstance(result, Committed)
    assert result.result.name == "Before"
    assert result.result.row_version == 2
    assert notifications == [ChangeScope.LIBRARY]


@pytest.fixture
def rename_asset(asset_factory, services, database):
    asset_id = asset_factory(name="Before")
    directory = media_directories.create_asset_directory(services.files, "image", "Before")
    file_path = directory / "frame-1.fits"
    file_path.write_bytes(b"verified frame")
    identity = media_reading.inspect(services.files, "storage/images/Before/frame-1.fits")
    with database.write() as tx:
        file = tx.session.scalar(select(ManagedFile).where(ManagedFile.asset_id == asset_id))
        file.size_bytes = identity.size_bytes
        file.registered_fingerprint = identity.as_json()
    return asset_id


def test_name_change_renames_verified_managed_directory_and_rolls_back_database_conflict(
    rename_asset, asset_service, asset_factory, services, notifications
):
    asset_id = rename_asset

    notifications.clear()
    result = asset_service.update(asset_id, AssetPatch(expected_version=1, name="After"))
    assert isinstance(result, Committed)
    assert result.result.name == "After" and result.result.row_version == 2
    assert not services.files.asset_directory("image", "Before").exists()
    assert (services.files.asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert notifications == [ChangeScope.LIBRARY]

    asset_factory(name="Taken")
    with pytest.raises(AstroPhotoError):
        asset_service.update(asset_id, AssetPatch(expected_version=2, name="Taken"))
    assert asset_service.get(asset_id).name == "After"
    assert (services.files.asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert not services.files.asset_directory("image", "Taken").exists()

    cased = asset_service.update(asset_id, AssetPatch(expected_version=2, name="after"))
    assert isinstance(cased, Committed)
    assert cased.result.name == "after" and cased.result.row_version == 3
    assert [path.name for path in services.files.asset_directory("image", "after").parent.iterdir()] == ["after"]


@pytest.mark.parametrize("stage", ["prepared", "case_sibling", "case_target", "moved", "committed"])
def test_rename_recovery_follows_database_and_exact_directory_spelling(
    stage, rename_asset, database, asset_files, asset_service, notifications, monkeypatch
):
    original = asset_files.asset_directory("image", "Before")
    target = "before" if stage.startswith("case") else "After"
    notifications.clear()
    if stage == "committed":
        monkeypatch.setattr(AssetRename, "committed", lambda self: None)
        asset_service.update(rename_asset, AssetPatch(expected_version=1, name=target))
    else:
        with database.write() as tx:
            asset = tx.session.get(Asset, rename_asset)
            record = AssetRename.prepare(tx.session, database, asset_files, asset, target)
            if stage == "case_sibling":
                original.rename(original.with_name(record.intent.temporary_name))
            elif stage != "prepared":
                record.move(tx.session)
    marker = asset_files.layout.root / "runtime" / "staging" / "renames" / f"{rename_asset}.json"
    assert marker.exists() and str(asset_files.layout.root) not in marker.read_text()
    recover_asset_renames(database, asset_files)
    assert not marker.exists()
    expected = target if stage == "committed" else "Before"
    assert [entry.name for entry in original.parent.iterdir()] == [expected]
    assert (original.with_name(expected) / "frame-1.fits").read_bytes() == b"verified frame"
    current = asset_service.get(rename_asset)
    assert (current.name, current.row_version) == (expected, 2 if stage == "committed" else 1)
    assert notifications == ([ChangeScope.LIBRARY] if stage == "committed" else [])


@pytest.mark.parametrize("conflict", ["old_occupied", "directory_replaced", "file_replaced", "other_instance", "version"])
def test_rename_recovery_preserves_conflicting_entries(conflict, rename_asset, database, asset_files, asset_service):
    original = asset_files.asset_directory("image", "Before")
    target = original.with_name("After")
    with database.write() as tx:
        asset = tx.session.get(Asset, rename_asset)
        record = AssetRename.prepare(tx.session, database, asset_files, asset, "After")
        record.move(tx.session)
        if conflict == "version":
            asset.row_version += 1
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
    recover_asset_renames(database, asset_files)
    assert original.exists() == (conflict == "old_occupied")
    assert record.marker.exists()
    expected = b"replacement" if conflict == "file_replaced" else b"verified frame"
    assert (target / "frame-1.fits").read_bytes() == expected
    with pytest.raises(WriteUnconfirmedError):
        asset_service.update(rename_asset, AssetPatch(expected_version=asset_service.get(rename_asset).row_version, name="Next"))


@pytest.mark.parametrize("committed", [False, True])
def test_rename_commit_failure_checks_database_before_rollback(committed, rename_asset, database, asset_files, asset_service, monkeypatch):
    from astrophoto_new.database import session

    commit = session._commit

    def fail_once(tx, driver):
        monkeypatch.setattr(session, "_commit", commit)
        if committed:
            commit(tx, driver)
        raise WriteUnconfirmedError(details=tx.reference)

    monkeypatch.setattr(session, "_commit", fail_once)
    with pytest.raises(WriteUnconfirmedError):
        asset_service.update(rename_asset, AssetPatch(expected_version=1, name="After"))
    current = asset_service.get(rename_asset)
    assert (current.name, current.row_version) == (("After", 2) if committed else ("Before", 1))
    directory = asset_files.asset_directory("image", current.name)
    assert [entry.name for entry in directory.parent.iterdir()] == [current.name]
    assert not list((asset_files.layout.root / "runtime" / "staging" / "renames").iterdir())


@pytest.mark.parametrize("link", ["target", "item", "source", "cleanup", "completed", "unconfirmed", "export", "blocked"])
def test_rename_uses_outstanding_operations_only(link, rename_asset, database, asset_service, asset_files):
    status = {
        "completed": "completed",
        "cleanup": "completed",
        "unconfirmed": "unconfirmed",
        "export": "unconfirmed",
        "blocked": "blocked",
    }.get(link, "running")
    with database.write() as tx:
        create_operation(
            tx.session,
            OperationCreate(
                kind="export" if link == "export" else "import",
                caller_scope="agent",
                idempotency_key="rename",
                request_digest="a" * 64,
                status=status,
                target_asset_id=rename_asset if link not in ("item", "source") else None,
                cleanup_pending=link == "cleanup",
            ),
            [
                OperationItemCreate(
                    item_index=0,
                    unit_index=0,
                    stage="queued",
                    asset_id=rename_asset if link == "item" else None,
                    intent={"source_asset_id": rename_asset} if link == "source" else None,
                )
            ],
        )
    patch = AssetPatch(expected_version=1, name="After")
    if link in ("completed", "export", "blocked"):
        assert asset_service.update(rename_asset, patch).result.name == "After"
    else:
        with pytest.raises(AstroPhotoError) as error:
            asset_service.update(rename_asset, patch)
        assert error.value.code is ErrorCode.REVISION_CONFLICT and error.value.details == {"reason": "in_use"}
        assert asset_files.asset_directory("image", "Before").is_dir()
        assert not asset_files.asset_directory("image", "After").exists()


def test_setup_snapshot_reads_and_reverse_usage_include_real_members(services, asset_service, asset_factory, database, notifications):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).result
    optics = services.equipment.create(EquipmentCreate(name="Scope", product_name="Model", equipment_type="primary_optics")).result
    accessory = services.equipment.create(EquipmentCreate(name="Reducer", product_name="Model", equipment_type="optical_accessory")).result
    filt = services.equipment.create(EquipmentCreate(name="Ha", product_name="Model", equipment_type="filter")).result
    setup = services.equipment_setups.create(
        SetupCreate(
            name="Night",
            camera_id=camera.id,
            primary_optics_id=optics.id,
            optical_accessory_ids=[accessory.id],
            filter_ids=[filt.id],
        )
    ).result
    asset_id = asset_factory(name="Observed", files=1)
    basis = EquipmentBasis(
        setup_version=setup.row_version,
        devices=[EquipmentDeviceVersion(id=item.id, row_version=item.row_version) for item in (camera, optics, accessory)],
    )
    notifications.clear()
    saved = asset_service.update(asset_id, AssetPatch(expected_version=1, equipment_setup_id=setup.id, equipment_basis=basis))
    assert isinstance(saved, Committed)
    detail = asset_service.get(asset_id)
    members = detail.equipment_snapshot.members
    assert [member.equipment_type for member in members] == ["camera", "primary_optics", "optical_accessory"]
    assert all(member.position == 0 and member.row_version == 1 for member in members)
    with database.read() as session:
        assert equipment_usage(session, "camera", camera.id).total == 1
        assert equipment_usage(session, "primary_optics", optics.id).total == 1
        assert equipment_usage(session, "optical_accessory", accessory.id).total == 1
        assert equipment_usage(session, "filter", filt.id).total == 0


def test_same_equipment_identity_does_not_rewrite_historical_snapshot(services, asset_service, asset_factory, notifications):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).result
    optics = services.equipment.create(EquipmentCreate(name="Scope", product_name="Model", equipment_type="primary_optics")).result
    setup = services.equipment_setups.create(SetupCreate(name="Night", camera_id=camera.id, primary_optics_id=optics.id)).result
    asset_id = asset_factory(name="Observed", files=1)
    basis = EquipmentBasis(
        setup_version=setup.row_version,
        devices=[EquipmentDeviceVersion(id=item.id, row_version=item.row_version) for item in (camera, optics)],
    )
    asset_service.update(asset_id, AssetPatch(expected_version=1, equipment_setup_id=setup.id, equipment_basis=basis))
    services.equipment.update(camera.id, EquipmentPatch(expected_version=1, name="Renamed"))
    latest_camera = services.equipment.get(camera.id)
    notifications.clear()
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
    assert isinstance(result, Committed)
    detail = asset_service.get(asset_id)
    assert detail.equipment_snapshot.members[0].name == "Camera"
    assert detail.equipment_snapshot.members[0].row_version == 1
    assert detail.camera_name == asset_service.list(AssetQuery()).items[0].camera_name == "Camera"


def test_detach_last_camera_uses_sql_null(database, services, asset_service, asset_factory):
    camera = services.equipment.create(EquipmentCreate(name="Camera", product_name="Model", equipment_type="camera")).result
    asset_id = asset_factory()
    basis = EquipmentBasis(devices=[EquipmentDeviceVersion(id=camera.id, row_version=camera.row_version)])
    asset_service.update(asset_id, AssetPatch(expected_version=1, camera_id=camera.id, equipment_basis=basis))
    asset_service.update(asset_id, AssetPatch(expected_version=2, camera_id=None, equipment_basis=EquipmentBasis(devices=[])))
    with database.read() as session:
        assert session.scalar(select(Asset.id).where(Asset.equipment_snapshot.is_(None))) == asset_id
    assert asset_service.get(asset_id).camera_id is None
    assert services.equipment.deletion_impact(camera.id).allowed


@pytest.mark.parametrize("kind", ["image", "video"])
def test_exposure_totals_are_sequence_only(asset_service, asset_factory, kind):
    asset_id = asset_factory(media_type=kind, exposure_s=30)
    for value in (asset_service.get(asset_id), asset_service.list(AssetQuery()).items[0]):
        assert value.exposure_s == 30
        assert value.total_exposure_s is value.unexcluded_exposure_s is None
    assert asset_service.statistics(AssetStatisticsQuery()).totals.total_exposure_s == (30 if kind == "image" else None)


def test_frame_exclusion_updates_parent_once_and_same_value_is_a_noop(asset_service, asset_factory, notifications):
    asset_id = asset_factory(media_type="sequence", files=2)
    notifications.clear()
    result = asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=1, excluded=True))
    assert isinstance(result, Committed)
    assert result.result.excluded_count == 1
    assert result.result.row_version == 2
    assert notifications == [ChangeScope.LIBRARY]

    notifications.clear()
    noop = asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=2, excluded=True))
    assert not isinstance(noop, Committed)
    assert noop.row_version == 2
    assert notifications == []


def test_file_and_frame_writes_reject_stale_versions(asset_service, asset_factory):
    asset_id = asset_factory(media_type="sequence", files=1)
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.files(asset_id, FileQuery(expected_version=2))
    assert caught.value.code is ErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.set_frame_excluded(asset_id, 1, FramePatch(expected_version=2, excluded=True))
    assert caught.value.code is ErrorCode.REVISION_CONFLICT
