"""Pair English and Chinese labels for node declarations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LocalizedTextValue:
    """Pair an English source label with its Chinese translation."""

    english_text_value: str
    chinese_text_value: str
