"""Pair English and Chinese labels for node declarations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Text:
    """Pair an English source label with its Chinese translation."""

    en: str
    zh: str
