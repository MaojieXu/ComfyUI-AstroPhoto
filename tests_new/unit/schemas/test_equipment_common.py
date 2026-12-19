import pytest
from pydantic import ValidationError

from astrophoto_new.api.request import RequestData
from astrophoto_new.api.routes.equipment_queries import EquipmentListQuery, EquipmentUsageQuery, SetupListQuery, SetupUsageQuery
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPage
from astrophoto_new.schemas.equipment_common import DeleteInput, DeletionImpact, EquipmentUsageInput, UsagePage
from astrophoto_new.schemas.equipment_setup import SetupListInput, SetupUsageInput

ID = 1


@pytest.mark.parametrize(("key", "maximum"), [("name", 128), ("product_name", 256), ("notes", 2000)])
def test_normalize_before_counting_code_points(key, maximum):
    data = {"equipment_type": "camera", "name": "X", "product_name": "Y"}
    data[key] = " " + "星" * maximum + " "
    assert getattr(EquipmentCreate.model_validate(data), key) == "星" * maximum
    data[key] = "星" * (maximum + 1)
    with pytest.raises(ValidationError):
        EquipmentCreate.model_validate(data)


def test_display_fields_keep_internal_spacing_and_notes_allow_lines():
    item = EquipmentCreate(equipment_type="filter", name=" Ha  1 ", product_name=" A ", notes=" a\nb ")
    assert (item.name, item.product_name, item.notes) == ("Ha  1", "A", "a\nb")
    for field in ("name", "product_name"):
        for text in (" ", "a\nb", "a\rb", "a\u2028b"):
            with pytest.raises(ValidationError):
                EquipmentCreate.model_validate({**item.model_dump(), field: text})


@pytest.mark.parametrize("query", [EquipmentListQuery, SetupListQuery, EquipmentUsageQuery, SetupUsageQuery])
def test_http_limit_is_a_decimal_string(query):
    def parse(limit):
        return (
            RequestData({}, (("limit", limit),), b"")
            .parse(path_model=None, query_model=query, body_model=None, required=False, agent=False)
            .query
        )

    assert parse("1").limit == 1
    if query is not EquipmentListQuery:
        with pytest.raises(AstroPhotoError):
            parse("1.0")
        return
    assert parse("200").limit == 200
    for value in ("", " 1", "+1", "1.0", "1e2", "１", "0", "201"):
        with pytest.raises(AstroPhotoError):
            parse(value)


def test_list_and_usage_filters_are_distinct():
    assert EquipmentListInput().model_dump() == {"limit": 50, "q": "", "sort": "created", "direction": "desc", "status": "active"}
    assert SetupListInput(q="  %_  ", status="all", sort="name", direction="asc").q == "%_"
    assert EquipmentUsageInput(relation="equipment_setup").relation == "equipment_setup"
    for model, data in (
        (EquipmentListInput, {"q": "cam", "exact_name": "Main"}),
        (EquipmentListInput, {"status": "archived"}),
        (EquipmentListInput, {"type": "camera,other"}),
        (EquipmentListInput, {"sort": "original"}),
        (SetupListInput, {"direction": "newest"}),
        (EquipmentListInput, {"q": "x" * 257}),
        (SetupListInput, {"type": "filter"}),
        (SetupUsageInput, {"relation": "equipment_setup"}),
        (EquipmentUsageInput, {"relation": "asset"}),
    ):
        with pytest.raises(ValidationError):
            model.model_validate(data)


@pytest.mark.parametrize(
    "data", [{"after": ""}, {"after": " "}, {"after": None}, {"limit": True}, {"limit": "1"}, {"limit": 0}, {"limit": 201}]
)
def test_native_page_input_is_strict(data):
    with pytest.raises(ValidationError):
        EquipmentListInput.model_validate(data)


def test_empty_pages_still_require_counts_and_cursor():
    assert UsagePage(counts={}, items=[], next_cursor=None).model_dump() == {"counts": {}, "items": [], "next_cursor": None}
    assert UsagePage(counts={"asset": 0}, items=[], next_cursor=None).counts == {"asset": 0}
    for model, data in (
        (UsagePage, {"counts": {"equipment_setup": -1}, "items": [], "next_cursor": None}),
        (UsagePage, {"counts": {"unknown": 0}, "items": [], "next_cursor": None}),
        (EquipmentPage, {"items": [], "next_cursor": None}),
        (EquipmentPage, {"items": [], "total": 0}),
        (EquipmentPage, {"items": [], "total": -1, "next_cursor": None}),
    ):
        with pytest.raises(ValidationError):
            model.model_validate(data)


@pytest.mark.parametrize("version", [0, -1, True, "1", 1.0, None])
def test_version_is_a_positive_integer(version):
    with pytest.raises(ValidationError):
        DeleteInput(expected_version=version, confirmation="opaque")


def test_delete_requires_confirmation_and_consistent_impact():
    assert DeleteInput(expected_version=1, confirmation="opaque").confirmation == "opaque"
    for extra in ({}, {"token": "old"}, {"confirmation": " "}, {"confirmation": None}):
        with pytest.raises(ValidationError):
            DeleteInput(expected_version=1, **extra)
    for fields in (
        {"allowed": True, "blockers": []},
        {"allowed": True, "blockers": ["capture_history"], "confirmation": "opaque"},
        {"allowed": False, "blockers": []},
        {"allowed": False, "blockers": ["equipment_setup"], "confirmation": "opaque"},
        {"allowed": False, "blockers": ["capture_history"], "confirmation": None},
    ):
        with pytest.raises(ValidationError):
            DeletionImpact(id=ID, row_version=1, counts={}, **fields)
