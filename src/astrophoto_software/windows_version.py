"""Read Windows product metadata for the installed software adapters."""

import ctypes
import os
from pathlib import Path
from typing import Any


def _read_version_resource_string(
    windows_version_library: Any,
    version_resource_block: ctypes.c_void_p,
    resource_query_path: str,
) -> str:
    """Read one string value from an executable version resource.

    Args:
        windows_version_library: Loaded Windows version metadata library.
        version_resource_block: Pointer to the loaded version resource block.
        resource_query_path: Version resource path identifying the requested string value.

    Returns:
        The requested resource string, or an empty string when it is unavailable.
    """
    version_value_pointer = ctypes.c_void_p()
    version_string_character_count = ctypes.c_uint32()
    version_value_query = windows_version_library.VerQueryValueW
    if (
        not version_value_query(
            version_resource_block,
            resource_query_path,
            ctypes.byref(version_value_pointer),
            ctypes.byref(version_string_character_count),
        )
        or not version_value_pointer.value
        or not version_string_character_count.value
    ):
        return ""
    return ctypes.wstring_at(version_value_pointer.value, version_string_character_count.value).split("\0", 1)[0]


def read_windows_product_info(candidate_executable_path: Path) -> tuple[str, str] | None:
    """Read product metadata without launching the selected executable.

    Args:
        candidate_executable_path: Local executable whose version resource is inspected.

    Returns:
        Product name and version, or None if no translation identifies the product.
    """
    if os.name != "nt":
        return None
    try:
        windows_version_library = ctypes.WinDLL("version", use_last_error=True)
        windows_version_library.GetFileVersionInfoSizeW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        windows_version_library.GetFileVersionInfoSizeW.restype = ctypes.c_uint32
        windows_version_library.GetFileVersionInfoW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        windows_version_library.GetFileVersionInfoW.restype = ctypes.c_int
        windows_version_library.VerQueryValueW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        windows_version_library.VerQueryValueW.restype = ctypes.c_int
        version_info_handle = ctypes.c_uint32()
        version_info_size_bytes = int(
            windows_version_library.GetFileVersionInfoSizeW(str(candidate_executable_path), ctypes.byref(version_info_handle))
        )
        if version_info_size_bytes <= 0:
            return None
        version_info_buffer = ctypes.create_string_buffer(version_info_size_bytes)
        version_resource_block = ctypes.cast(version_info_buffer, ctypes.c_void_p)
        if not windows_version_library.GetFileVersionInfoW(
            str(candidate_executable_path), 0, version_info_size_bytes, version_resource_block
        ):
            return None
        translation_data_pointer = ctypes.c_void_p()
        translation_table_bytes = ctypes.c_uint32()
        if (
            not windows_version_library.VerQueryValueW(
                version_resource_block,
                r"\VarFileInfo\Translation",
                ctypes.byref(translation_data_pointer),
                ctypes.byref(translation_table_bytes),
            )
            or not translation_data_pointer.value
        ):
            return None
        translation_pair_count = translation_table_bytes.value // (2 * ctypes.sizeof(ctypes.c_uint16))
        translation_word_pairs = ctypes.cast(translation_data_pointer, ctypes.POINTER(ctypes.c_uint16))
        for translation_pair_index in range(translation_pair_count):
            translation_language_identifier = int(translation_word_pairs[translation_pair_index * 2])
            translation_codepage_identifier = int(translation_word_pairs[translation_pair_index * 2 + 1])
            language_resource_prefix = rf"\StringFileInfo\{translation_language_identifier:04x}{translation_codepage_identifier:04x}"
            product_display_name = _read_version_resource_string(
                windows_version_library,
                version_resource_block,
                rf"{language_resource_prefix}\ProductName",
            ).strip()
            if product_display_name:
                product_version_text = _read_version_resource_string(
                    windows_version_library,
                    version_resource_block,
                    rf"{language_resource_prefix}\ProductVersion",
                ).strip()
                return product_display_name, product_version_text
    except (AttributeError, OSError):
        return None
    return None
