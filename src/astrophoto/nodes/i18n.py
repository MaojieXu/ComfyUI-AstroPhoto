"""Load bilingual node resources owned by one Software package."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .declarations.locales import LocalizedTextValue

LOCALE_RESOURCE_DIRECTORY_NAMES = ("en", "zh-CN")


class _LocalizedCatalogRecord:
    """Expose nested localized values through mapping and attribute access."""

    __slots__ = ("localized_values_by_key",)

    def __init__(self, localized_values_by_key: dict[str, Any]) -> None:
        """Store the nested localized value mapping.

        Args:
            localized_values_by_key: Nested values indexed by resource key.
        """
        object.__setattr__(self, "localized_values_by_key", localized_values_by_key)

    def __getattr__(self, requested_attribute_name: str) -> Any:
        """Return one localized field by its declared key.

        Args:
            requested_attribute_name: Attribute name requested by a node declaration.

        Returns:
            Localized value stored under the requested attribute name.
        """
        try:
            return self.localized_values_by_key[requested_attribute_name]
        except KeyError as missing_attribute_error:
            raise AttributeError(requested_attribute_name) from missing_attribute_error

    def __getitem__(self, requested_resource_key: str) -> Any:
        """Return one localized field by its exact key.

        Args:
            requested_resource_key: Resource key selected by a caller.

        Returns:
            Localized value stored under the requested resource key.
        """
        return self.localized_values_by_key[requested_resource_key]


def _load_unique_resource_object(parsed_json_pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON keys before a translation can overwrite another.

    Args:
        parsed_json_pairs: Raw key and value pairs emitted by the JSON parser.

    Returns:
        Unique resource object containing every parsed key.
    """
    unique_resource_object: dict[str, Any] = {}
    for translation_resource_key, translation_resource_value in parsed_json_pairs:
        if translation_resource_key in unique_resource_object:
            raise ValueError(f"Duplicate translation key: {translation_resource_key}")
        unique_resource_object[translation_resource_key] = translation_resource_value
    return unique_resource_object


def _resolve_locale_resource_path(
    module_filesystem_path: Path,
    requested_locale_name: str,
) -> Path:
    """Map a Python module to its Software-owned locale resource path.

    Args:
        module_filesystem_path: Python module path used for resource lookup.
        requested_locale_name: Locale directory name requested by the loader.

    Returns:
        Resource file path for the requested locale.
    """
    resolved_module_path = module_filesystem_path.resolve()
    module_path_parts = resolved_module_path.parts
    try:
        node_directory_index = len(module_path_parts) - 1 - tuple(reversed(module_path_parts)).index("nodes")
    except ValueError:
        software_directory_path = resolved_module_path.parent
        relative_resource_path = Path(resolved_module_path.name).with_suffix(".json")
    else:
        software_directory_path = Path(*module_path_parts[:node_directory_index])
        relative_resource_path = Path(*module_path_parts[node_directory_index + 1 :]).with_suffix(".json")
    return software_directory_path / "i18n" / requested_locale_name / relative_resource_path


def _read_locale_document(resource_filesystem_path: Path) -> dict[str, Any]:
    """Read one UTF-8 resource document and reject duplicate object keys.

    Args:
        resource_filesystem_path: Resource file to read from disk.

    Returns:
        Parsed top-level resource object.
    """
    try:
        localized_resource_text = resource_filesystem_path.read_text(encoding="utf-8")
    except OSError as resource_read_error:
        raise ValueError(f"Missing translation resource: {resource_filesystem_path}") from resource_read_error
    try:
        parsed_resource_document = json.loads(
            localized_resource_text,
            object_pairs_hook=_load_unique_resource_object,
        )
    except json.JSONDecodeError as resource_decode_error:
        raise ValueError(f"Invalid translation JSON: {resource_filesystem_path}") from resource_decode_error
    if not isinstance(parsed_resource_document, dict) or not parsed_resource_document:
        raise ValueError(f"Translation resource must be a non-empty object: {resource_filesystem_path}")
    return parsed_resource_document


def _validate_translation_structure(
    english_field_value: Any,
    chinese_field_value: Any,
    resource_field_path: str,
) -> None:
    """Require identical non-empty bilingual structures before node import.

    Args:
        english_field_value: Parsed English value at the current path.
        chinese_field_value: Parsed Chinese value at the current path.
        resource_field_path: Human-readable path used in diagnostics.
    """
    if isinstance(english_field_value, dict):
        if not isinstance(chinese_field_value, dict):
            raise ValueError(f"Translation type mismatch at {resource_field_path}")
        if set(english_field_value) != set(chinese_field_value):
            raise ValueError(f"Translation key mismatch at {resource_field_path}")
        for translation_resource_key, nested_english_value in english_field_value.items():
            nested_field_path = f"{resource_field_path}.{translation_resource_key}" if resource_field_path else translation_resource_key
            _validate_translation_structure(
                nested_english_value,
                chinese_field_value[translation_resource_key],
                nested_field_path,
            )
        return
    if isinstance(english_field_value, list):
        if not isinstance(chinese_field_value, list) or len(english_field_value) != len(chinese_field_value):
            raise ValueError(f"Translation list mismatch at {resource_field_path}")
        for english_list_text, chinese_list_text in zip(
            english_field_value,
            chinese_field_value,
            strict=True,
        ):
            if not isinstance(english_list_text, str) or not isinstance(chinese_list_text, str):
                raise ValueError(f"Translation list items must be strings at {resource_field_path}")
            if not english_list_text.strip() or not chinese_list_text.strip():
                raise ValueError(f"Empty translation value at {resource_field_path}")
        return
    if not isinstance(english_field_value, str) or not isinstance(chinese_field_value, str):
        raise ValueError(f"Translation value must be a string at {resource_field_path}")
    if not english_field_value.strip() or not chinese_field_value.strip():
        raise ValueError(f"Empty translation value at {resource_field_path}")


def _build_localized_value(english_field_value: Any, chinese_field_value: Any) -> Any:
    """Convert paired value trees into Text fields and attribute catalogs.

    Args:
        english_field_value: Parsed English value at the current path.
        chinese_field_value: Parsed Chinese value at the current path.

    Returns:
        Text, tuple of Text values, or nested localized catalog.
    """
    if isinstance(english_field_value, dict):
        return _LocalizedCatalogRecord(
            {
                translation_resource_key: _build_localized_value(
                    nested_english_value,
                    chinese_field_value[translation_resource_key],
                )
                for translation_resource_key, nested_english_value in english_field_value.items()
            }
        )
    if isinstance(english_field_value, list):
        return tuple(
            LocalizedTextValue(english_list_text, chinese_list_text)
            for english_list_text, chinese_list_text in zip(
                english_field_value,
                chinese_field_value,
                strict=True,
            )
        )
    return LocalizedTextValue(english_field_value, chinese_field_value)


def _validate_locale_resource_schema(
    parsed_resource_document: dict[str, Any],
    resource_filesystem_path: Path,
) -> None:
    """Reject missing or unknown fields before exposing node or bundle text.

    Args:
        parsed_resource_document: Parsed English resource document to validate.
        resource_filesystem_path: Resource file used for error context.
    """
    if "name" in parsed_resource_document:
        allowed_resource_keys = {"name", "description"}
        if set(parsed_resource_document) != allowed_resource_keys:
            raise ValueError(f"Invalid bundle resource fields: {resource_filesystem_path}")
        return
    required_resource_keys = {"title", "description", "inputs", "outputs", "parameters"}
    allowed_resource_keys = required_resource_keys | {"category"}
    if not required_resource_keys.issubset(parsed_resource_document) or not set(parsed_resource_document).issubset(allowed_resource_keys):
        raise ValueError(f"Invalid node resource fields: {resource_filesystem_path}")
    for map_field_name in ("inputs", "outputs"):
        resource_map_value = parsed_resource_document[map_field_name]
        if not isinstance(resource_map_value, dict) or any(
            not isinstance(localized_label_text, str) for localized_label_text in resource_map_value.values()
        ):
            raise ValueError(f"Invalid {map_field_name} resource map: {resource_filesystem_path}")
    parameter_record_mapping = parsed_resource_document["parameters"]
    if not isinstance(parameter_record_mapping, dict):
        raise ValueError(f"Invalid parameter resource map: {resource_filesystem_path}")
    for declared_parameter_name, declared_parameter_record in parameter_record_mapping.items():
        if not isinstance(declared_parameter_name, str) or not isinstance(declared_parameter_record, dict):
            raise ValueError(f"Invalid parameter resource at {declared_parameter_name}: {resource_filesystem_path}")
        required_parameter_keys = {"label", "summary", "description"}
        allowed_parameter_keys = required_parameter_keys | {"tips", "options"}
        if not required_parameter_keys.issubset(declared_parameter_record) or not set(declared_parameter_record).issubset(
            allowed_parameter_keys
        ):
            raise ValueError(f"Invalid parameter fields at {declared_parameter_name}: {resource_filesystem_path}")
        translated_option_mapping = declared_parameter_record.get("options")
        if translated_option_mapping is not None and (
            not isinstance(translated_option_mapping, dict)
            or any(not isinstance(localized_label_text, str) for localized_label_text in translated_option_mapping.values())
        ):
            raise ValueError(f"Invalid option labels at {declared_parameter_name}: {resource_filesystem_path}")


def load_localized_node_catalog(module_filesystem_path: str | Path) -> _LocalizedCatalogRecord:
    """Load bilingual title, port and parameter help resources for one module.

    Args:
        module_filesystem_path: Module file whose mirrored resource directory supplies copy.

    Returns:
        Nested catalog exposing Text fields through attributes and keys.
    """
    normalized_module_path = Path(module_filesystem_path)
    english_resource_path = _resolve_locale_resource_path(
        normalized_module_path,
        LOCALE_RESOURCE_DIRECTORY_NAMES[0],
    )
    chinese_resource_path = _resolve_locale_resource_path(
        normalized_module_path,
        LOCALE_RESOURCE_DIRECTORY_NAMES[1],
    )
    english_resource_document = _read_locale_document(english_resource_path)
    chinese_resource_document = _read_locale_document(chinese_resource_path)
    _validate_translation_structure(english_resource_document, chinese_resource_document, "")
    _validate_locale_resource_schema(english_resource_document, english_resource_path)
    return _LocalizedCatalogRecord(
        {
            translation_resource_key: _build_localized_value(
                nested_english_value,
                chinese_resource_document[translation_resource_key],
            )
            for translation_resource_key, nested_english_value in english_resource_document.items()
        }
    )
