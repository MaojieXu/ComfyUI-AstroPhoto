"""Literal frontend translation keys must resolve in their owning dictionaries.

Public frontend sources are checked against public dictionaries only. Siril
bundle sources may use public keys plus the Siril dictionary. Dynamic keys and
runtime-selected codes remain covered by component and real-host tests.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCALES = ("en", "zh")
KEY = re.compile(r"\b(?:t|\$t|i18n\.global\.t)\(\s*['\"]([\w.]+)['\"]\s*[,)]")


def _leaves(value, prefix=""):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            result.update(_leaves(item, f"{prefix}{key}."))
        return result
    return {prefix[:-1]: value}


def _public_messages(locale):
    messages = {}
    for name in ("sidebar.json", "assets.json", "mcp.json"):
        path = ROOT / "src/frontend/src/i18n/locales" / locale / name
        messages.update(_leaves(json.loads(path.read_text(encoding="utf-8"))))
    messages.update(_leaves(json.loads((ROOT / "locales" / locale / "main.json").read_text(encoding="utf-8"))))
    return messages


def _siril_messages(locale):
    messages = _public_messages(locale)
    siril = json.loads((ROOT / "src/astrophoto_software/siril/frontend/locales" / locale / "siril.json").read_text(encoding="utf-8"))
    messages.update({f"siril.{key}": value for key, value in _leaves(siril).items() if not key.startswith("errors.")})
    messages.update({f"errors.{key}": value for key, value in siril.get("errors", {}).items()})
    return messages


def _used(root):
    used = set()
    for path in (ROOT / root).rglob("*"):
        if path.suffix not in {".ts", ".tsx", ".vue"} or "vendor" in path.parts:
            continue
        used.update(match.group(1) for match in KEY.finditer(path.read_text(encoding="utf-8")))
    return used


def _check(used, messages, label):
    missing = sorted(key for key in used if key not in messages)
    empty = sorted(key for key in used if key in messages and not str(messages[key]).strip())
    assert missing == [], f"missing {label} translations: {missing}"
    assert empty == [], f"empty {label} translations: {empty}"


def test_public_frontend_literal_keys_use_public_dictionaries_only():
    used = _used("src/frontend/src")
    assert "actions.refresh" in used
    assert not any(key.startswith("siril.") for key in used)
    for locale in LOCALES:
        _check(used, _public_messages(locale), f"public {locale}")


def test_siril_bundle_literal_keys_resolve_with_its_dictionary():
    used = _used("src/astrophoto_software/siril/frontend")
    assert "siril.purpose" in used and "states.unknown" in used
    for locale in LOCALES:
        _check(used, _siril_messages(locale), f"Siril {locale}")
