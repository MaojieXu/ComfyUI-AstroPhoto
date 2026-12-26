"""Verify normalized Asset continuations and bounded confirmation tokens."""

from dataclasses import replace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as hypothesis_strategy_factory
from pydantic import MISSING

from astrophoto.core.constants import DELETE_CONFIRMATION_TTL_SECONDS
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.repositories.assets import AssetPageKey
from astrophoto.schemas.assets import AssetFilterInput, AssetPageQueryInput, AssetSearchPageQueryInput
from astrophoto.services.assets.tokens import (
    MAX_ASSET_TOKEN_LENGTH_BYTES,
    AssetTokenManager,
)

UNICODE_SEARCH_TEXT_STRATEGY = hypothesis_strategy_factory.text(
    alphabet=hypothesis_strategy_factory.characters(blacklist_categories=("Cs", "Cc")),
    min_size=1,
    max_size=24,
).filter(lambda candidate_search_text: bool(candidate_search_text.strip()))
NON_ASCII_TOKEN_TEXT_STRATEGY = hypothesis_strategy_factory.text(
    alphabet=hypothesis_strategy_factory.characters(blacklist_categories=("Cs", "Cc")).filter(
        lambda candidate_token_character: not candidate_token_character.isascii()
    ),
    min_size=1,
    max_size=24,
)


@pytest.fixture(scope="module")
def asset_token_manager() -> AssetTokenManager:
    """Create a token manager bound to one runtime and library instance."""
    return AssetTokenManager("runtime", "library-instance")


def test_list_cursor_accepts_normalized_filter_sets_and_page_size_changes(
    asset_token_manager,
):
    """Keep a cursor valid when unordered filter lists and page size vary."""
    normalized_filter_query = AssetPageQueryInput(
        q="  M31  ",
        media_type=["sequence", "image"],
        role=["capture", "master"],
        filter_id=[3, 2],
        sort="captured",
        direction="asc",
        limit=1,
    )
    expected_page_key = AssetPageKey("2026-10-01T00:00:00.000000Z", 7)
    list_cursor_token = asset_token_manager.encode_list_cursor(normalized_filter_query, expected_page_key)

    equivalent_ordered_query = AssetPageQueryInput(
        q="M31",
        media_type=["image", "sequence"],
        role=["master", "capture"],
        filter_id=[2, 3],
        sort="captured",
        direction="asc",
        limit=50,
        after=list_cursor_token,
    )

    assert asset_token_manager.decode_list_cursor(equivalent_ordered_query, list_cursor_token) == expected_page_key


def test_search_view_does_not_change_list_cursor_scope(asset_token_manager):
    """Reuse a compact search cursor when only its presentation view changes."""
    compact_search_query = AssetSearchPageQueryInput(media_type=["sequence"], view="compact")
    expected_page_key = AssetPageKey("Night", 12)
    list_cursor_token = asset_token_manager.encode_list_cursor(compact_search_query, expected_page_key)
    summary_search_query = compact_search_query.model_copy(update={"search_view_mode": "summary"})

    assert asset_token_manager.decode_list_cursor(summary_search_query, list_cursor_token) == expected_page_key


@pytest.mark.parametrize(
    "scope_field_update",
    [
        {"media_type_values": ["image"]},
        {"asset_role_values": ["capture"]},
        {"search_query_text": "M32"},
        {"sort_field_name": "name"},
        {"sort_direction_value": "asc"},
    ],
)
def test_list_cursor_rejects_effective_query_changes(asset_token_manager, scope_field_update):
    """Reject continuations whose returned rows could differ."""
    original_filter_query = AssetPageQueryInput(q="M31", media_type=["sequence"], role=["capture", "master"])
    list_cursor_token = asset_token_manager.encode_list_cursor(original_filter_query, AssetPageKey("Night", 12))
    changed_filter_query = original_filter_query.model_copy(update=scope_field_update)

    with pytest.raises(AstroPhotoError) as invalid_cursor_error:
        asset_token_manager.decode_list_cursor(changed_filter_query, list_cursor_token)

    assert invalid_cursor_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert invalid_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_scoped_cursor_binds_purpose_and_target_coordinates(asset_token_manager):
    """Keep file and relation continuations separated by purpose and scope."""
    base_filter_query = AssetFilterInput()
    scoped_cursor_token = asset_token_manager.encode_scoped_cursor("files", base_filter_query, 4, (12, 3))

    assert asset_token_manager.decode_scoped_cursor("files", base_filter_query, scoped_cursor_token, (12, 3)) == 4
    for token_purpose_name, additional_scope_coordinates in (
        ("references", (12, 3)),
        ("files", (13, 3)),
        ("files", (12, 4)),
    ):
        with pytest.raises(AstroPhotoError) as mismatched_scope_error:
            asset_token_manager.decode_scoped_cursor(
                token_purpose_name,
                base_filter_query,
                scoped_cursor_token,
                additional_scope_coordinates,
            )
        assert mismatched_scope_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST


def test_empty_page_cursors_preserve_zero_position_and_null_sort_key(asset_token_manager):
    """Distinguish omitted continuations from an actual first frame or a null sort field."""
    asset_page_query = AssetPageQueryInput(sort="captured")
    assert asset_token_manager.decode_list_cursor(asset_page_query, MISSING) is None
    assert asset_token_manager.encode_list_cursor(asset_page_query, None) is None
    last_asset_key = AssetPageKey(None, 7)
    list_cursor_token = asset_token_manager.encode_list_cursor(asset_page_query, last_asset_key)
    assert asset_token_manager.decode_list_cursor(asset_page_query, list_cursor_token) == last_asset_key

    file_cursor_filters = AssetFilterInput()
    assert asset_token_manager.decode_scoped_cursor("files", file_cursor_filters, MISSING, (7, 1)) is None
    assert asset_token_manager.encode_scoped_cursor("files", file_cursor_filters, None, (7, 1)) is None
    first_file_cursor = asset_token_manager.encode_scoped_cursor("files", file_cursor_filters, 0, (7, 1))
    assert asset_token_manager.decode_scoped_cursor("files", file_cursor_filters, first_file_cursor, (7, 1)) == 0


def test_confirmation_rejects_changed_operation_or_target(asset_token_manager):
    """Reject confirmations reused across operations, caller scopes or target versions."""
    confirmation_target_scope = ("agent", 18, 4)
    deletion_confirmation_token = asset_token_manager.create_confirmation_token("asset_delete", confirmation_target_scope)
    for requested_operation_name, requested_target_scope in (
        ("repair", confirmation_target_scope),
        ("asset_frame_delete", confirmation_target_scope),
        ("asset_delete", ("browser", 18, 4)),
        ("asset_delete", ("agent", 18, 5)),
    ):
        with pytest.raises(AstroPhotoError) as confirmation_scope_error:
            asset_token_manager.verify_confirmation_token(requested_operation_name, requested_target_scope, deletion_confirmation_token)
        assert confirmation_scope_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
        assert confirmation_scope_error.value.public_error_details == {"reason": "confirmation_invalid"}


def test_tokens_reject_cross_instance_and_malformed_values(asset_token_manager):
    """Reject renamed runtimes, foreign instances, and malformed or huge tokens."""
    list_filter_query = AssetPageQueryInput(media_type=["sequence"])
    list_cursor_token = asset_token_manager.encode_list_cursor(list_filter_query, AssetPageKey("Night", 12))
    confirmation_target_scope = (18, 4)
    generated_confirmation_token = asset_token_manager.create_confirmation_token("asset_delete", confirmation_target_scope)

    for foreign_token_manager in (
        replace(asset_token_manager, business_runtime_identifier="other-runtime"),
        replace(asset_token_manager, library_instance_identifier="other-library"),
        AssetTokenManager("runtime", "library-instance"),
    ):
        with pytest.raises(AstroPhotoError):
            foreign_token_manager.decode_list_cursor(list_filter_query, list_cursor_token)
        with pytest.raises(AstroPhotoError):
            foreign_token_manager.verify_confirmation_token(
                "asset_delete",
                confirmation_target_scope,
                generated_confirmation_token,
            )

    for malformed_token_text in (
        "private",
        "游标",
        "x" * (MAX_ASSET_TOKEN_LENGTH_BYTES + 1),
        list_cursor_token + "a",
    ):
        with pytest.raises(AstroPhotoError) as malformed_cursor_error:
            asset_token_manager.decode_list_cursor(list_filter_query, malformed_token_text)
        assert malformed_cursor_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
        assert malformed_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
        assert malformed_token_text not in str(malformed_cursor_error.value)


def test_confirmation_expires_at_exact_monotonic_deadline(asset_token_manager, monkeypatch):
    """Keep confirmations valid before their five-minute deadline and reject equality."""
    current_monotonic_ns = 1_000_000_000
    monkeypatch.setattr(
        "astrophoto.services.assets.tokens.monotonic_ns",
        lambda: current_monotonic_ns,
    )
    confirmation_target_scope = (18, 4)
    generated_confirmation_token = asset_token_manager.create_confirmation_token("asset_delete", confirmation_target_scope)

    current_monotonic_ns += DELETE_CONFIRMATION_TTL_SECONDS * 1_000_000_000 - 1
    asset_token_manager.verify_confirmation_token("asset_delete", confirmation_target_scope, generated_confirmation_token)
    current_monotonic_ns += 1
    with pytest.raises(AstroPhotoError) as expired_confirmation_error:
        asset_token_manager.verify_confirmation_token("asset_delete", confirmation_target_scope, generated_confirmation_token)

    assert expired_confirmation_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert expired_confirmation_error.value.public_error_details == {"reason": "confirmation_invalid"}


@settings(max_examples=24, derandomize=True, deadline=None)
@given(unicode_search_text=UNICODE_SEARCH_TEXT_STRATEGY)
@example(unicode_search_text="M31")
@example(unicode_search_text="  Ωmega  ")
@example(unicode_search_text="北落师门")
def test_unicode_list_filters_bind_normalized_cursor_scope(asset_token_manager, unicode_search_text):
    """Round-trip Unicode filters through normalized padded query equivalents."""
    unicode_filter_query = AssetPageQueryInput(q=unicode_search_text)
    padded_filter_query = AssetPageQueryInput(q=f"  {unicode_search_text}  ")
    list_cursor_token = asset_token_manager.encode_list_cursor(unicode_filter_query, AssetPageKey("Night", 12))
    assert asset_token_manager.decode_list_cursor(padded_filter_query, list_cursor_token) == AssetPageKey("Night", 12)

    changed_filter_query = padded_filter_query.model_copy(update={"media_type_values": ["image"]})
    with pytest.raises(AstroPhotoError) as changed_scope_error:
        asset_token_manager.decode_list_cursor(changed_filter_query, list_cursor_token)
    assert changed_scope_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


@settings(max_examples=24, derandomize=True, deadline=None)
@given(non_ascii_token_text=NON_ASCII_TOKEN_TEXT_STRATEGY)
def test_non_ascii_tokens_never_become_valid_or_echoed(asset_token_manager, non_ascii_token_text):
    """Reject arbitrary non-ASCII token text without echoing caller input."""
    with pytest.raises(AstroPhotoError) as non_ascii_cursor_error:
        asset_token_manager.decode_list_cursor(AssetPageQueryInput(), non_ascii_token_text)
    assert non_ascii_cursor_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    with pytest.raises(AstroPhotoError) as non_ascii_confirmation_error:
        asset_token_manager.verify_confirmation_token("asset_delete", (18, 4), non_ascii_token_text)
    assert non_ascii_confirmation_error.value.public_error_details == {"reason": "confirmation_invalid"}
    assert non_ascii_token_text not in str(non_ascii_confirmation_error.value)
