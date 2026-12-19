from astrophoto_new.database.repositories.assets import equipment_usage, load_equipment_basis


def test_equipment_usage_deduplicates_direct_and_snapshot_links(database, asset_catalog):
    with database.read() as session:
        camera = equipment_usage(session, "camera", 1)
        filter_use = equipment_usage(session, "filter", 2)
        setup_use = equipment_usage(session, "equipment_setup", 1)
        camera_ids = [item.id for item in camera.items]
        filter_ids = [item.id for item in filter_use.items]
        setup_ids = [item.id for item in setup_use.items]
    assert camera_ids == [1, 2]
    assert camera.total == 2
    assert filter_ids == [1]
    assert setup_ids == [1]


def test_equipment_basis_batch_load_includes_inactive_profiles(database, asset_catalog):
    with database.read() as session:
        basis = load_equipment_basis(session, [1, 2, 999], setup_id=1)
        statuses = {key: item.status for key, item in basis.equipment.items()}
        setup_id = basis.setup.id
        member_ids = [member.equipment_id for member in basis.members[1]]
    assert set(basis.equipment) == {1, 2}
    assert statuses[2] == "inactive"
    assert setup_id == 1
    assert member_ids == [1, 2]


def test_equipment_basis_empty_input_avoids_repository_reads(database, asset_catalog, observe_reads):
    with database.read() as session:
        statements = observe_reads(session)
        basis = load_equipment_basis(session, [], setup_id=None)
    assert basis.equipment == {}
    assert basis.setup is None
    assert basis.members == {}
    assert not statements
