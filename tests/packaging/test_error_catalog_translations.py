import json
import re
from pathlib import Path

from astrophoto.core.error_catalog import ERRORS

ROOT = Path(__file__).resolve().parents[2]


def _messages(locale):
    return json.loads((ROOT / "src/frontend/src/i18n/locales" / locale / "sidebar.json").read_text(encoding="utf-8"))


def test_every_backend_error_code_has_english_and_chinese_text():
    for locale in ("en", "zh"):
        messages = _messages(locale)
        siril_errors = json.loads((ROOT / "src/astrophoto_software/siril/frontend/locales" / locale / "siril.json").read_text(encoding="utf-8")).get("errors", {})
        errors = {**messages["errors"], **siril_errors}
        assert set(ERRORS) <= set(errors)
        assert all(isinstance(value, str) and value.strip() for value in errors.values())
        assert "errors" not in messages["storage"]
        assert "errors" not in messages["equipment"]
        assets = json.loads((ROOT / "src/frontend/src/i18n/locales" / locale / "assets.json").read_text(encoding="utf-8"))
        assert "errors" not in assets["assetLibrary"]


def test_siril_states_only_keep_non_error_ui_states():
    states = json.loads((ROOT / "src/astrophoto_software/siril/frontend/locales/en/siril.json").read_text(encoding="utf-8"))["states"]
    assert set(states) == {"ready"}


def test_every_mcp_runtime_failure_code_has_english_and_chinese_text():
    source = (ROOT / "src/astrophoto/host/mcp_runtime.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'"code":\s*"([A-Z][A-Z0-9_]+)"', source))
    for line in source.splitlines():
        if re.match(r'\s*code\s*=', line):
            codes.update(re.findall(r'"([A-Z][A-Z0-9_]+)"', line))
    assert codes
    for locale in ("en", "zh"):
        errors = json.loads((ROOT / "src/frontend/src/i18n/locales" / locale / "mcp.json").read_text(encoding="utf-8"))["errors"]
        assert codes <= set(errors)
        assert all(isinstance(value, str) and value.strip() for value in errors.values())
