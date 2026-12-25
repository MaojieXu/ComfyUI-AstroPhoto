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
    runtime_configuration_mapping = {
        "project": {"name": "sample", "version": "1.2.3", "dependencies": ["sample-lib==1.0"]},
        "tool": {"comfy": {"includes": ["locales"]}},
    }
    (project_root_path / "pyproject.toml").write_text(tomli_w.dumps(runtime_configuration_mapping), encoding="utf-8", newline="\n")
    (project_root_path / "requirements.txt").write_text("sample-lib==1.0\n", encoding="utf-8", newline="\n")
    managed_file_records = {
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
    for descriptive_name_text, payload_content_bytes in managed_file_records.items():
        artifact_file_path = project_root_path / descriptive_name_text
        artifact_file_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_file_path.write_text(payload_content_bytes, encoding="utf-8", newline="\n")
    (project_root_path / ".comfyignore").write_text(
        ".comfyignore\n.git/\ntests/\ndocs/\nsrc/astrophoto_software/image_demo.py\n",
        encoding="utf-8",
        newline="\n",
    )
    subprocess.run(["git", "init", "-q"], cwd=project_root_path, check=True)
    return project_root_path


def write_registry_archive(
    project_root_path: Path,
    artifact_file_path: Path,
    descriptive_name_values: list[str],
    *,
    declared_registry_replacements: dict[str, bytes] | None = None,
    extra_registry_entry_records: list[tuple[str, bytes]] | None = None,
) -> Path:
    """Write a registry archive fixture with controlled contents.

    Args:
        project_root_path: Synthetic source repository root.
        artifact_file_path: Destination registry archive path.
        descriptive_name_values: Entry names written into the archive.
        declared_registry_replacements: Optional content overrides by entry name.
        extra_registry_entry_records: Additional explicit entry names and contents.
    """
    declared_registry_replacements = declared_registry_replacements or {}
    runtime_configuration_mapping = release.metadata(project_root_path)
    with zipfile.ZipFile(artifact_file_path, "w") as registry_archive_record:
        for descriptive_name_text in descriptive_name_values:
            payload_content_bytes = declared_registry_replacements.get(descriptive_name_text)
            if payload_content_bytes is None:
                payload_content_bytes = (project_root_path / descriptive_name_text).read_bytes()
                if descriptive_name_text == "pyproject.toml":
                    payload_content_bytes = tomli_w.dumps({"project": runtime_configuration_mapping["project"], "tool": {"comfy": runtime_configuration_mapping["tool"]["comfy"]}}).encode("utf-8")
            registry_archive_record.writestr(descriptive_name_text, payload_content_bytes)
        for descriptive_name_text, payload_content_bytes in extra_registry_entry_records or []:
            registry_archive_record.writestr(descriptive_name_text, payload_content_bytes)
    return artifact_file_path


def test_registry_build_packages_runtime_software_and_i18n_resources(delivery_project_root, tmp_path):
    i18n_resources_archive_path = release.build_registry(tmp_path / "registry.zip", root=delivery_project_root)

    with zipfile.ZipFile(i18n_resources_archive_path) as i18n_resources_archive:
        descriptive_name_values = set(i18n_resources_archive.namelist())

    assert {
        "__init__.py",
        "locales/en/main.json",
        "src/astrophoto/__init__.py",
        "src/astrophoto/runtime.py",
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto_software/example/__init__.py",
        "src/astrophoto_software/example/nodes/example.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    } <= descriptive_name_values
    assert (
        not {
            ".comfyignore",
            "tests/test_public.py",
            "src/astrophoto_software/example/tests/test_probe.py",
            "src/astrophoto_software/example/docs/manual.md",
            "src/astrophoto_software/image_demo.py",
        }
        & descriptive_name_values
    )


@pytest.mark.parametrize(
    "runtime_file_filtered",
    [
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto/runtime.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    ],
)
def test_filter_false_exclusion_reports_pack001_for_runtime_file(delivery_project_root, tmp_path, runtime_file_filtered):
    with (delivery_project_root / ".comfyignore").open("a", encoding="utf-8", newline="\n") as runtime_file_ignore:
        runtime_file_ignore.write(runtime_file_filtered + "\n")
    assert runtime_file_filtered not in release.registry_files(delivery_project_root)

    with pytest.raises(ValueError) as raised_error_value:
        release.build_registry(tmp_path / "filtered.zip", root=delivery_project_root)

    assert "PACK001" in str(raised_error_value.value)
    assert runtime_file_filtered in str(raised_error_value.value)


@pytest.mark.parametrize(
    "missing_file_path",
    [
        "locales/en/main.json",
        "src/astrophoto_software/example/nodes/example.py",
    ],
)
def test_check_registry_reports_pack001_for_missing_file(delivery_project_root, tmp_path, missing_file_path):
    descriptive_name_values = release.registry_files(delivery_project_root)
    descriptive_name_values.remove(missing_file_path)
    missing_file_archive = write_registry_archive(delivery_project_root, tmp_path / "missing.zip", descriptive_name_values)

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(missing_file_archive, release.check_versions(delivery_project_root), delivery_project_root)

    assert "PACK001" in str(raised_error_value.value)
    assert missing_file_path in str(raised_error_value.value)


@pytest.mark.parametrize(
    "registry_entry_record",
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
def test_check_registry_reports_pack002_for_out_of_bounds_entry(delivery_project_root, tmp_path, registry_entry_record):
    descriptive_name_values = release.registry_files(delivery_project_root)
    fixture_source_path = delivery_project_root / registry_entry_record
    payload_content_bytes = fixture_source_path.read_bytes() if fixture_source_path.is_file() else b"unexpected\n"
    bounds_entry_archive = write_registry_archive(delivery_project_root, tmp_path / "unexpected.zip", descriptive_name_values, extra_registry_entry_records=[(registry_entry_record, payload_content_bytes)])

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(bounds_entry_archive, release.check_versions(delivery_project_root), delivery_project_root)

    assert "PACK002" in str(raised_error_value.value)
    assert registry_entry_record in str(raised_error_value.value)


def test_check_registry_reports_pack002_for_duplicate_and_symlink_entries(delivery_project_root, tmp_path):
    descriptive_name_values = release.registry_files(delivery_project_root)
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate_archive_path = write_registry_archive(
            delivery_project_root, tmp_path / "duplicate.zip", [*descriptive_name_values, "src/astrophoto/runtime.py"]
        )
    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(duplicate_archive_path, release.check_versions(delivery_project_root), delivery_project_root)
    assert "PACK002" in str(raised_error_value.value)
    assert "src/astrophoto/runtime.py" in str(raised_error_value.value)

    symlink_entries_symlink = tmp_path / "symlink.zip"
    runtime_configuration_mapping = release.metadata(delivery_project_root)
    with zipfile.ZipFile(symlink_entries_symlink, "w") as symlink_entries_archive:
        for descriptive_name_text in descriptive_name_values:
            payload_content_bytes = (delivery_project_root / descriptive_name_text).read_bytes()
            if descriptive_name_text == "pyproject.toml":
                payload_content_bytes = tomli_w.dumps({"project": runtime_configuration_mapping["project"], "tool": {"comfy": runtime_configuration_mapping["tool"]["comfy"]}}).encode("utf-8")
            symlink_entries_archive.writestr(descriptive_name_text, payload_content_bytes)
        registry_entry_record = zipfile.ZipInfo("src/astrophoto/link.py")
        registry_entry_record.external_attr = (stat.S_IFLNK | 0o777) << 16
        symlink_entries_archive.writestr(registry_entry_record, "runtime.py")

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(symlink_entries_symlink, release.check_versions(delivery_project_root), delivery_project_root)
    assert "PACK002" in str(raised_error_value.value)
    assert "src/astrophoto/link.py" in str(raised_error_value.value)


@pytest.mark.parametrize(
    ("destination_target_path", "payload_content_bytes"),
    [
        ("src/astrophoto/runtime.py", b"stale\n"),
        ("__init__.py", b""),
    ],
)
def test_check_registry_rejects_modified_or_empty_files(delivery_project_root, tmp_path, destination_target_path, payload_content_bytes):
    empty_files_archive = write_registry_archive(
        delivery_project_root,
        tmp_path / "modified.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={destination_target_path: payload_content_bytes},
    )

    with pytest.raises(ValueError) as raised_error_value:
        release.check_registry(empty_files_archive, release.check_versions(delivery_project_root), delivery_project_root)

    assert "Empty or modified Registry file" in str(raised_error_value.value)
    assert destination_target_path in str(raised_error_value.value)


def test_check_registry_rejects_metadata_that_drifted_from_source(delivery_project_root, tmp_path):
    runtime_configuration_mapping = release.metadata(delivery_project_root)
    drifted_source_drifted = {"project": {**runtime_configuration_mapping["project"], "dependencies": ["other==2.0"]}, "tool": {"comfy": runtime_configuration_mapping["tool"]["comfy"]}}
    drifted_source_archive = write_registry_archive(
        delivery_project_root,
        tmp_path / "metadata.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={
            "pyproject.toml": tomli_w.dumps(drifted_source_drifted).encode("utf-8"),
            "requirements.txt": b"other==2.0\n",
        },
    )

    with pytest.raises(ValueError, match="differs from source metadata"):
        release.check_registry(drifted_source_archive, release.check_versions(delivery_project_root), delivery_project_root)

    drifted_source_requirements = write_registry_archive(
        delivery_project_root,
        tmp_path / "requirements.zip",
        release.registry_files(delivery_project_root),
        declared_registry_replacements={"requirements.txt": b"other==2.0\n"},
    )
    with pytest.raises(ValueError, match="requirements.txt must match source dependencies"):
        release.check_registry(drifted_source_requirements, release.check_versions(delivery_project_root), delivery_project_root)


def test_release_version_checks_tags_and_source_requirements(delivery_project_root):
    assert release.check_versions(delivery_project_root) == "1.2.3"
    assert release.check_versions(delivery_project_root, tag="v1.2.3") == "1.2.3"
    with pytest.raises(ValueError, match="does not match"):
        release.check_versions(delivery_project_root, tag="v1.2.3-dev")

    (delivery_project_root / "requirements.txt").write_text("sample-lib==2.0\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="differs from pyproject.toml"):
        release.check_versions(delivery_project_root)


@pytest.mark.parametrize(
    ("descriptive_name_text", "expected_outcome_value"),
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
def test_allowed_file_checks_delivery_boundaries(descriptive_name_text, expected_outcome_value):
    assert release.allowed_file(descriptive_name_text) is expected_outcome_value


def test_ci_selection_keeps_software_and_performance_suites_separate():
    for suites_separate_suite in ("basic_nodes", "siril"):
        suites_separate_selected = ci_tests.selection(suites_separate_suite)
        assert suites_separate_selected[0] == f"src/astrophoto_software/{suites_separate_suite}/tests"
        assert f"--ignore=src/astrophoto_software/{suites_separate_suite}/tests/performance" in suites_separate_selected
        assert "tests" not in suites_separate_selected

    assert "tests/integration/services" in ci_tests.selection("business")
    assert "--ignore=tests/integration/services" in ci_tests.selection("core")
