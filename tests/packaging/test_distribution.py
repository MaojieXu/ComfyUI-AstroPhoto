"""Verify Registry delivery rules with independent fixture packages."""

import stat
import subprocess
import zipfile
from pathlib import Path

import pytest
import tomli_w
from scripts import ci_tests, release


@pytest.fixture
def delivery_project_root(tmp_path, monkeypatch):
    """Create a small git checkout without depending on shipped Software.

    Args:
        tmp_path: Temporary directory hosting the synthetic repository.
        monkeypatch: Fixture used to patch release package metadata.
    """
    project_root_path = tmp_path / "project"
    project_root_path.mkdir()
    required_project_file_paths = {
        "__init__.py",
        "pyproject.toml",
        "requirements.txt",
        "locales/en/main.json",
        "src/astrophoto/__init__.py",
    }
    monkeypatch.setattr(release, "REQUIRED_FILES", required_project_file_paths)
    fixture_project_metadata = {
        "project": {"name": "sample", "version": "1.2.3", "dependencies": ["sample-lib==1.0"]},
        "tool": {"comfy": {"includes": ["locales"]}},
    }
    (project_root_path / "pyproject.toml").write_text(tomli_w.dumps(fixture_project_metadata), encoding="utf-8", newline="\n")
    (project_root_path / "requirements.txt").write_text("sample-lib==1.0\n", encoding="utf-8", newline="\n")
    fixture_text_by_path = {
        "__init__.py": '"""Sample entry point."""\n',
        "locales/en/main.json": '{"title": "Sample"}\n',
        "src/astrophoto/__init__.py": '"""Sample runtime."""\n',
        "src/astrophoto/runtime.py": "VALUE = 1\n",
        "src/astrophoto/core/i18n/en/errors.json": '{"INVALID_REQUEST": "Invalid request"}\n',
        "src/astrophoto_software/example/__init__.py": '"""Sample Software."""\n',
        "src/astrophoto_software/example/nodes/example.py": "VALUE = 2\n",
        "src/astrophoto_software/example/i18n/en/example.json": '{"title": "Example"}\n',
        "src/astrophoto_software/example/tests/test_probe.py": "PROBE = True\n",
        "src/astrophoto_software/example/docs/manual.md": "# Manual\n",
        "src/astrophoto_software/image_demo.py": "DEMO = True\n",
        "tests/test_public.py": "TEST = True\n",
    }
    for fixture_relative_path, fixture_file_text in fixture_text_by_path.items():
        fixture_file_path = project_root_path / fixture_relative_path
        fixture_file_path.parent.mkdir(parents=True, exist_ok=True)
        fixture_file_path.write_text(fixture_file_text, encoding="utf-8", newline="\n")
    (project_root_path / ".comfyignore").write_text(
        ".comfyignore\n.git/\ntests/\ndocs/\nsrc/astrophoto_software/image_demo.py\n",
        encoding="utf-8",
        newline="\n",
    )
    subprocess.run(["git", "init", "-q"], cwd=project_root_path, check=True)
    return project_root_path


def write_registry_archive(
    project_root_path: Path,
    registry_archive_path: Path,
    registry_entry_names: list[str],
    *,
    declared_registry_replacements: dict[str, bytes] | None = None,
    extra_registry_entry_records: list[tuple[str, bytes]] | None = None,
) -> Path:
    """Write a registry archive fixture with controlled contents.

    Args:
        project_root_path: Synthetic source repository root.
        registry_archive_path: Destination registry archive path.
        registry_entry_names: Entry names written into the archive.
        declared_registry_replacements: Optional content overrides by entry name.
        extra_registry_entry_records: Additional explicit entry names and contents.
    """
    declared_registry_replacements = declared_registry_replacements or {}
    source_project_metadata = release.metadata(project_root_path)
    with zipfile.ZipFile(registry_archive_path, "w") as registry_archive_writer:
        for registry_entry_name in registry_entry_names:
            registry_entry_bytes = declared_registry_replacements.get(registry_entry_name)
            if registry_entry_bytes is None:
                registry_entry_bytes = (project_root_path / registry_entry_name).read_bytes()
                if registry_entry_name == "pyproject.toml":
                    registry_entry_bytes = tomli_w.dumps({"project": source_project_metadata["project"], "tool": {"comfy": source_project_metadata["tool"]["comfy"]}}).encode("utf-8")
            registry_archive_writer.writestr(registry_entry_name, registry_entry_bytes)
        for registry_entry_name, registry_entry_bytes in extra_registry_entry_records or []:
            registry_archive_writer.writestr(registry_entry_name, registry_entry_bytes)
    return registry_archive_path


def test_registry_build_packages_runtime_software_and_i18n_resources(delivery_project_root, tmp_path):
    i18n_resources_archive_path = release.build_registry(tmp_path / "registry.zip", root=delivery_project_root)

    with zipfile.ZipFile(i18n_resources_archive_path) as i18n_resources_archive:
        registry_entry_names = set(i18n_resources_archive.namelist())

    assert {
        "__init__.py",
        "locales/en/main.json",
        "src/astrophoto/__init__.py",
        "src/astrophoto/runtime.py",
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto_software/example/__init__.py",
        "src/astrophoto_software/example/nodes/example.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    } <= registry_entry_names
    assert (
        not {
            ".comfyignore",
            "tests/test_public.py",
            "src/astrophoto_software/example/tests/test_probe.py",
            "src/astrophoto_software/example/docs/manual.md",
            "src/astrophoto_software/image_demo.py",
        }
        & registry_entry_names
    )


@pytest.mark.parametrize(
    "excluded_runtime_path",
    [
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto/runtime.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    ],
)
def test_registry_build_reports_pack001_for_excluded_runtime_file(delivery_project_root, tmp_path, excluded_runtime_path):
    with (delivery_project_root / ".comfyignore").open("a", encoding="utf-8", newline="\n") as ignore_file_stream:
        ignore_file_stream.write(excluded_runtime_path + "\n")
    assert excluded_runtime_path not in release.registry_files(delivery_project_root)

    with pytest.raises(ValueError) as raised_error_value:
        release.build_registry(tmp_path / "filtered.zip", root=delivery_project_root)

    assert "PACK001" in str(raised_error_value.value)
    assert excluded_runtime_path in str(raised_error_value.value)


@pytest.mark.parametrize(
    "missing_file_path",
    [
        "locales/en/main.json",
        "src/astrophoto_software/example/nodes/example.py",
    ],
)
def test_check_registry_reports_pack001_for_missing_file(delivery_project_root, tmp_path, missing_file_path):
    registry_entry_names = release.registry_files(delivery_project_root)
    registry_entry_names.remove(missing_file_path)
    incomplete_archive_path = write_registry_archive(delivery_project_root, tmp_path / "missing.zip", registry_entry_names)

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(incomplete_archive_path, release.check_versions(delivery_project_root), delivery_project_root)

    assert "PACK001" in str(raised_error_value.value)
    assert missing_file_path in str(raised_error_value.value)


@pytest.mark.parametrize(
    "unexpected_entry_name",
    [
        "src/astrophoto/core/settings.json",
        "tests/test_public.py",
        "src/astrophoto/__pycache__/runtime.cpython-312.pyc",
        "src/astrophoto_software/example/tests/test_probe.py",
        "src/astrophoto_software/example/docs/manual.md",
        "src/astrophoto_software/image_demo.py",
        "../escape.py",
        "src/astrophoto/ghost.py",
    ],
)
def test_check_registry_reports_pack002_for_out_of_bounds_entry(delivery_project_root, tmp_path, unexpected_entry_name):
    registry_entry_names = release.registry_files(delivery_project_root)
    fixture_source_path = delivery_project_root / unexpected_entry_name
    unexpected_entry_bytes = fixture_source_path.read_bytes() if fixture_source_path.is_file() else b"unexpected\n"
    unexpected_entry_archive_path = write_registry_archive(delivery_project_root, tmp_path / "unexpected.zip", registry_entry_names, extra_registry_entry_records=[(unexpected_entry_name, unexpected_entry_bytes)])

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(unexpected_entry_archive_path, release.check_versions(delivery_project_root), delivery_project_root)

    assert "PACK002" in str(raised_error_value.value)
    assert unexpected_entry_name in str(raised_error_value.value)


def test_check_registry_reports_pack002_for_duplicate_and_symlink_entries(delivery_project_root, tmp_path):
    registry_entry_names = release.registry_files(delivery_project_root)
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate_archive_path = write_registry_archive(
            delivery_project_root, tmp_path / "duplicate.zip", [*registry_entry_names, "src/astrophoto/runtime.py"]
        )
    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(duplicate_archive_path, release.check_versions(delivery_project_root), delivery_project_root)
    assert "PACK002" in str(raised_error_value.value)
    assert "src/astrophoto/runtime.py" in str(raised_error_value.value)

    symlink_archive_path = tmp_path / "symlink.zip"
    source_project_metadata = release.metadata(delivery_project_root)
    with zipfile.ZipFile(symlink_archive_path, "w") as symlink_archive_writer:
        for registry_entry_name in registry_entry_names:
            registry_entry_bytes = (delivery_project_root / registry_entry_name).read_bytes()
            if registry_entry_name == "pyproject.toml":
                registry_entry_bytes = tomli_w.dumps({"project": source_project_metadata["project"], "tool": {"comfy": source_project_metadata["tool"]["comfy"]}}).encode("utf-8")
            symlink_archive_writer.writestr(registry_entry_name, registry_entry_bytes)
        symlink_entry_info = zipfile.ZipInfo("src/astrophoto/link.py")
        symlink_entry_info.external_attr = (stat.S_IFLNK | 0o777) << 16
        symlink_archive_writer.writestr(symlink_entry_info, "runtime.py")

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(symlink_archive_path, release.check_versions(delivery_project_root), delivery_project_root)
    assert "PACK002" in str(raised_error_value.value)
    assert "src/astrophoto/link.py" in str(raised_error_value.value)


@pytest.mark.parametrize(
    ("registry_entry_name", "replacement_entry_bytes"),
    [
        ("src/astrophoto/runtime.py", b"stale\n"),
        ("__init__.py", b""),
    ],
)
def test_check_registry_rejects_modified_or_empty_files(delivery_project_root, tmp_path, registry_entry_name, replacement_entry_bytes):
    modified_archive_path = write_registry_archive(
        delivery_project_root,
        tmp_path / "modified.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={registry_entry_name: replacement_entry_bytes},
    )

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(modified_archive_path, release.check_versions(delivery_project_root), delivery_project_root)

    assert "Empty or modified Registry file" in str(raised_error_value.value)
    assert registry_entry_name in str(raised_error_value.value)


def test_check_registry_rejects_metadata_that_drifted_from_source(delivery_project_root, tmp_path):
    source_project_metadata = release.metadata(delivery_project_root)
    modified_registry_metadata = {"project": {**source_project_metadata["project"], "dependencies": ["other==2.0"]}, "tool": {"comfy": source_project_metadata["tool"]["comfy"]}}
    modified_metadata_archive_path = write_registry_archive(
        delivery_project_root,
        tmp_path / "metadata.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={
            "pyproject.toml": tomli_w.dumps(modified_registry_metadata).encode("utf-8"),
            "requirements.txt": b"other==2.0\n",
        },
    )

    with pytest.raises(ValueError, match="differs from source metadata"):
        release.check_registry(modified_metadata_archive_path, release.check_versions(delivery_project_root), delivery_project_root)

    modified_requirements_archive_path = write_registry_archive(
        delivery_project_root,
        tmp_path / "requirements.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={"requirements.txt": b"other==2.0\n"},
    )
    with pytest.raises(ValueError, match="requirements.txt must match source dependencies"):
        release.check_registry(modified_requirements_archive_path, release.check_versions(delivery_project_root), delivery_project_root)


def test_release_version_checks_tags_and_source_requirements(delivery_project_root):
    assert release.check_versions(delivery_project_root) == "1.2.3"
    assert release.check_versions(delivery_project_root, tag="v1.2.3") == "1.2.3"
    with pytest.raises(ValueError, match="does not match"):
        release.check_versions(delivery_project_root, tag="v1.2.3-dev")

    (delivery_project_root / "requirements.txt").write_text("sample-lib==2.0\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="differs from pyproject.toml"):
        release.check_versions(delivery_project_root)


@pytest.mark.parametrize(
    ("registry_entry_name", "is_entry_allowed"),
    [
        ("src/astrophoto/runtime.py", True),
        ("src/astrophoto_software/example/nodes/example.py", True),
        ("src/astrophoto_software/example/i18n/en/example.json", True),
        ("locales/en/main.json", True),
        ("src/astrophoto_software/image_demo.py", False),
        ("src/astrophoto_software/example/docs/manual.md", False),
        ("src/astrophoto_software/example/tests/test_probe.py", False),
        ("src/astrophoto/../outside.py", False),
        ("src/astrophoto/bad\x00.py", False),
        ("C:/outside.py", False),
    ],
)
def test_allowed_file_checks_delivery_boundaries(registry_entry_name, is_entry_allowed):
    assert release.allowed_file(registry_entry_name) is is_entry_allowed


def test_ci_selection_keeps_software_and_performance_suites_separate():
    for software_suite_name in ("basic_nodes", "siril"):
        selected_pytest_arguments = ci_tests.selection(software_suite_name)
        assert selected_pytest_arguments[0] == f"src/astrophoto_software/{software_suite_name}/tests"
        assert f"--ignore=src/astrophoto_software/{software_suite_name}/tests/performance" in selected_pytest_arguments
        assert "tests" not in selected_pytest_arguments

    assert "tests/integration/services" in ci_tests.selection("business")
    assert "--ignore=tests/integration/services" in ci_tests.selection("core")
