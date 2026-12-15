import ast
from pathlib import Path

from astrophoto.core.error_catalog import ERRORS, spec_for


def _literal_codes():
    root = Path(__file__).resolve().parents[2]
    software_tests = root / "src/astrophoto_software"
    found = set()
    for name in ("src/astrophoto", "src/astrophoto_software"):
        for path in (root / name).rglob("*.py"):
            if path.is_relative_to(software_tests) and "tests" in path.relative_to(software_tests).parts[:2]:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                called = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
                if called == "StorageError" and node.args and isinstance(node.args[0], ast.Constant):
                    if isinstance(node.args[0].value, str):
                        found.add(node.args[0].value)
    return found


def test_every_production_storage_error_code_is_registered():
    missing = sorted(_literal_codes() - ERRORS.keys())
    assert missing == []


def test_dynamic_workspace_codes_are_registered():
    for status in ("disabled", "identity_mismatch", "not_found", "not_offline", "offline", "read_only", "rebind_partial"):
        assert f"WORKSPACE_{status.upper()}" in ERRORS


def test_transport_categories_keep_the_existing_http_contract():
    assert spec_for("UNAUTHORIZED_STORAGE_OPERATION").http_status == 403
    assert spec_for("OUTPUT_NOT_FOUND").http_status == 404
    assert spec_for("RECOVERY_REQUIRED").http_status == 409
    assert spec_for("CANVAS_REFRESH_REQUIRED").http_status == 409
    assert spec_for("EXPORT_COMMIT_UNCERTAIN").http_status == 409
    assert spec_for("STORAGE_BUSY").http_status == 423
    assert spec_for("INSUFFICIENT_DISK_SPACE").http_status == 507
    assert spec_for("DATABASE_INVALID").http_status == 503
    assert spec_for("INTERNAL_STORAGE_ERROR").http_status == 500
    assert spec_for("INVALID_REQUEST").http_status == 422


def test_error_levels_distinguish_internal_and_external_failures():
    assert spec_for("INVALID_REQUEST").level == "WARNING"
    assert spec_for("FILE_COPY_FAILED").level == "ERROR"
    assert spec_for("INTERNAL_STORAGE_ERROR").level == "ERROR"
