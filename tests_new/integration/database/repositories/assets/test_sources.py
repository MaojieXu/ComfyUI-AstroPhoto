from astrophoto_new.database.repositories.assets import (
    AssetSourceInput,
    append_sources,
    list_references,
    list_sources,
    mark_source_deleted,
)


def test_sources_are_direct_ordered_provenance(database, asset_catalog, provenance):
    with database.read() as session:
        page = list_sources(session, 2, limit=1)
        following = list_sources(session, 2, after=page.next_key, limit=1)
        first = page.items[0]
        second = following.items[0]
        first_position = first.position
        second_position = second.position
        source_asset_id = first.source_asset_id
        source_file_id = first.source_file_id
    assert page.total == 2
    assert first_position == 0
    assert source_asset_id == 1
    assert source_file_id == 1
    assert page.next_key == 0
    assert second_position == 1
    assert following.next_key is None


def test_append_sources_uses_next_position_without_rewriting_existing(database, asset_catalog, provenance):
    with database.write() as tx:
        added = append_sources(
            tx.session,
            2,
            [AssetSourceInput(source_asset_id=3, source_summary={"name": "Jupiter Video", "media_type": "video", "row_version": 1})],
        )
        assert [item.position for item in added] == [2]
    with database.read() as session:
        page = list_sources(session, 2)
        source_ids = [item.source_asset_id for item in page.items]
    assert page.total == 3
    assert source_ids == [1, 1, 3]


def test_reference_page_deduplicates_multiple_source_files_from_same_asset(database, asset_catalog, provenance):
    with database.read() as session:
        page = list_references(session, 1, "derived_result", limit=10)
        unsupported = list_references(session, 1, "project", limit=10)
        result_ids = [item.id for item in page.items]
    assert page is not None
    assert result_ids == [2]
    assert page.total == 1
    assert page.next_key is None
    assert unsupported is None


def test_deleted_source_marks_only_the_selected_frame_or_remaining_sources(database, asset_catalog, provenance):
    with database.write() as tx:
        assert mark_source_deleted(tx.session, 1, file_id=1) == 1
        assert mark_source_deleted(tx.session, 1) == 1
        assert mark_source_deleted(tx.session, 1) == 0
    with database.read() as session:
        page = list_sources(session, 2)
        deleted_flags = [item.source_deleted for item in page.items]
    assert deleted_flags == [True, True]
