"""Validate asset filter, query, patch, and summary schema contracts."""

import pytest
from pydantic import MISSING, ValidationError

from astrophoto.schemas.assets import (
    AssetFilePageQueryInput,
    AssetFilterInput,
    AssetMetadataPatchInput,
    AssetPageQueryInput,
    AssetSearchPageQueryInput,
    AssetStatisticsQueryInput,
    AssetSummaryRecord,
    CaptureMetadataInput,
    CaptureMetadataRecord,
)


def test_asset_filters_preserve_omission_and_normalize_search():
    validated_asset_filters = AssetFilterInput.model_validate(
        {"q": "  NGC 7000  ", "media_type": ["sequence"]}
    )
    assert validated_asset_filters.search_query_text == "NGC 7000"
    assert validated_asset_filters.media_type_values == ["sequence"]
    assert validated_asset_filters.frame_type_values is MISSING
    assert validated_asset_filters.calibration_state_values is MISSING
    assert validated_asset_filters.model_dump(by_alias=True) == {
        "media_type": ["sequence"],
        "q": "NGC 7000",
    }
    assert AssetFilterInput(q="  ").search_query_text == ""


@pytest.mark.parametrize(
    "invalid_field_name,invalid_field_value",
    [
        ("exposure_s", 0),
        ("gain", float("nan")),
        ("temperature_c", float("inf")),
        ("bin", 1.5),
        ("media_type", []),
        ("media_type", ["sequence", "sequence"]),
        ("frame_type", ["star"]),
        ("role", ["master", "capture", "master"]),
        ("calibration_state", ["calibrated", "unknown"]),
        ("calibration_state", ["undeclared", "undeclared"]),
        ("filter_id", [True]),
        ("filter_id", [1, 1]),
        ("q", "a\nb"),
        ("q", "x" * 257),
        ("camera_id", True),
        ("camera_id", 0),
        ("origin", None),
    ],
)
def test_asset_filters_reject_invalid_values(
    invalid_field_name,
    invalid_field_value,
):
    with pytest.raises(ValidationError):
        AssetFilterInput.model_validate(
            {invalid_field_name: invalid_field_value}
        )


def test_calibration_state_expresses_all_three_storage_values():
    validated_asset_query = AssetFilterInput(
        calibration_state=["calibrated", "uncalibrated", "undeclared"]
    )
    assert validated_asset_query.calibration_state_values == [
        "calibrated",
        "uncalibrated",
        "undeclared",
    ]


def test_asset_query_and_mcp_search_have_distinct_page_defaults():
    assert AssetPageQueryInput().model_dump(by_alias=True) == {
        "q": "",
        "sort": "created",
        "direction": "desc",
        "limit": 50,
    }
    assert AssetSearchPageQueryInput().maximum_item_count == 10
    assert AssetSearchPageQueryInput(view="summary", limit=200).maximum_item_count == 200
    for invalid_query_field_payload in (
        {"limit": 0},
        {"limit": 201},
        {"limit": "10"},
        {"sort": "original"},
        {"direction": "up"},
    ):
        with pytest.raises(ValidationError):
            AssetPageQueryInput.model_validate(invalid_query_field_payload)


def test_asset_statistics_reuses_filters_without_pagination():
    validated_asset_query = AssetStatisticsQueryInput(
        media_type=["image"],
        group_by="filter",
    )
    assert validated_asset_query.statistics_grouping_kind == "filter"
    with pytest.raises(ValidationError):
        AssetStatisticsQueryInput(media_type=["image"], limit=5)


def test_capture_window_requires_offsets_and_normalizes_to_utc():
    validated_asset_query = AssetFilterInput(
        captured_from="2026-10-01T22:00:00+08:00",
        captured_before="2026-10-01T23:00:00+08:00",
    )
    assert validated_asset_query.captured_from_timestamp == "2026-10-01T14:00:00.000000Z"
    assert validated_asset_query.captured_before_timestamp == "2026-10-01T15:00:00.000000Z"
    for captured_start_text, captured_end_text in (
        ("2026-10-01T12:00:00", "2026-10-01T13:00:00Z"),
        ("2026-10-01T13:00:00Z", "2026-10-01T13:00:00Z"),
        ("2026-10-01T14:00:00Z", "2026-10-01T13:00:00Z"),
    ):
        with pytest.raises(ValidationError):
            AssetFilterInput(
                captured_from=captured_start_text,
                captured_before=captured_end_text,
            )


def test_file_query_requires_parent_version_and_one_position_cursor():
    assert AssetFilePageQueryInput.model_validate({"expected_version": 3, "start_position": 2}).start_file_position == 2
    assert AssetFilePageQueryInput.model_validate({"expected_version": 3, "after": "next"}).after_page_cursor == "next"
    for invalid_query_field_payload in (
        {},
        {"expected_version": 0},
        {"expected_version": True},
        {"expected_version": 1, "after": "page", "start_position": 0},
        {"expected_version": 1, "start_position": -1},
        {"expected_version": 1, "after": None},
    ):
        with pytest.raises(ValidationError):
            AssetFilePageQueryInput.model_validate(invalid_query_field_payload)


def test_capture_fields_distinguish_missing_from_explicit_clear_and_zero():
    created_capture_fields = CaptureMetadataInput(
        gain=0,
        offset=0,
        target=None,
        captured_at="2026-10-01T22:00:00+08:00",
    )
    assert created_capture_fields.sensor_gain_value == 0 and created_capture_fields.sensor_offset_value == 0
    assert created_capture_fields.capture_target_name is None
    assert created_capture_fields.captured_at_timestamp == "2026-10-01T14:00:00.000000Z"
    assert created_capture_fields.exposure_duration_seconds is MISSING
    assert created_capture_fields.model_dump(by_alias=True) == {
        "target": None,
        "captured_at": "2026-10-01T14:00:00.000000Z",
        "gain": 0.0,
        "offset": 0.0,
    }


@pytest.mark.parametrize(
    "invalid_field_name,invalid_field_value",
    [
        ("exposure_s", 0),
        ("gain", float("inf")),
        ("offset", float("nan")),
        ("iso", True),
        ("bin", 0),
        ("bin", 1.5),
        ("bin", True),
        ("f_number", -1.0),
        ("target", "  "),
    ],
)
def test_capture_fields_reject_invalid_values(
    invalid_field_name,
    invalid_field_value,
):
    with pytest.raises(ValidationError):
        CaptureMetadataInput.model_validate(
            {invalid_field_name: invalid_field_value}
        )


def test_asset_patch_keeps_false_null_zero_and_omission_distinct():
    validated_asset_patch = AssetMetadataPatchInput(
        expected_version=2,
        is_calibrated=False,
        frame_type=None,
        capture_fields={"gain": 0},
    )
    assert validated_asset_patch.is_asset_calibrated is False
    assert validated_asset_patch.asset_frame_type is None
    assert validated_asset_patch.asset_role_kind is MISSING
    assert validated_asset_patch.capture_metadata_fields.sensor_gain_value == 0
    assert validated_asset_patch.capture_metadata_fields.sensor_offset_value is MISSING
    assert validated_asset_patch.model_dump(by_alias=True) == {
        "expected_version": 2,
        "frame_type": None,
        "is_calibrated": False,
        "capture_fields": {"gain": 0.0},
        "historical": False,
    }


def test_asset_patch_requires_real_changes_and_equipment_basis():
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2)
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2, capture_fields={})
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2, camera_id=4)

    validated_asset_patch = AssetMetadataPatchInput(
        expected_version=2,
        camera_id=4,
        equipment_basis={"devices": [{"id": 4, "row_version": 1}]},
    )
    assert validated_asset_patch.equipment_association_basis.device_version_references[0].equipment_profile_identifier == 4
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2, name="Ha", equipment_basis={"devices": []})
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2, notes="text", confirmation="unused")
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(expected_version=2, frame_type="dark", confirmation="unused")


def test_asset_patch_rejects_duplicate_equipment_versions_and_internal_fields():
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput(
            expected_version=2,
            filter_id=5,
            equipment_basis={"devices": [{"id": 5, "row_version": 1}, {"id": 5, "row_version": 1}]},
        )
    with pytest.raises(ValidationError):
        AssetMetadataPatchInput.model_validate({"expected_version": 1, "name": "Ha", "asset_id": 9})


def test_output_schema_requires_explicit_nullable_projection_and_omits_missing_capture_fields():
    asset_summary_payload = {
        "id": 1,
        "name": "Ha",
        "media_type": "image",
        "role": "capture",
        "is_calibrated": False,
        "frame_type": None,
        "origin": "imported",
        "row_version": 1,
        "file_count": 1,
        "excluded_count": 0,
        "created_at_utc": "2026-10-01T14:00:00.000000Z",
        "updated_at_utc": "2026-10-01T14:00:00.000000Z",
        "target": None,
        "captured_at": None,
        "filter_id": None,
        "gain": None,
        "temperature_c": None,
        "bin": None,
        "primary_optics_name": None,
        "camera_name": None,
        "filter_name": None,
        "exposure_s": None,
        "total_exposure_s": None,
        "unexcluded_exposure_s": None,
        "match": None,
    }
    validated_asset_summary = AssetSummaryRecord.model_validate(
        {**asset_summary_payload, "name_key": "internal"}
    )
    assert validated_asset_summary.model_dump(by_alias=True) == asset_summary_payload
    assert CaptureMetadataRecord.model_validate({"gain": 0}).model_dump(by_alias=True) == {"gain": 0.0}
    with pytest.raises(ValidationError):
        AssetSummaryRecord.model_validate(
            {
                summary_field_name: summary_field_value
                for summary_field_name, summary_field_value in asset_summary_payload.items()
                if summary_field_name != "is_calibrated"
            }
        )
    with pytest.raises(ValidationError):
        AssetSummaryRecord.model_validate({**asset_summary_payload, "id": True})
    AssetSummaryRecord.model_json_schema(mode="serialization")
