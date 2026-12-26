"""Validate strict HTTP decimal parsing for media query models."""

import pytest
from pydantic import ValidationError

from astrophoto.api.routes.media_queries import (
    MediaPageQueryModel,
    OperationListQueryModel,
)


@pytest.mark.parametrize(("encoded_limit_text", "expected_maximum_item_count"), [("1", 1), ("50", 50), ("200", 200)])
def test_media_page_query_limit_parses_ascii_decimal(encoded_limit_text, expected_maximum_item_count):
    """Accept canonical ASCII decimal page sizes from HTTP query strings."""
    parsed_query_model = MediaPageQueryModel.model_validate({"limit": encoded_limit_text})
    assert parsed_query_model.maximum_item_count == expected_maximum_item_count


@pytest.mark.parametrize(
    "invalid_limit_input",
    ["0", "00", "01", "-1", "1.5", "", " 1", "\u0661", "\uff11", 1, True],
)
@pytest.mark.parametrize(
    "query_model_type",
    [MediaPageQueryModel, OperationListQueryModel],
)
def test_media_page_query_limit_rejects_noncanonical_decimal(query_model_type, invalid_limit_input):
    """Reject signs, fractions, leading zeroes, non-ASCII digits, and non-string inputs."""
    with pytest.raises(ValidationError):
        query_model_type.model_validate({"limit": invalid_limit_input})


def test_operation_list_query_filters_and_parses_page_limit():
    """Expose operation filters while sharing the strict HTTP page-size parser."""
    parsed_operation_query = OperationListQueryModel.model_validate({"kind": "import", "view": "active", "limit": "25"})
    assert (
        parsed_operation_query.media_operation_kind,
        parsed_operation_query.operation_view_kind,
        parsed_operation_query.maximum_item_count,
    ) == ("import", "active", 25)
