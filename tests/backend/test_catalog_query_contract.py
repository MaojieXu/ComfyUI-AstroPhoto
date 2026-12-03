import pytest
from pydantic import TypeAdapter, ValidationError

from astrophoto.assets.catalog.queries import filter_listing
from astrophoto.assets.catalog.schemas import CatalogQuery, DirectoryRequest, MembersQuery, ResourcePatch, ResourcePath
from astrophoto.assets.library.queries import matches
from astrophoto.assets.pagination import PageLimit
from astrophoto.core.errors import StorageError
from astrophoto.api.storage import update_location_policy
from astrophoto.assets.library.schemas import AssetProperties


@pytest.mark.parametrize("value", ["bad", "0", "101", None])
def test_page_limit_reports_invalid_input_at_parsing_boundary(value):
    with pytest.raises(ValidationError):
        TypeAdapter(PageLimit).validate_python(value)


def test_page_limit_preserves_endpoint_defaults():
    assert CatalogQuery().limit == 100
    assert MembersQuery().limit == 50
    assert MembersQuery(limit="1").limit == 1


@pytest.mark.parametrize("value", ["", "name", "newest"])
def test_catalog_rejects_unknown_sort_even_with_no_rows(value):
    with pytest.raises(ValidationError):
        CatalogQuery(sort=value)


def test_numeric_catalog_filter_reports_invalid_input_at_parsing_boundary():
    with pytest.raises(ValidationError):
        CatalogQuery(exposure_seconds="not-a-number")
    filters = CatalogQuery(exposure_seconds="1.5").model_dump(exclude_unset=True)
    assert filter_listing([{"exposure_seconds": 1.5}], "subframe_collection", filters) == [
        {"exposure_seconds": 1.5}
    ]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "1e999"])
def test_numeric_catalog_filter_rejects_nonfinite_values_even_for_an_empty_result(value):
    with pytest.raises(ValidationError):
        CatalogQuery(exposure_seconds=value)


def test_library_matches_parsed_numeric_and_unknown_filters():
    assert matches(1.5, 1.5)
    assert not matches(1.5, "unknown")
    assert matches(None, "unknown")


def test_catalog_patch_accepts_only_fields_for_the_url_resource():
    resource_id = "00000000-0000-0000-0000-000000000001"
    adapter = TypeAdapter(ResourcePatch)
    path = ResourcePath(resource="subframe_collection", id=resource_id)
    assert adapter.validate_python({"frame_type": "bias"}, context={"path": path}).frame_type == "bias"
    path = ResourcePath(resource="video", id=resource_id)
    with pytest.raises(ValidationError):
        adapter.validate_python({"frame_type": "bias"}, context={"path": path})


@pytest.mark.parametrize("path", [None, True, ["folder"]])
def test_directory_source_preserves_invalid_storage_path_error(path):
    with pytest.raises(StorageError, match="INVALID_STORAGE_PATH"):
        DirectoryRequest(path=path)


def test_oversized_numeric_metadata_is_an_input_error():
    with pytest.raises(ValidationError):
        AssetProperties(exposure=10 ** 400)


@pytest.mark.parametrize("item", [{}, [], None, 123])
def test_location_policy_rejects_non_string_ids_before_accessing_storage(item):
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        update_location_policy(None, None, None, {"expected_revision": 0, "order": [item], "quotas": {}})
