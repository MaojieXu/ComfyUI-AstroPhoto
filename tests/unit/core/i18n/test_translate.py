"""Check locale selection, English fallback, formatting and key safety."""

import pytest

from astrophoto.core import i18n
from astrophoto.core.errors.catalog import ApplicationErrorCode


@pytest.mark.parametrize("requested_public_locale", ["zh", "zh-CN", "zh_CN"])
def test_translate_reads_requested_locale_without_retaining_selection(
    requested_public_locale,
):
    translation_message_key = "errors.INVALID_REQUEST"
    assert i18n.translate_public_message(translation_message_key) == "Check the request format and input values."
    assert i18n.translate_public_message(translation_message_key, requested_public_locale) == "检查请求格式和输入值。"
    assert i18n.translate_public_message(translation_message_key) == "Check the request format and input values."


def test_public_messages_include_chinese_translations():
    translated_public_message_keys = [
        *(f"errors.{application_error_code.value}" for application_error_code in ApplicationErrorCode),
        "errors.WRITE_UNCONFIRMED_RECEIPT_INVALID",
        "dialogs.select_source",
        "dialogs.select_program",
    ]
    for public_message_key in translated_public_message_keys:
        english_translation_text = i18n.translate_public_message(public_message_key, "en")
        chinese_translation_text = i18n.translate_public_message(public_message_key, "zh-CN")
        assert english_translation_text and chinese_translation_text and chinese_translation_text != english_translation_text


@pytest.mark.parametrize("unsupported_public_locale", ["fr-FR", "../en", "en/../zh-CN", ""])
def test_unsupported_or_unsafe_locale_falls_back_to_english(
    unsupported_public_locale,
):
    assert i18n.translate_public_message("dialogs.select_source", unsupported_public_locale) == "Select astrophotography source"


def test_missing_locale_message_falls_back_to_english(monkeypatch):
    generated_locale_catalogs = {
        ("en", "errors"): {"INVALID_REQUEST": "Check input.", "ONLY_ENGLISH": "English only."},
        ("zh-CN", "errors"): {"INVALID_REQUEST": "检查输入。"},
    }
    monkeypatch.setattr(
        i18n,
        "_load_locale_catalog",
        lambda requested_public_locale, requested_message_namespace: generated_locale_catalogs.get(
            (requested_public_locale, requested_message_namespace), {}
        ),
    )
    assert i18n.translate_public_message("errors.INVALID_REQUEST", "zh-CN") == "检查输入。"
    assert i18n.translate_public_message("errors.ONLY_ENGLISH", "zh-CN") == "English only."


def test_missing_english_message_raises_key_error():
    with pytest.raises(KeyError, match="DOES_NOT_EXIST"):
        i18n.translate_public_message("errors.DOES_NOT_EXIST", "zh-CN")


@pytest.mark.parametrize(
    "malformed_message_key",
    [
        "errors",
        "errors.",
        ".INVALID_REQUEST",
        "errors.../dialogs",
        "../errors.INVALID_REQUEST",
        "errors.INVALID-REQUEST",
    ],
)
def test_malformed_or_unsafe_keys_raise_key_error(malformed_message_key):
    with pytest.raises(KeyError):
        i18n.translate_public_message(malformed_message_key, "zh-CN")


def test_translate_formats_named_values_without_expanding_them_again(monkeypatch):
    translated_format_templates = {"MESSAGE": "Selected {name}: {detail}"}
    monkeypatch.setattr(
        i18n,
        "_load_locale_catalog",
        lambda requested_public_locale, requested_message_namespace: translated_format_templates if requested_public_locale == "en" else {},
    )
    assert i18n.translate_public_message("dialogs.MESSAGE", name="M31", detail="{private}") == "Selected M31: {private}"
    with pytest.raises(KeyError, match="name"):
        i18n.translate_public_message("dialogs.MESSAGE")
