"""Verify import preview selection reuses plans and rejects stale sources."""

import pytest
from PIL import Image
from tests.support.media import create_asset_file, prepare_uploaded_media_input

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.media import MediaImportInput
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview, cancel_import_plan
from astrophoto.services.media.imports.uploads import release_unclaimed_uploads
from astrophoto.storage.media.uploads import resolve_upload_path


def test_selection_reuses_original_indices_and_requires_confirmation_after_reprobe(media_runtime_factory, tmp_path, monkeypatch):
    media_runtime_service, _ = media_runtime_factory()
    test_directory_path = tmp_path / "inputs"
    test_directory_path.mkdir()
    source_file_paths = [test_directory_path / preview_name_value for preview_name_value in ("a.txt", "b.png", "c.png")]
    for media_file_path in source_file_paths:
        Image.new("L", (2, 2)).save(media_file_path, format="PNG")
    (test_directory_path / "d.txt").write_text("ignore me")
    probe_call_paths = []
    probe_media_input = decoding.probe_media_input

    def record_media_probe(media_file_path, *operation_call_arguments, **probe_keyword_options):
        """Record one probe call and delegate to the real media probe.

        Args:
            media_file_path: Candidate media path being probed.
            operation_call_arguments: Positional arguments forwarded to the probe.
            probe_keyword_options: Keyword options forwarded to the probe.
        """
        probe_call_paths.append(media_file_path.name)
        return probe_media_input(media_file_path, *operation_call_arguments, **probe_keyword_options)

    monkeypatch.setattr(decoding, "probe_media_input", record_media_probe)
    first_preview_frame = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source={"kind": "host_directory", "directory": str(test_directory_path)}),
    )
    assert first_preview_frame.is_import_allowed and first_preview_frame.ignored_source_count == 1
    assert (
        first_preview_frame.import_plan_item_records[0].source_display_name == "a.txt"
        and first_preview_frame.import_plan_item_records[0].source_file_format == "png"
    )
    probe_call_paths.clear()

    def update_preview_plan(import_preview_plan, pixel_index_grid, **preview_request_options):
        """Select plan indices with caller-supplied preview edits.

        Args:
            import_preview_plan: Existing preview plan whose indices are selected.
            pixel_index_grid: Selected preview item indices.
            preview_request_options: Additional preview request fields.
        """
        preview_selection_request = {
            "kind": "plan",
            "preview_id": import_preview_plan.import_preview_identifier,
            "indices": pixel_index_grid,
        }
        return build_import_preview(
            media_runtime_service, MediaImportInput(media_type="image", source=preview_selection_request, **preview_request_options)
        )

    second_preview_frame = update_preview_plan(first_preview_frame, [2, 0], notes="updated")
    assert [media_item_record.plan_source_index for media_item_record in second_preview_frame.import_plan_item_records] == [2, 0]
    assert not probe_call_paths
    Image.new("RGB", (8, 8)).save(source_file_paths[2])
    revised_preview_plan = update_preview_plan(second_preview_frame, [2, 0])
    assert (
        not revised_preview_plan.is_import_allowed
        and revised_preview_plan.import_plan_item_records[0].plan_blocker_messages == ["source_changed"]
    )
    assert revised_preview_plan.import_plan_item_records[0].pixel_representation_kind == "rgb"
    confirmed_preview_plan = update_preview_plan(revised_preview_plan, [2], name="renamed")
    assert (
        confirmed_preview_plan.is_import_allowed
        and confirmed_preview_plan.import_plan_item_records[0].planned_asset_name == "renamed"
    )
    assert probe_call_paths == ["c.png"]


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
    (media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit").write_bytes(b"replaced")
    with pytest.raises(AstroPhotoError) as captured_exception_error:
        build_import_preview(
            media_runtime_service,
            MediaImportInput(
                media_type="sequence",
                source={"kind": "plan", "preview_id": import_preview_plan.import_preview_identifier, "indices": [0]},
            ),
        )
    assert captured_exception_error.value.public_error_details["reason"] == "managed_file_changed"


def test_replaced_upload_is_neither_admitted_nor_removed(media_runtime_factory, fixture_fits_probe):
    media_runtime_service, _ = media_runtime_factory()
    media_import_input = prepare_uploaded_media_input(media_runtime_service, 1)
    import_preview_plan = build_import_preview(media_runtime_service, media_import_input)
    uploaded_file_identifier = media_import_input.import_source_spec.uploaded_file_items[0].source_upload_id
    media_file_path = resolve_upload_path(media_runtime_service.managed_media_paths, uploaded_file_identifier)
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
    cancel_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, operation_caller_scope="workbench"
    )
    release_unclaimed_uploads(media_runtime_service, {uploaded_file_identifier})
    assert media_file_path.read_bytes() == b"changed"


def test_preview_settings_change_invalidates_conversion_plan(media_runtime_factory, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "settings.png"
    Image.new("L", (4, 4)).save(source_file_path)
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(source_file_path)]}),
    )
    assert (
        import_preview_plan.is_import_allowed
        and import_preview_plan.import_plan_item_records[0].planned_action_kind == "to_fits"
    )

    media_runtime_service.apply_media_settings(
        media_runtime_service.media_runtime_settings.model_copy(
            update={"max_decoded_bytes": media_runtime_service.media_runtime_settings.max_decoded_bytes + 1}
        )
    )

    with pytest.raises(AstroPhotoError) as invalidated_preview_error:
        commit_import_plan(media_runtime_service, import_preview_plan.import_preview_identifier, "settings-changed")
    assert invalidated_preview_error.value.public_error_details == {"reason": "import_settings_changed"}
    assert not media_operation_runner.media_jobs_by_id
