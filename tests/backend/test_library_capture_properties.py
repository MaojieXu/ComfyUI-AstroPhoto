import pytest
from pydantic import ValidationError

from astrophoto.assets.library.schemas import AssetProperties


def test_iso_and_readout_mode_are_separate_optional_capture_properties():
    assert AssetProperties(iso=800, gain=100, readout_mode="High Gain").model_dump(exclude_unset=True) == {
        "iso": 800, "gain": 100, "readout_mode": "High Gain"
    }
    assert AssetProperties(iso=None, readout_mode=None).model_dump(exclude_unset=True) == {"iso": None, "readout_mode": None}


@pytest.mark.parametrize("value", [-1, float("nan"), True, "800"])
def test_invalid_iso_is_rejected(value):
    with pytest.raises(ValidationError):
        AssetProperties(iso=value)
