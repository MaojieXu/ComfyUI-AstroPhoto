"""Check conditional fields against both serialization modes."""

import json

from pydantic import TypeAdapter

from astrophoto.api.response import encode_json_result
from astrophoto.schemas.equipment import EquipmentProfileDetailRecord
from astrophoto.schemas.equipment_common import EquipmentDeletionImpactRecord

TEST_RESOURCE_ID = 1


def validate_encoded_projection(output_model_type, expected_output_payload):
    """Validate one output model through MCP-style and HTTP encoders.

    Args:
        output_model_type: Public output model type being projected.
        expected_output_payload: Complete expected serialized payload.
    """
    validated_output_model = output_model_type.model_validate(
        {
            **expected_output_payload,
            "name_key": "internal",
            "first_used_at_utc": None,
        }
    )
    assert (
        validated_output_model.model_dump(
            mode="json",
            by_alias=True,
            warnings="error",
        )
        == expected_output_payload
    )
    response_status_code, encoded_response_body = encode_json_result(
        validated_output_model,
        TypeAdapter(output_model_type),
        200,
        "request",
    )
    assert response_status_code == 200
    assert json.loads(encoded_response_body) == {
        **expected_output_payload,
        "request_id": "request",
    }


def test_required_nulls_and_empty_specifications_survive_both_encoders():
    equipment_record_timestamp_utc = "2026-12-18T09:00:00.000000Z"
    validate_encoded_projection(
        EquipmentProfileDetailRecord,
        {
            "id": TEST_RESOURCE_ID,
            "equipment_type": "camera",
            "name": "Main",
            "product_name": "ASI2600",
            "notes": None,
            "status": "active",
            "row_version": 1,
            "created_at_utc": equipment_record_timestamp_utc,
            "updated_at_utc": equipment_record_timestamp_utc,
            "specifications": {},
            "type_change_allowed": True,
            "has_capture_references": False,
            "usage_summary": [],
        },
    )


def test_blocked_deletion_omits_confirmation_in_both_protocols():
    shared_impact_fields = {
        "id": TEST_RESOURCE_ID,
        "row_version": 1,
        "counts": {"equipment_setup": 0, "asset": 0},
    }
    validate_encoded_projection(
        EquipmentDeletionImpactRecord,
        {
            **shared_impact_fields,
            "counts": {"equipment_setup": 0, "asset": 1},
            "allowed": False,
            "blockers": ["asset"],
        },
    )
    validate_encoded_projection(
        EquipmentDeletionImpactRecord,
        {
            **shared_impact_fields,
            "allowed": True,
            "blockers": [],
            "confirmation": "opaque",
        },
    )
