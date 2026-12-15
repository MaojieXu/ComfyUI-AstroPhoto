"""Literal frontend translation keys must resolve in their owning dictionaries.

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
    for locale in LOCALES:
        _check(used, _public_messages(locale), f"public {locale}")
