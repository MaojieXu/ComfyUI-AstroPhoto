"""Locale-specific public messages with per-key English fallback."""

import json
import re
from collections.abc import Mapping
from functools import cache
from importlib.resources import files

_SUPPORTED_LOCALE_ALIASES = {"zh": "zh-CN", "zh-cn": "zh-CN"}
_MESSAGE_NAMESPACE_PATTERN = re.compile(r"[a-z][a-z0-9_]*")
_MESSAGE_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


@cache
def _load_locale_catalog(requested_message_locale: str, message_namespace_name: str) -> Mapping[str, str]:
    """Load one bundled namespace for a normalized locale.

    Args:
        requested_message_locale: Normalized locale directory name such as "en" or "zh-CN".
        message_namespace_name: Validated message namespace name without the JSON extension.
    """
    locale_resource_file = files(__package__).joinpath(requested_message_locale, f"{message_namespace_name}.json")
    if not locale_resource_file.is_file():
        return {}
    parsed_message_catalog = json.loads(locale_resource_file.read_text(encoding="utf-8"))
    return parsed_message_catalog if isinstance(parsed_message_catalog, dict) else {}


def translate_public_message(qualified_message_key: str, requested_message_locale: str = "en", **message_format_values: object) -> str:
    """Resolve one message key for a single locale with English fallback.

    Args:
        qualified_message_key: Namespaced message key such as "errors.INVALID_REQUEST".
        requested_message_locale: Locale identifier such as "en" or "zh-CN". Unsupported or
            malformed locales fall back to English.
        **message_format_values: Named values substituted into the message template.

    Returns:
        The localized, formatted message text.

    Raises:
        KeyError: If no English template exists for the key, or a named
            placeholder is missing.
    """
    message_namespace_name, message_key_separator, message_entry_name = qualified_message_key.partition(".")
    if (
        not message_key_separator
        or not _MESSAGE_NAMESPACE_PATTERN.fullmatch(message_namespace_name)
        or not _MESSAGE_NAME_PATTERN.fullmatch(message_entry_name)
    ):
        raise KeyError(qualified_message_key)
    requested_message_locale = _SUPPORTED_LOCALE_ALIASES.get(requested_message_locale.lower().replace("_", "-"), "en")
    localized_message_template = _load_locale_catalog(requested_message_locale, message_namespace_name).get(message_entry_name)
    if localized_message_template is None and requested_message_locale != "en":
        localized_message_template = _load_locale_catalog("en", message_namespace_name).get(message_entry_name)
    if localized_message_template is None:
        raise KeyError(qualified_message_key)
    return localized_message_template.format(**message_format_values)
