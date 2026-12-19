"""Check conditional fields against both serialization modes."""

import json

from pydantic import TypeAdapter

from astrophoto_new.api.response import encode_result
from astrophoto_new.schemas.equipment import EquipmentDetail
from astrophoto_new.schemas.equipment_common import DeletionImpact

ID = 1


def assert_projection(output, data):
    result = output.model_validate({**data, "name_key": "internal", "first_used_at_utc": None})
    assert result.model_dump(mode="json", by_alias=True, warnings="error") == data
    status, raw = encode_result(result, TypeAdapter(output), 200, "request")
    assert status == 200 and json.loads(raw) == {**data, "request_id": "request"}


def test_required_nulls_and_empty_specifications_survive_both_encoders():
    stamp = "2026-12-18T09:00:00.000000Z"
    assert_projection(
        EquipmentDetail,
        {
            "id": ID,
            "equipment_type": "camera",
            "name": "Main",
            "product_name": "ASI2600",
            "notes": None,
            "status": "active",
            "row_version": 1,
            "created_at_utc": stamp,
            "updated_at_utc": stamp,
            "specifications": {},
            "type_change_allowed": True,
            "has_capture_references": False,
            "usage_summary": [],
        },
    )


def test_blocked_deletion_omits_confirmation_in_both_protocols():
    common = {"id": ID, "row_version": 1, "counts": {"equipment_setup": 0, "asset": 0}}
    assert_projection(
        DeletionImpact, {**common, "counts": {"equipment_setup": 0, "asset": 1}, "allowed": False, "blockers": ["asset"]}
    )
    assert_projection(DeletionImpact, {**common, "allowed": True, "blockers": [], "confirmation": "opaque"})
