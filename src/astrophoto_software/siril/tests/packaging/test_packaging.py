"""Siril packaging includes adapter and i18n resources without the future template."""

from pathlib import Path

from scripts.release import allowed_file, contract_files, registry_files

from astrophoto.nodes import SoftwareBundle, register
from astrophoto_software.siril.bundle import SirilBundle

ROOT = Path(__file__).resolve().parents[5]
EXCLUDED_TEMPLATE = "src/astrophoto_software/siril/nodes/stretch/auto_stretch.py"


def test_runtime_and_i18n_resources_are_selected_but_future_template_and_docs_are_excluded():
    software = ROOT / "src/astrophoto_software/siril"
    runtime = {
        path.relative_to(ROOT).as_posix()
        for path in software.rglob("*.py")
        if not {"tests", "docs", "__pycache__"} & set(path.relative_to(ROOT).parts)
    }
    runtime.discard(EXCLUDED_TEMPLATE)
    adapter = {path.relative_to(ROOT).as_posix() for path in (software / "adapter").glob("*.py")}
    resources = {path.relative_to(ROOT).as_posix() for path in (software / "i18n").rglob("*.json")}
    selected = set(registry_files(ROOT))
    expected = set(contract_files(ROOT))

    assert adapter and adapter <= runtime
    assert resources and all((ROOT / name).stat().st_size > 0 for name in resources)
    assert runtime <= selected
    assert runtime <= expected
    assert resources <= selected
    assert resources <= expected
    assert allowed_file(EXCLUDED_TEMPLATE) is False
    assert EXCLUDED_TEMPLATE not in selected
    assert EXCLUDED_TEMPLATE not in expected
    assert not allowed_file("src/astrophoto_software/siril/docs/README.md")
    assert not allowed_file("src/astrophoto_software/siril/tests/performance/architecture_probe.py")
    assert not any(name.startswith(("src/astrophoto_software/siril/docs/", "src/astrophoto_software/siril/tests/")) for name in selected)


def test_siril_bundle_registers_without_launching_cli():
    assert isinstance(SirilBundle, SoftwareBundle)
    registered = register(SirilBundle)

    assert SirilBundle.id == "siril"
    assert registered and all(entry.bundle is SirilBundle for entry in registered)
