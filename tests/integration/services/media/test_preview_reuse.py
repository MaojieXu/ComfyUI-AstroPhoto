"""Verify import preview selection reuses plans and rejects stale sources."""

import pytest
from PIL import Image
from tests.support.media import create_asset_file, prepare_uploaded_media_input

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.media import MediaImportInput
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview, cancel_import_plan, read_import_plan
from astrophoto.services.media.imports.uploads import release_unclaimed_uploads
from astrophoto.storage.media.uploads import prepare_upload_path


def test_selection_reuses_original_indices_and_requires_confirmation_after_reprobe(empty_query_media_factory, tmp_path, monkeypatch):
    media_runtime_service, _ = empty_query_media_factory()
    source_directory_path = tmp_path / "inputs"
    source_directory_path.mkdir()
    source_file_paths = [source_directory_path / source_file_name for source_file_name in ("a.txt", "b.png", "c.png")]
    for media_file_path in source_file_paths:
        Image.new("L", (2, 2)).save(media_file_path, format="PNG")
    (source_directory_path / "d.txt").write_text("ignore me")
    probed_file_names = []
    probe_media_input = decoding.probe_media_input

    def record_media_probe(media_file_path, *operation_call_arguments, **probe_keyword_options):
        """Record one probe call and delegate to the real media probe.

        Args:
            media_file_path: Candidate media path being probed.
            operation_call_arguments: Positional arguments forwarded to the probe.
            probe_keyword_options: Keyword options forwarded to the probe.
        """
        probed_file_names.append(media_file_path.name)
        return probe_media_input(media_file_path, *operation_call_arguments, **probe_keyword_options)

    monkeypatch.setattr(decoding, "probe_media_input", record_media_probe)
    original_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source={"kind": "host_directory", "directory": str(source_directory_path)}),
    )
    assert original_preview_plan.is_import_allowed and original_preview_plan.ignored_source_count == 1
    assert (
        original_preview_plan.import_plan_item_records[0].source_display_name == "a.txt"
        and original_preview_plan.import_plan_item_records[0].source_file_format == "png"
    )
    probed_file_names.clear()

    def update_preview_plan(import_preview_plan, selected_source_indices, **preview_request_options):
        """Select plan indices with caller-supplied preview edits.

        Args:
            import_preview_plan: Existing preview plan whose indices are selected.
            selected_source_indices: Original indices to keep, in the requested order.
            preview_request_options: Additional preview request fields.
        """
        preview_selection_request = {
            "kind": "plan",
            "preview_id": import_preview_plan.import_preview_identifier,
            "indices": selected_source_indices,
        }
        return build_import_preview(
            media_runtime_service, MediaImportInput(media_type="image", source=preview_selection_request, **preview_request_options)
        )

    reordered_preview_plan = update_preview_plan(original_preview_plan, [2, 0], notes="updated")
    assert [media_item_record.plan_source_index for media_item_record in reordered_preview_plan.import_plan_item_records] == [2, 0]
    assert reordered_preview_plan.planned_asset_count == 2
    with pytest.raises(AstroPhotoError) as invalid_selection_error:
        update_preview_plan(reordered_preview_plan, [2, 1])
    assert invalid_selection_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
    assert invalid_selection_error.value.public_error_details == {"reason": "plan_selection_out_of_range"}
    assert not probed_file_names
    Image.new("RGB", (8, 8)).save(source_file_paths[2])
    revised_preview_plan = update_preview_plan(reordered_preview_plan, [2, 0])
    assert not revised_preview_plan.is_import_allowed
    assert revised_preview_plan.import_plan_item_records[0].plan_blocker_messages == ["source_changed"]
    assert revised_preview_plan.import_plan_item_records[0].pixel_representation_kind == "rgb"
    confirmed_preview_plan = update_preview_plan(revised_preview_plan, [2], name="renamed")
    assert confirmed_preview_plan.is_import_allowed and confirmed_preview_plan.import_plan_item_records[0].planned_asset_name == "renamed"
    assert probed_file_names == ["c.png"]


def test_preview_cursor_is_bound_to_one_plan_and_caller(empty_query_media_factory, tmp_path):
    """Keep the full sequence count on each page and reject foreign previews and cursors."""
    media_runtime_service, _ = empty_query_media_factory()
    source_file_paths = [tmp_path / f"sky{source_frame_index}.png" for source_frame_index in range(3)]
    for source_file_path in source_file_paths:
        Image.new("L", (2, 2)).save(source_file_path)
    import_request_model = MediaImportInput(
        media_type="sequence",
        source={"kind": "host_paths", "paths": [str(source_file_path) for source_file_path in source_file_paths]},
    )
    import_preview_id = build_import_preview(media_runtime_service, import_request_model).import_preview_identifier
    first_plan_page = read_import_plan(media_runtime_service, import_preview_id, maximum_page_import_item_count=2)
    assert first_plan_page.next_page_cursor
    last_plan_page = read_import_plan(
        media_runtime_service, import_preview_id, operation_page_cursor=first_plan_page.next_page_cursor, maximum_page_import_item_count=2
    )
    assert first_plan_page.total_item_count == last_plan_page.total_item_count == 3
    assert first_plan_page.planned_asset_count == last_plan_page.planned_asset_count == 1
    assert [planned_import_item.plan_source_index for planned_import_item in last_plan_page.import_plan_item_records] == [2]
    assert last_plan_page.next_page_cursor is None
    other_preview_id = build_import_preview(media_runtime_service, import_request_model).import_preview_identifier
    for rejected_page_cursor in (first_plan_page.next_page_cursor, "not-a-cursor"):
        with pytest.raises(AstroPhotoError) as invalid_cursor_error:
            read_import_plan(media_runtime_service, other_preview_id, operation_page_cursor=rejected_page_cursor)
        assert invalid_cursor_error.value.application_error_code == ApplicationErrorCode.INVALID_REQUEST
        assert invalid_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    with pytest.raises(AstroPhotoError) as foreign_preview_error:
        read_import_plan(media_runtime_service, import_preview_id, operation_caller_scope="agent")
    assert foreign_preview_error.value.application_error_code == ApplicationErrorCode.RESOURCE_NOT_FOUND
    with pytest.raises(AstroPhotoError) as foreign_commit_error:
        commit_import_plan(media_runtime_service, import_preview_id, "foreign-plan", operation_caller_scope="agent")
    assert foreign_commit_error.value.application_error_code == ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert read_import_plan(media_runtime_service, import_preview_id).is_import_allowed


def test_sequence_layout_conflicts_remain_distinct_from_duplicate_sources(empty_query_media_factory, tmp_path):
    """Report repeated source zero and incompatible frame geometry on the same plan."""
    media_runtime_service, _ = empty_query_media_factory()
    first_frame_path = tmp_path / "first.png"
    wider_frame_path = tmp_path / "wider.png"
    Image.new("L", (2, 2)).save(first_frame_path)
    Image.new("L", (3, 2)).save(wider_frame_path)
    preview_plan_record = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            order="explicit",
            source={"kind": "host_paths", "paths": [str(first_frame_path), str(wider_frame_path), str(first_frame_path)]},
        ),
    )
    assert not preview_plan_record.is_import_allowed
    assert preview_plan_record.planned_asset_count == 1
    assert preview_plan_record.import_plan_blocker_messages == ["duplicate_requires_selection", "image_structure_conflict"]
    assert preview_plan_record.import_plan_item_records[2].duplicate_source_index == 0
    assert preview_plan_record.import_plan_item_records[2].plan_blocker_messages == ["duplicate_requires_selection"]


def test_library_reuses_registered_fields_but_checks_physical_identity(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    media_runtime_service, _ = media_runtime_factory()
    media_asset_identifier, _, asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    monkeypatch.setattr(
        decoding,
        "probe_media_input",
        lambda *operation_call_arguments, **probe_keyword_options: pytest.fail("Library copy must use registered fields"),
    )
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(
            media_type="sequence",
            source={"kind": "images", "items": [{"asset_id": media_asset_identifier, "expected_version": asset_row_version}]},
        ),
    )
    assert (
        import_preview_plan.is_import_allowed
        and import_preview_plan.import_plan_item_records[0].planned_action_kind == "copy"
        and import_preview_plan.import_plan_item_records[0].source_sample_bit_depth == 16
    )
    (media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr" / "c.0.0.0").write_bytes(b"replaced")
    with pytest.raises(AstroPhotoError) as changed_source_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                source={"kind": "plan", "preview_id": import_preview_plan.import_preview_identifier, "indices": [0]},
            ),
        )
    assert changed_source_error.value.public_error_details["reason"] == "managed_file_changed"


def test_replaced_upload_is_neither_admitted_nor_removed(empty_query_media_factory, fixture_fits_probe):
    media_runtime_service, _ = empty_query_media_factory()
    media_import_input = prepare_uploaded_media_input(media_runtime_service, 1)
    import_preview_plan = build_import_preview(media_runtime_service, media_import_input)
    uploaded_file_identifier = media_import_input.import_source_spec.uploaded_file_items[0].source_upload_id
    media_file_path = prepare_upload_path(media_runtime_service.managed_media_paths, uploaded_file_identifier)
    media_file_path.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError):
        build_import_preview(media_runtime_service, media_import_input)
    with pytest.raises(AstroPhotoError):
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="image",
                source={"kind": "plan", "preview_id": import_preview_plan.import_preview_identifier, "indices": [0]},
            ),
        )
    cancel_import_plan(media_runtime_service, import_preview_plan.import_preview_identifier, operation_caller_scope="workbench")
    release_unclaimed_uploads(media_runtime_service, {uploaded_file_identifier})
    assert media_file_path.read_bytes() == b"changed"


def test_preview_settings_change_invalidates_conversion_plan(empty_query_media_factory, tmp_path):
    media_runtime_service, media_operation_runner = empty_query_media_factory()
    source_file_path = tmp_path / "settings.png"
    Image.new("L", (4, 4)).save(source_file_path)
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(source_file_path)]}),
    )
    assert import_preview_plan.is_import_allowed and import_preview_plan.import_plan_item_records[0].planned_action_kind == "to_zarr"

    media_runtime_service.apply_media_settings(
        media_runtime_service.media_runtime_settings.model_copy(
            update={"max_decoded_bytes": media_runtime_service.media_runtime_settings.max_decoded_bytes + 1}
        )
    )

    with pytest.raises(AstroPhotoError) as invalidated_preview_error:
        commit_import_plan(media_runtime_service, import_preview_plan.import_preview_identifier, "settings-changed")
    assert invalidated_preview_error.value.public_error_details == {"reason": "import_settings_changed"}
    assert not media_operation_runner.media_jobs_by_id
