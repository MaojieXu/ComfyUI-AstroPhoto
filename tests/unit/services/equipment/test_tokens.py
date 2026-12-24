from dataclasses import replace

import pytest

from astrophoto.core.constants import DELETE_CONFIRMATION_TTL_SECONDS
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.equipment import EquipmentListInput
from astrophoto.schemas.equipment_common import EquipmentUsageInput
from astrophoto.schemas.equipment_setup import SetupListInput
from astrophoto.services.equipment.tokens import MAX_EQUIPMENT_TOKEN_LENGTH, DeletionScope, EquipmentTokens

ID = 1
OTHER = 2
KEY = ("straße".casefold(), ID)
SCOPE = DeletionScope("equipment_setups", ID, 3, member_ids=(OTHER,))


@pytest.fixture
def tokens():
    return EquipmentTokens("runtime", "instance")


def test_normalized_filter_and_position_are_bound_but_page_size_can_change(tokens):
    query = EquipmentListInput(q="Straße", type="camera", sort="name", direction="asc")
    assert tokens.list_key(query) is None
    assert tokens.list_cursor(query, None) is None
    cursor = tokens.list_cursor(query, KEY)
    same = EquipmentListInput(q=" STRASSE ", type="camera", sort="name", direction="asc", limit=1, after=cursor)
    assert tokens.list_key(same) == KEY
    for change in ({"type": "filter"}, {"status": "all"}, {"sort": "created"}, {"direction": "desc"}, {"q": "x"}):
        with pytest.raises(AstroPhotoError) as caught:
            tokens.list_key(same.model_copy(update=change))
        assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
        assert caught.value.details == {"fields": {"after": "invalid_cursor"}}


def test_usage_cursor_binds_target_and_relation(tokens):
    query = EquipmentUsageInput()
    assert tokens.usage_key(ID, query) is None
    cursor = tokens.usage_cursor(ID, query, OTHER)
    assert tokens.usage_key(ID, EquipmentUsageInput(after=cursor)) == OTHER
    with pytest.raises(AstroPhotoError):
        tokens.usage_key(OTHER, EquipmentUsageInput(after=cursor))
    with pytest.raises(AstroPhotoError):
        tokens.usage_key(ID, EquipmentUsageInput(after=cursor, relation="equipment_setup"))


def test_resource_and_purpose_separation(tokens):
    cursor = tokens.list_cursor(EquipmentListInput(), KEY)
    confirmation = tokens.confirmation(SCOPE)
    with pytest.raises(AstroPhotoError):
        tokens.list_key(SetupListInput(after=cursor))
    with pytest.raises(AstroPhotoError):
        tokens.usage_key(ID, EquipmentUsageInput(after=cursor))
    with pytest.raises(AstroPhotoError):
        tokens.list_key(EquipmentListInput(after=confirmation))
    with pytest.raises(AstroPhotoError) as caught:
        tokens.verify_confirmation(SCOPE, cursor)
    assert caught.value.details == {"reason": "confirmation_invalid"}


def test_even_a_shared_key_cannot_cross_runtime_or_database(tokens):
    confirmation = tokens.confirmation(SCOPE)
    cursor = tokens.list_cursor(EquipmentListInput(), KEY)
    for other in (replace(tokens, runtime_id="other"), replace(tokens, instance_id="other"), EquipmentTokens("runtime", "instance")):
        with pytest.raises(AstroPhotoError):
            other.verify_confirmation(SCOPE, confirmation)
        with pytest.raises(AstroPhotoError):
            other.list_key(EquipmentListInput(after=cursor))


def test_confirmation_requires_same_deletion_facts(tokens):
    token = tokens.confirmation(SCOPE)
    tokens.verify_confirmation(SCOPE, token)
    for changed in (
        SCOPE._replace(resource="equipment"),
        SCOPE._replace(resource_id=OTHER),
        SCOPE._replace(row_version=4),
        SCOPE._replace(member_ids=()),
    ):
        with pytest.raises(AstroPhotoError) as caught:
            tokens.verify_confirmation(changed, token)
        assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert caught.value.details == {"reason": "confirmation_invalid"}


def test_expiry_boundary_uses_monotonic_nanoseconds():
    now = 100
    tokens = EquipmentTokens("runtime", "instance", clock=lambda: now)
    token = tokens.confirmation(SCOPE)
    now += DELETE_CONFIRMATION_TTL_SECONDS * 1_000_000_000 - 1
    tokens.verify_confirmation(SCOPE, token)
    now += 1
    with pytest.raises(AstroPhotoError):
        tokens.verify_confirmation(SCOPE, token)


def test_signed_position_still_requires_a_canonical_target_id(tokens):
    query = SetupListInput()
    cursor = tokens.list_cursor(query, ("night", "malformed"))
    with pytest.raises(AstroPhotoError) as caught:
        tokens.list_key(SetupListInput(after=cursor))
    assert caught.value.details == {"fields": {"after": "invalid_cursor"}}


def test_malformed_or_modified_tokens_do_not_echo_input(tokens):
    cursor = tokens.list_cursor(EquipmentListInput(), KEY)
    confirmation = tokens.confirmation(SCOPE)
    for bad in ("private", "改.签名", "x" * (MAX_EQUIPMENT_TOKEN_LENGTH + 1), cursor + "a", "0" + confirmation):
        with pytest.raises(AstroPhotoError) as invalid:
            tokens.list_key(EquipmentListInput(after=bad))
        assert invalid.value.details == {"fields": {"after": "invalid_cursor"}}
        with pytest.raises(AstroPhotoError) as denied:
            tokens.verify_confirmation(SCOPE, bad)
        assert denied.value.details == {"reason": "confirmation_invalid"}
        assert bad not in str(denied.value)
