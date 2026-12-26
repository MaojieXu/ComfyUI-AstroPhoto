"""Verify authenticated equipment cursors and deletion confirmations."""

from dataclasses import replace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as hypothesis_text_strategies

from astrophoto.core.constants import DELETE_CONFIRMATION_TTL_SECONDS
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.equipment import EquipmentListInput
from astrophoto.schemas.equipment_common import EquipmentUsageInput
from astrophoto.schemas.equipment_setup import EquipmentSetupListInput
from astrophoto.services.equipment.tokens import (
    MAX_EQUIPMENT_TOKEN_CHARACTERS,
    EquipmentDeletionScope,
    EquipmentTokenCodec,
)

PRIMARY_RESOURCE_ID = 1
OTHER_RESOURCE_ID = 2
SAMPLE_CURSOR_KEY = ("straße".casefold(), PRIMARY_RESOURCE_ID)
SAMPLE_DELETION_SCOPE = EquipmentDeletionScope(
    "equipment_setups",
    PRIMARY_RESOURCE_ID,
    3,
    setup_member_ids=(PRIMARY_RESOURCE_ID, OTHER_RESOURCE_ID),
)
UNICODE_SEARCH_TEXT_STRATEGY = hypothesis_text_strategies.text(
    alphabet=hypothesis_text_strategies.characters(blacklist_categories=("Cs", "Cc")),
    min_size=1,
    max_size=24,
).filter(lambda sampled_search_text: bool(sampled_search_text.strip()))
NON_ASCII_TOKEN_TEXT_STRATEGY = hypothesis_text_strategies.text(
    alphabet=hypothesis_text_strategies.characters(blacklist_categories=("Cs", "Cc")).filter(
        lambda sampled_token_character: not sampled_token_character.isascii()
    ),
    min_size=1,
    max_size=24,
)


@pytest.fixture(scope="module")
def equipment_token_codec() -> EquipmentTokenCodec:
    """Create one codec bound to a fixed runtime and library instance."""
    return EquipmentTokenCodec("runtime", "instance")


def test_normalized_filter_and_position_are_bound_but_page_size_can_change(
    equipment_token_codec,
):
    """Bind normalized filters and position while allowing a page-size change."""
    equipment_list_query = EquipmentListInput(q="Straße", type="camera", sort="name", direction="asc")
    assert equipment_token_codec.decode_list_cursor(equipment_list_query) is None
    assert equipment_token_codec.encode_list_cursor(equipment_list_query, None) is None
    list_cursor_token = equipment_token_codec.encode_list_cursor(equipment_list_query, SAMPLE_CURSOR_KEY)
    equivalent_list_query = EquipmentListInput(
        q=" STRASSE ",
        type="camera",
        sort="name",
        direction="asc",
        limit=1,
        after=list_cursor_token,
    )
    assert equipment_token_codec.decode_list_cursor(equivalent_list_query) == SAMPLE_CURSOR_KEY
    for scope_field_update in (
        {"equipment_type_filter": "filter"},
        {"profile_status_filter": "all"},
        {"sort_field_name": "created"},
        {"sort_direction_value": "desc"},
        {"search_query_text": "x"},
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_token_codec.decode_list_cursor(equivalent_list_query.model_copy(update=scope_field_update))
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
        assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


@pytest.mark.parametrize("last_usage_position", [OTHER_RESOURCE_ID, ("asset", OTHER_RESOURCE_ID)])
def test_usage_cursor_binds_target_and_relation(equipment_token_codec, last_usage_position):
    """Bind usage cursors to their target and normalized relation scope."""
    equipment_usage_query = EquipmentUsageInput()
    assert equipment_token_codec.decode_usage_cursor(PRIMARY_RESOURCE_ID, equipment_usage_query) is None
    usage_cursor_token = equipment_token_codec.encode_usage_cursor(PRIMARY_RESOURCE_ID, equipment_usage_query, last_usage_position)
    assert (
        equipment_token_codec.decode_usage_cursor(
            PRIMARY_RESOURCE_ID,
            EquipmentUsageInput(after=usage_cursor_token),
        )
        == last_usage_position
    )
    with pytest.raises(AstroPhotoError):
        equipment_token_codec.decode_usage_cursor(OTHER_RESOURCE_ID, EquipmentUsageInput(after=usage_cursor_token))
    with pytest.raises(AstroPhotoError):
        equipment_token_codec.decode_usage_cursor(
            PRIMARY_RESOURCE_ID,
            EquipmentUsageInput(after=usage_cursor_token, relation="equipment_setup"),
        )


def test_resource_and_purpose_separation(equipment_token_codec):
    """Reject tokens moved between resource families or public purposes."""
    list_cursor_token = equipment_token_codec.encode_list_cursor(EquipmentListInput(), SAMPLE_CURSOR_KEY)
    deletion_confirmation_token = equipment_token_codec.create_deletion_confirmation(SAMPLE_DELETION_SCOPE)
    with pytest.raises(AstroPhotoError):
        equipment_token_codec.decode_list_cursor(EquipmentSetupListInput(after=list_cursor_token))
    with pytest.raises(AstroPhotoError):
        equipment_token_codec.decode_usage_cursor(PRIMARY_RESOURCE_ID, EquipmentUsageInput(after=list_cursor_token))
    with pytest.raises(AstroPhotoError):
        equipment_token_codec.decode_list_cursor(EquipmentListInput(after=deletion_confirmation_token))
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, list_cursor_token)
    assert raised_equipment_error.value.public_error_details == {"reason": "confirmation_invalid"}


def test_shared_key_cannot_cross_runtime_or_database(equipment_token_codec):
    """Reject otherwise valid tokens from another runtime, library, or key."""
    deletion_confirmation_token = equipment_token_codec.create_deletion_confirmation(SAMPLE_DELETION_SCOPE)
    list_cursor_token = equipment_token_codec.encode_list_cursor(EquipmentListInput(), SAMPLE_CURSOR_KEY)
    for foreign_token_codec in (
        replace(equipment_token_codec, runtime_instance_identifier="other-runtime"),
        replace(
            equipment_token_codec,
            library_instance_identifier="other-library",
        ),
        EquipmentTokenCodec("runtime", "instance"),
    ):
        with pytest.raises(AstroPhotoError):
            foreign_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, deletion_confirmation_token)
        with pytest.raises(AstroPhotoError):
            foreign_token_codec.decode_list_cursor(EquipmentListInput(after=list_cursor_token))


def test_confirmation_requires_same_deletion_facts(equipment_token_codec):
    """Bind a confirmation to resource kind, ID, revision, and ordered members."""
    deletion_confirmation_token = equipment_token_codec.create_deletion_confirmation(SAMPLE_DELETION_SCOPE)
    equipment_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, deletion_confirmation_token)
    for changed_deletion_scope in (
        SAMPLE_DELETION_SCOPE._replace(deletion_resource_kind="equipment"),
        SAMPLE_DELETION_SCOPE._replace(deletion_resource_id=OTHER_RESOURCE_ID),
        SAMPLE_DELETION_SCOPE._replace(profile_row_version=4),
        SAMPLE_DELETION_SCOPE._replace(setup_member_ids=()),
        SAMPLE_DELETION_SCOPE._replace(setup_member_ids=(OTHER_RESOURCE_ID, PRIMARY_RESOURCE_ID)),
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_token_codec.verify_deletion_confirmation(changed_deletion_scope, deletion_confirmation_token)
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_equipment_error.value.public_error_details == {"reason": "confirmation_invalid"}


def test_expiry_boundary_uses_monotonic_nanoseconds():
    """Keep a confirmation valid one tick before expiry and reject expiry."""
    monotonic_now_ns = 100
    expiring_token_codec = EquipmentTokenCodec("runtime", "instance", monotonic_ns_callback=lambda: monotonic_now_ns)
    deletion_confirmation_token = expiring_token_codec.create_deletion_confirmation(SAMPLE_DELETION_SCOPE)
    monotonic_now_ns += DELETE_CONFIRMATION_TTL_SECONDS * 1_000_000_000 - 1
    expiring_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, deletion_confirmation_token)
    monotonic_now_ns += 1
    with pytest.raises(AstroPhotoError):
        expiring_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, deletion_confirmation_token)


def test_signed_position_rejects_malformed_target_identifier(
    equipment_token_codec,
):
    """Reject an authenticated cursor whose decoded key shape is invalid."""
    setup_list_query = EquipmentSetupListInput()
    list_cursor_token = equipment_token_codec.encode_list_cursor(setup_list_query, ("night", "malformed"))
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_token_codec.decode_list_cursor(EquipmentSetupListInput(after=list_cursor_token))
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def _assert_token_rejected_without_echo(equipment_token_codec: EquipmentTokenCodec, invalid_token_text: str) -> None:
    """Check both public error contracts without exposing the submitted token.

    Args:
        equipment_token_codec: Codec bound to the library receiving both requests.
        invalid_token_text: Malformed or modified input tested in both roles.
    """
    with pytest.raises(AstroPhotoError) as rejected_cursor_error:
        equipment_token_codec.decode_list_cursor(EquipmentListInput(after=invalid_token_text))
    assert rejected_cursor_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert rejected_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    assert invalid_token_text not in str(rejected_cursor_error.value)
    with pytest.raises(AstroPhotoError) as rejected_confirmation_error:
        equipment_token_codec.verify_deletion_confirmation(SAMPLE_DELETION_SCOPE, invalid_token_text)
    assert rejected_confirmation_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert rejected_confirmation_error.value.public_error_details == {"reason": "confirmation_invalid"}
    assert invalid_token_text not in str(rejected_confirmation_error.value)


def test_malformed_or_modified_tokens_do_not_echo_input(
    equipment_token_codec,
):
    """Return stable public errors without reflecting malformed token text."""
    list_cursor_token = equipment_token_codec.encode_list_cursor(EquipmentListInput(), SAMPLE_CURSOR_KEY)
    deletion_confirmation_token = equipment_token_codec.create_deletion_confirmation(SAMPLE_DELETION_SCOPE)
    for malformed_token_text in (
        "private",
        "改.签名",
        "x" * (MAX_EQUIPMENT_TOKEN_CHARACTERS + 1),
        list_cursor_token + "a",
        "0" + deletion_confirmation_token,
    ):
        _assert_token_rejected_without_echo(equipment_token_codec, malformed_token_text)


@settings(max_examples=24, derandomize=True, deadline=None)
@given(unicode_search_text=UNICODE_SEARCH_TEXT_STRATEGY)
@example(unicode_search_text="Straße")
@example(unicode_search_text="  Ωmega  ")
@example(unicode_search_text="北落师门")
def test_unicode_list_filters_bind_normalized_cursor_scope(equipment_token_codec, unicode_search_text):
    """Round-trip Unicode filters through normalized padded query equivalents."""
    unicode_filter_query = EquipmentListInput(q=unicode_search_text)
    padded_filter_query = EquipmentListInput(q=f"  {unicode_search_text}  ")
    list_cursor_token = equipment_token_codec.encode_list_cursor(unicode_filter_query, SAMPLE_CURSOR_KEY)
    assert (
        equipment_token_codec.decode_list_cursor(padded_filter_query.model_copy(update={"after_page_cursor": list_cursor_token}))
        == SAMPLE_CURSOR_KEY
    )
    altered_filter_query = padded_filter_query.model_copy(
        update={"after_page_cursor": list_cursor_token, "equipment_type_filter": "camera"}
    )
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_token_codec.decode_list_cursor(altered_filter_query)
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


@settings(max_examples=24, derandomize=True, deadline=None)
@given(non_ascii_token_text=NON_ASCII_TOKEN_TEXT_STRATEGY)
def test_non_ascii_tokens_never_become_valid_or_echoed(equipment_token_codec, non_ascii_token_text):
    """Reject arbitrary non-ASCII token text without echoing caller input."""
    _assert_token_rejected_without_echo(equipment_token_codec, non_ascii_token_text)
