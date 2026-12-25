"""Validate asset filter, query, patch, and summary schema contracts."""

import pytest
from pydantic import MISSING, ValidationError

from astrophoto.schemas.assets import (
    AssetFilters,
    AssetPatch,
    AssetQuery,
    AssetSearchQuery,
    AssetStatisticsQuery,
    AssetSummary,
    CaptureFieldsInput,
    CaptureFieldsOutput,
    FileQuery,
)


def test_asset_filters_preserve_omission_and_normalize_search():
    validated_asset_filters = AssetFilters.model_validate(
        {"q": "  NGC 7000  ", "media_type": ["sequence"]}
    )
    assert validated_asset_filters.q == "NGC 7000"
    assert validated_asset_filters.media_type == ["sequence"]
    assert validated_asset_filters.frame_type is MISSING
    assert validated_asset_filters.calibration_state is MISSING
    assert validated_asset_filters.model_dump() == {
        "media_type": ["sequence"],
        "q": "NGC 7000",
    }
    assert AssetFilters(q="  ").q == ""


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
        AssetFilters.model_validate(
            {invalid_field_name: invalid_field_value}
        )


def test_calibration_state_expresses_all_three_storage_values():
    validated_asset_query = AssetFilters(
        calibration_state=["calibrated", "uncalibrated", "undeclared"]
    )
    assert validated_asset_query.calibration_state == [
        "calibrated",
        "uncalibrated",
        "undeclared",
    ]


def test_asset_query_and_mcp_search_have_distinct_page_defaults():
    assert AssetQuery().model_dump() == {"q": "", "sort": "created", "direction": "desc", "limit": 50}
    assert AssetSearchQuery().limit == 10
    assert AssetSearchQuery(view="summary", limit=200).limit == 200
    for invalid_query_field_payload in (
        {"limit": 0},
        {"limit": 201},
        {"limit": "10"},
        {"sort": "original"},
        {"direction": "up"},
    ):
        with pytest.raises(ValidationError):
            AssetQuery.model_validate(invalid_query_field_payload)


def test_asset_statistics_reuses_filters_without_pagination():
    validated_asset_query = AssetStatisticsQuery(
        media_type=["image"],
        group_by="filter",
    )
    assert validated_asset_query.group_by == "filter"
    with pytest.raises(ValidationError):
        AssetStatisticsQuery(media_type=["image"], limit=5)


def test_capture_window_requires_offsets_and_normalizes_to_utc():
    validated_asset_query = AssetFilters(
        captured_from="2026-10-01T22:00:00+08:00",
        captured_before="2026-10-01T23:00:00+08:00",
    )
    assert validated_asset_query.captured_from == "2026-10-01T14:00:00.000000Z"
    assert validated_asset_query.captured_before == "2026-10-01T15:00:00.000000Z"
    for captured_start_text, captured_end_text in (
        ("2026-10-01T12:00:00", "2026-10-01T13:00:00Z"),
        ("2026-10-01T13:00:00Z", "2026-10-01T13:00:00Z"),
        ("2026-10-01T14:00:00Z", "2026-10-01T13:00:00Z"),
    ):
        with pytest.raises(ValidationError):
            AssetFilters(
                captured_from=captured_start_text,
                captured_before=captured_end_text,
            )


def test_file_query_requires_parent_version_and_one_position_cursor():
    assert FileQuery(expected_version=3, start_position=2).start_position == 2
    assert FileQuery(expected_version=3, after="next").after == "next"
    for invalid_query_field_payload in (
        {},
        {"expected_version": 0},
        {"expected_version": True},
        {"expected_version": 1, "after": "page", "start_position": 0},
        {"expected_version": 1, "start_position": -1},
        {"expected_version": 1, "after": None},
    ):
        with pytest.raises(ValidationError):
            FileQuery.model_validate(invalid_query_field_payload)


def test_capture_fields_distinguish_missing_from_explicit_clear_and_zero():
    created_capture_fields = CaptureFieldsInput(
        gain=0,
        offset=0,
        target=None,
        captured_at="2026-10-01T22:00:00+08:00",
    )
    assert created_capture_fields.gain == 0 and created_capture_fields.offset == 0
    assert created_capture_fields.target is None
    assert created_capture_fields.captured_at == "2026-10-01T14:00:00.000000Z"
    assert created_capture_fields.exposure_s is MISSING
    assert created_capture_fields.model_dump() == {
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
        CaptureFieldsInput.model_validate(
            {invalid_field_name: invalid_field_value}
        )


def test_asset_patch_keeps_false_null_zero_and_omission_distinct():
    validated_asset_patch = AssetPatch(
        expected_version=2,
        is_calibrated=False,
        frame_type=None,
        capture_fields={"gain": 0},
    )
    assert validated_asset_patch.is_calibrated is False
    assert validated_asset_patch.frame_type is None
    assert validated_asset_patch.role is MISSING
    assert validated_asset_patch.capture_fields.gain == 0
    assert validated_asset_patch.capture_fields.offset is MISSING
    assert validated_asset_patch.model_dump() == {
        "expected_version": 2,
        "frame_type": None,
        "is_calibrated": False,
        "capture_fields": {"gain": 0.0},
        "historical": False,
    }


def test_asset_patch_requires_real_changes_and_equipment_basis():
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2)
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2, capture_fields={})
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2, camera_id=4)

    validated_asset_patch = AssetPatch(
        expected_version=2,
        camera_id=4,
        equipment_basis={"devices": [{"id": 4, "row_version": 1}]},
    )
    assert validated_asset_patch.equipment_basis.devices[0].id == 4
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2, name="Ha", equipment_basis={"devices": []})
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2, notes="text", confirmation="unused")
    with pytest.raises(ValidationError):
        AssetPatch(expected_version=2, frame_type="dark", confirmation="unused")


def test_asset_patch_rejects_duplicate_equipment_versions_and_internal_fields():
    with pytest.raises(ValidationError):
        AssetPatch(
            expected_version=2,
            filter_id=5,
            equipment_basis={"devices": [{"id": 5, "row_version": 1}, {"id": 5, "row_version": 1}]},
        )
    with pytest.raises(ValidationError):
        AssetPatch.model_validate({"expected_version": 1, "name": "Ha", "asset_id": 9})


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
    validated_asset_summary = AssetSummary.model_validate(
        {**asset_summary_payload, "name_key": "internal"}
    )
    assert validated_asset_summary.model_dump() == asset_summary_payload
    assert CaptureFieldsOutput(gain=0).model_dump() == {"gain": 0.0}
    with pytest.raises(ValidationError):
        AssetSummary.model_validate(
            {
                summary_field_name: summary_field_value
                for summary_field_name, summary_field_value in asset_summary_payload.items()
                if summary_field_name != "is_calibrated"
            }
        )
    with pytest.raises(ValidationError):
        AssetSummary.model_validate({**asset_summary_payload, "id": True})
    AssetSummary.model_json_schema(mode="serialization")
