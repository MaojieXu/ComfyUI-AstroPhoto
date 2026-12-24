"""Check equipment normalization and identity rules."""

from astrophoto.domain.equipment import name_key


def test_name_key_trims_and_casefolds_names():
    assert name_key("  NGC 7000  ") == "ngc 7000"
