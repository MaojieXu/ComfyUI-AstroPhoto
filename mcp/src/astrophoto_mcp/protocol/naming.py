"""Case-insensitive name identity used by every name-based tool."""

from unicodedata import normalize


def key(name):
    return normalize('NFC', name.strip().casefold())
