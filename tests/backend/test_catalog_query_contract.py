import pytest
from types import SimpleNamespace

from astrophoto.api.catalog import filter_listing, filtered_page
from astrophoto.assets.library import PhotographyLibrary, page_limit
from astrophoto.core.errors import StorageError
from astrophoto.api.storage import update_location_policy
from astrophoto.assets.library_rules import properties


def test_project_descendants_keep_hierarchical_order_and_parent_paths(monkeypatch):
    from astrophoto.assets import projects

    rows = [SimpleNamespace(id="b", name="Beta", name_key="beta", parent_id=None),
            SimpleNamespace(id="child", name="Child", name_key="child", parent_id="a"),
            SimpleNamespace(id="a", name="Alpha", name_key="alpha", parent_id=None)]
    monkeypatch.setattr(projects, "describe", lambda _session, row: {"id": row.id})
    assert projects.descendant_entries(None, rows, None, "/") == [
        {"id": "a", "parent_path": ""},
        {"id": "child", "parent_path": "/Alpha"},
        {"id": "b", "parent_path": ""},
    ]
    assert projects.descendant_entries(None, [rows[1]], "a", "/Alpha/") == [
        {"id": "child", "parent_path": "/Alpha"},
    ]


@pytest.mark.parametrize("value", ["bad", "0", "101", None])
def test_page_limit_reports_invalid_input_at_parsing_boundary(value):
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        page_limit({"limit": value})


def test_page_limit_preserves_endpoint_defaults():
    assert page_limit({}) == 100
    assert page_limit({}, default=50) == 50
    assert page_limit({"limit": "1"}) == 1


@pytest.mark.parametrize("value", ["", "name", "newest"])
def test_catalog_rejects_unknown_sort_even_with_no_rows(value):
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        filtered_page([], {"sort": value})
    assert filtered_page([], {})["items"] == []


def test_numeric_catalog_filter_reports_invalid_input_at_parsing_boundary():
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        filter_listing([], "subframe_collection", {"exposure_seconds": "not-a-number"})
    assert filter_listing([{"exposure_seconds": 1.5}], "subframe_collection", {"exposure_seconds": "1.5"}) == [
        {"exposure_seconds": 1.5}
    ]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "1e999"])
def test_numeric_catalog_filter_rejects_nonfinite_values_even_for_an_empty_result(value):
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        filter_listing([], "subframe_collection", {"exposure_seconds": value})


def test_library_matches_parsed_numeric_and_unknown_filters():
    assert PhotographyLibrary._matches(1.5, 1.5)
    assert not PhotographyLibrary._matches(1.5, "unknown")
    assert PhotographyLibrary._matches(None, "unknown")


def test_oversized_numeric_metadata_is_an_input_error():
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        properties({"exposure": 10 ** 400})


@pytest.mark.parametrize("item", [{}, [], None, 123])
def test_location_policy_rejects_non_string_ids_before_accessing_storage(item):
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        update_location_policy(None, None, None, {"expected_revision": 0, "order": [item], "quotas": {}})
