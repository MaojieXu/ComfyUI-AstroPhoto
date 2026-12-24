"""Tests for the native architecture and test-boundary checker."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.check_architecture import check_repository, main


def write(root: Path, relative: str, text: str) -> Path:
    """Write one UTF-8 fixture file below the temporary repository root."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("rule", "source", "content", "line", "target"),
    [
        ("ARCH001", "src/astrophoto/core/module.py", "from astrophoto.services.assets import value\n", 1, "astrophoto.services.assets"),
        ("ARCH001", "src/astrophoto/core/nested/module.py", "from ...services import value\n", 1, "astrophoto.services"),
        (
            "ARCH001",
            "src/astrophoto/core/module.py",
            "def load():\n    from astrophoto.host.extension import setup\n",
            2,
            "astrophoto.host.extension",
        ),
        ("ARCH002", "src/astrophoto/domain/value.py", "from ..mcp.operations import tool\n", 1, "astrophoto.mcp.operations"),
        ("ARCH002", "src/astrophoto/domain/value.py", "from astrophoto import api\n", 1, "astrophoto.api"),
        (
            "ARCH003",
            "src/astrophoto/database/repositories/assets/query.py",
            "from ....services.assets import service\n",
            1,
            "astrophoto.services.assets",
        ),
        ("ARCH004", "src/astrophoto/services/media/flow.py", "from ...host.nodes import registry\n", 1, "astrophoto.host.nodes"),
        ("ARCH004", "src/astrophoto/services/media/flow.py", "from astrophoto.mcp import server\n", 1, "astrophoto.mcp"),
        (
            "ARCH005",
            "src/astrophoto_software/siril/adapter/module.py",
            "from astrophoto.database.session import Database\n",
            1,
            "astrophoto.database.session",
        ),
        ("ARCH005", "src/astrophoto_software/siril/adapter/module.py", "import astrophoto.database as db\n", 1, "astrophoto.database"),
        ("ARCH005", "src/astrophoto_software/siril/adapter/module.py", "def run():\n    from sqlalchemy import select\n", 2, "sqlalchemy"),
        (
            "ARCH006",
            "src/astrophoto_software/basic_nodes/nodes/crop.py",
            "from astrophoto.host.nodes import views\n",
            1,
            "astrophoto.host.nodes",
        ),
        (
            "ARCH007",
            "src/astrophoto/nodes/registration.py",
            "from astrophoto_software.basic_nodes import bundle\n",
            1,
            "astrophoto_software.basic_nodes",
        ),
        ("ARCH008", "src/astrophoto/core/logging/session.py", "import _winapi\n", 1, "_winapi"),
        ("ARCH008", "src/astrophoto/core/logging/session.py", "from ..filesystem import _windows\n", 1, "_windows"),
        ("ARCH008", "src/astrophoto/core/filesystem/operations.py", "getattr(error, 'winerror', None)\n", 1, "winerror"),
        ("ARCH008", "src/astrophoto/core/filesystem/paths.py", "info.st_file_attributes\n", 1, "st_file_attributes"),
        ("ARCH009", "src/astrophoto/core/config/system.py", "from zarr.codecs import ZstdCodec\n", 1, "zarr.codecs"),
        ("ARCH009", "src/astrophoto/core/config/system.py", "def port():\n    import socket\n", 2, "socket"),
    ],
)
def test_architecture_rules_report_forbidden_imports(
    tmp_path: Path,
    rule: str,
    source: str,
    content: str,
    line: int,
    target: str,
) -> None:
    write(tmp_path, source, content)

    violations = check_repository(tmp_path)

    assert [(item.rule, item.path, item.line) for item in violations] == [(rule, source, line)]
    assert target in violations[0].message
    assert any(verb in violations[0].message for verb in ("move", "inject", "use", "declare", "invert"))


def test_architecture_rules_allow_layering_registration_and_development_tools(tmp_path: Path) -> None:
    write(tmp_path, "src/astrophoto/core/filesystem/_windows.py", "import _winapi\n")
    write(tmp_path, "src/astrophoto/core/filesystem/__init__.py", "from . import _windows as local_filesystem_driver\n")
    write(tmp_path, "src/astrophoto/storage/matrices.py", "from zarr.codecs import ZstdCodec\n")
    write(tmp_path, "src/astrophoto/core/module.py", "from astrophoto.core.errors import detail\n")
    write(tmp_path, "src/astrophoto/services/clean.py", "from astrophoto.domain import assets\n")
    write(tmp_path, "src/astrophoto_software/registry.py", "from astrophoto.database.session import Database\n")
    write(tmp_path, "src/astrophoto_software/basic_nodes/nodes/resources/bundle.py", "from astrophoto.host.nodes import views\n")
    write(
        tmp_path,
        "src/astrophoto_software/siril/tests/performance/probe.py",
        "from astrophoto.database.session import Database\nfrom astrophoto.host.nodes import views\n",
    )
    write(tmp_path, "src/astrophoto_software/siril/adapter/clean.py", "import numpy as np\n")
    write(tmp_path, "src/astrophoto/nodes/registration.py", "from astrophoto.core import errors\n")

    assert check_repository(tmp_path) == []


@pytest.mark.parametrize(
    ("rule", "source", "content", "line", "target"),
    [
        (
            "TEST001",
            "tests/integration/services/media/test_preview_reuse.py",
            "from tests.integration.services.media.test_upload_lifecycle import uploaded\n",
            1,
            "tests.integration.services.media.test_upload_lifecycle",
        ),
        (
            "TEST001",
            "tests/unit/helpers/test_other.py",
            "from .test_factory import make_value\n",
            1,
            "tests.unit.helpers.test_factory",
        ),
        (
            "TEST001",
            "tests/unit/test_loader.py",
            "def test_case():\n    from tests.support import test_helpers\n",
            2,
            "tests.support.test_helpers",
        ),
        (
            "TEST002",
            "tests/integration/host/test_core_resource_nodes.py",
            "from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes\n",
            1,
            "astrophoto_software.basic_nodes.nodes.resources.bundle",
        ),
        (
            "TEST002",
            "tests/integration/host/test_entrypoint.py",
            "from astrophoto_software import basic_nodes\n",
            1,
            "astrophoto_software.basic_nodes",
        ),
        (
            "TEST003",
            "tests/unit/services/test_boundary.py",
            "from tests.integration.services.media.helpers import create_asset_file\n",
            1,
            "tests.integration.services.media.helpers",
        ),
        (
            "TEST003",
            "tests/unit/services/test_boundary.py",
            "from ...integration.services.media.helpers import create_asset_file\n",
            1,
            "tests.integration.services.media.helpers",
        ),
        (
            "TEST003",
            "src/astrophoto_software/siril/tests/unit/test_boundary.py",
            "from ..integration.helpers import fixture\n",
            1,
            "astrophoto_software.siril.tests.integration.helpers",
        ),
    ],
)
def test_test_boundary_rules_report_forbidden_imports(
    tmp_path: Path,
    rule: str,
    source: str,
    content: str,
    line: int,
    target: str,
) -> None:
    write(tmp_path, source, content)

    violations = check_repository(tmp_path)

    assert [(item.rule, item.path, item.line) for item in violations] == [(rule, source, line)]
    assert target in violations[0].message
    assert "move" in violations[0].message


def test_public_tests_allow_independent_registry_and_support_helpers(tmp_path: Path) -> None:
    write(
        tmp_path,
        "tests/integration/host/test_entrypoint.py",
        "from astrophoto_software import registry as bundles\nfrom astrophoto_software.registry import installed_bundles\n",
    )
    write(tmp_path, "tests/support/helpers.py", "def pure_value():\n    return 1\n")
    write(tmp_path, "tests/unit/test_helper.py", "from tests.support.helpers import pure_value\n")

    assert check_repository(tmp_path) == []


def test_test_modules_may_import_third_party_test_helpers(tmp_path: Path) -> None:
    write(tmp_path, "tests/integration/api/test_fixture.py", "from aiohttp.test_utils import TestServer\n")

    assert check_repository(tmp_path) == []


@pytest.mark.parametrize(
    ("testpaths", "source"),
    [
        (["tests"], "tests/performance/storage/test_fits_import.py"),
        (["tests"], "tests/performance/storage/test_import_transaction_audit.py"),
        (["tests", "src"], "src/astrophoto_software/siril/tests/performance/test_probe.py"),
    ],
)
def test_default_collection_rejects_workload_files(tmp_path: Path, testpaths: list[str], source: str) -> None:
    write(tmp_path, "pyproject.toml", f"[tool.pytest.ini_options]\ntestpaths = {testpaths!r}\n".replace("'", '"'))
    write(tmp_path, source, "def test_workload():\n    pass\n")

    violations = check_repository(tmp_path)

    assert len(violations) == 1
    assert (violations[0].rule, violations[0].path, violations[0].line) == ("TEST004", source, 1)
    assert "outside testpaths" in violations[0].message


@pytest.mark.parametrize(
    ("relative", "content", "testpaths"),
    [
        ("tests/performance/storage/fits_import.py", "def test_workload():\n    pass\n", ["tests"]),
        ("src/astrophoto_software/siril/tests/performance/test_probe.py", "def test_workload():\n    pass\n", ["tests"]),
        ("tests/unit/storage/test_import_transaction_audit.py", "def test_offline():\n    pass\n", ["tests"]),
        (
            "tests/performance/storage/test_probe_unit.py",
            "pytestmark = pytest.mark.unit\n\ndef test_offline_probe():\n    pass\n",
            ["tests"],
        ),
    ],
)
def test_default_collection_allows_isolated_and_offline_probe_tests(
    tmp_path: Path,
    relative: str,
    content: str,
    testpaths: list[str],
) -> None:
    write(tmp_path, "pyproject.toml", f"[tool.pytest.ini_options]\ntestpaths = {testpaths!r}\n".replace("'", '"'))
    write(tmp_path, relative, content)

    assert check_repository(tmp_path) == []


def test_default_collection_honors_default_marker_filter(tmp_path: Path) -> None:
    write(tmp_path, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = "-m \\"not performance\\""\n')
    write(tmp_path, "tests/performance/test_batch.py", "pytestmark = pytest.mark.performance\n\ndef test_workload():\n    pass\n")

    assert check_repository(tmp_path) == []


@pytest.mark.parametrize(
    ("content", "line"),
    [
        ("pytestmark = pytest.mark.performance\n\ndef test_workload():\n    pass\n", 3),
        ("@pytest.mark.performance\ndef test_workload():\n    pass\n", 2),
    ],
)
def test_default_collection_rejects_selected_workload_markers(tmp_path: Path, content: str, line: int) -> None:
    write(tmp_path, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    write(tmp_path, "tests/unit/test_marked.py", content)

    violations = check_repository(tmp_path)

    assert [(item.rule, item.path, item.line) for item in violations] == [("TEST004", "tests/unit/test_marked.py", line)]


def test_default_collection_rejects_unmarked_tests_beside_filtered_marker(tmp_path: Path) -> None:
    write(
        tmp_path,
        "pyproject.toml",
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = "-m \\"not performance\\""\n',
    )
    write(
        tmp_path,
        "tests/performance/test_mixed.py",
        "def test_unmarked():\n    pass\n\n@pytest.mark.performance\ndef test_marked():\n    pass\n",
    )

    violations = check_repository(tmp_path)

    assert [(item.rule, item.path, item.line) for item in violations] == [("TEST004", "tests/performance/test_mixed.py", 1)]


def test_main_reports_rule_location_and_fix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(tmp_path, "src/astrophoto/core/example.py", "\nfrom astrophoto.services import value\n")

    code = main([str(tmp_path)])
    output = capsys.readouterr().out

    assert code == 1
    assert "ARCH001 src/astrophoto/core/example.py:2:" in output
    assert "move contracts into core" in output


def test_main_is_quiet_on_clean_fixture(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(tmp_path, "src/astrophoto/domain/value.py", "from typing import Literal\n")

    code = main([str(tmp_path)])

    assert code == 0
    assert capsys.readouterr().out == ""
