import pytest

from astrophoto_new.core.json_codec import JsonObjectRequired, decode_json_object


@pytest.mark.parametrize("payload", [b"{", b"\xff", b'{"v":NaN}', b'{"v":Infinity}', b'{"v":-Infinity}', b'{"v":[1e999]}'])
def test_invalid_or_nonfinite_json_is_rejected(payload):
    with pytest.raises(ValueError):
        decode_json_object(payload)


@pytest.mark.parametrize("payload", [b"[]", b"null", b"123"])
def test_wrong_root_is_distinct_from_malformed_json(payload):
    with pytest.raises(JsonObjectRequired):
        decode_json_object(payload)
