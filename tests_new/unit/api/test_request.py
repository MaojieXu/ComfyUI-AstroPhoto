import pytest

from astrophoto_new.api.request import RequestData, decode_body
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.schemas.common import IdPath, InputModel, QueryModel


class Body(InputModel):
    value: int


class Query(QueryModel):
    limit: int


@pytest.mark.parametrize(("payload", "reason"), [(b"[1]", "object_required"), (b'{"a":1e999}', "invalid_json"), (b"\xff", "invalid_json")])
def test_invalid_json(payload, reason):
    with pytest.raises(AstroPhotoError) as caught:
        decode_body(payload, required=True)
    assert caught.value.details == {"location": "body", "validation_type": reason}


def test_empty_body_is_distinct_from_an_explicit_object():
    assert decode_body(b"", required=False) == decode_body(b"{}", required=True) == {}
    with pytest.raises(AstroPhotoError):
        decode_body(b" ", required=True)


def test_path_and_query_conversion_do_not_relax_json_types():
    key = "12345678-1234-1234-1234-123456789abc"
    data = RequestData({"id": key}, (("limit", "3"),), b'{"value":2}')
    parsed = data.parse(path_model=IdPath, query_model=Query, body_model=Body, required=True, agent=False)
    assert (parsed.path.id, parsed.query.limit, parsed.body.value) == (key, 3, 2)
    with pytest.raises(AstroPhotoError) as caught:
        RequestData(data.path, data.query, b'{"value":true}').parse(
            path_model=IdPath, query_model=Query, body_model=Body, required=True, agent=False
        )
    assert caught.value.details["field"] == "value"


@pytest.mark.parametrize(
    "location,data",
    [
        ("query", RequestData({}, (("limit", "1"), ("limit", "2")), b"{}")),
        ("path", RequestData({"id": "not-an-id"}, (), b"{}")),
        ("body", RequestData({}, (), b'{"value":1,"secret_key":0}')),
    ],
)
def test_invalid_fields_exclude_user_input(location, data):
    with pytest.raises(AstroPhotoError) as caught:
        data.parse(
            path_model=IdPath if data.path else None, query_model=Query if data.query else None, body_model=Body, required=True, agent=True
        )
    assert caught.value.details["location"] == location
    assert "secret_key" not in str(caught.value.details)
