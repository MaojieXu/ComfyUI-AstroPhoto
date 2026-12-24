"""Verify Registry delivery rules with independent fixture packages."""

import stat
import subprocess
import zipfile
from pathlib import Path

import pytest
import tomli_w
from scripts import ci_tests, release


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Create a small git checkout without depending on shipped Software."""
    root = tmp_path / "project"
    root.mkdir()
    required = {
        "__init__.py",
        "pyproject.toml",
        "requirements.txt",
        "locales/en/main.json",
        "src/astrophoto/__init__.py",
    }
    monkeypatch.setattr(release, "REQUIRED_FILES", required)
    config = {
        "project": {"name": "sample", "version": "1.2.3", "dependencies": ["sample-lib==1.0"]},
        "tool": {"comfy": {"includes": ["locales"]}},
    }
    (root / "pyproject.toml").write_text(tomli_w.dumps(config), encoding="utf-8", newline="\n")
    (root / "requirements.txt").write_text("sample-lib==1.0\n", encoding="utf-8", newline="\n")
    files = {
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
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    (root / ".comfyignore").write_text(
        ".comfyignore\n.git/\ntests/\ndocs/\nsrc/astrophoto_software/image_demo.py\n",
        encoding="utf-8",
        newline="\n",
    )
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def _write_registry(
    root: Path,
    path: Path,
    names: list[str],
    *,
    replacements: dict[str, bytes] | None = None,
    extra: list[tuple[str, bytes]] | None = None,
) -> Path:
    """Write a registry archive fixture with controlled contents."""
    replacements = replacements or {}
    config = release.metadata(root)
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            content = replacements.get(name)
            if content is None:
                content = (root / name).read_bytes()
                if name == "pyproject.toml":
                    content = tomli_w.dumps({"project": config["project"], "tool": {"comfy": config["tool"]["comfy"]}}).encode("utf-8")
            archive.writestr(name, content)
        for name, content in extra or []:
            archive.writestr(name, content)
    return path


def test_registry_build_packages_runtime_software_and_i18n_resources(project, tmp_path):
    archive_path = release.build_registry(tmp_path / "registry.zip", root=project)

    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())

    assert {
        "__init__.py",
        "locales/en/main.json",
        "src/astrophoto/__init__.py",
        "src/astrophoto/runtime.py",
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto_software/example/__init__.py",
        "src/astrophoto_software/example/nodes/example.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    } <= names
    assert (
        not {
            ".comfyignore",
            "tests/test_public.py",
            "src/astrophoto_software/example/tests/test_probe.py",
            "src/astrophoto_software/example/docs/manual.md",
            "src/astrophoto_software/image_demo.py",
        }
        & names
    )


@pytest.mark.parametrize(
    "filtered",
    [
        "src/astrophoto/core/i18n/en/errors.json",
        "src/astrophoto/runtime.py",
        "src/astrophoto_software/example/i18n/en/example.json",
    ],
)
def test_filter_false_exclusion_reports_pack001_for_runtime_file(project, tmp_path, filtered):
    with (project / ".comfyignore").open("a", encoding="utf-8", newline="\n") as ignore:
        ignore.write(filtered + "\n")
    assert filtered not in release.registry_files(project)

    with pytest.raises(ValueError) as error:
        release.build_registry(tmp_path / "filtered.zip", root=project)

    assert "PACK001" in str(error.value)
    assert filtered in str(error.value)


@pytest.mark.parametrize(
    "missing",
    [
        "locales/en/main.json",
        "src/astrophoto_software/example/nodes/example.py",
    ],
)
def test_check_registry_reports_pack001_for_missing_file(project, tmp_path, missing):
    names = release.registry_files(project)
    names.remove(missing)
    archive = _write_registry(project, tmp_path / "missing.zip", names)

    with pytest.raises(ValueError) as error:
        release.check_registry(archive, release.check_versions(project), project)

    assert "PACK001" in str(error.value)
    assert missing in str(error.value)


@pytest.mark.parametrize(
    "entry",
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
def test_check_registry_reports_pack002_for_out_of_bounds_entry(project, tmp_path, entry):
    names = release.registry_files(project)
    source = project / entry
    content = source.read_bytes() if source.is_file() else b"unexpected\n"
    archive = _write_registry(project, tmp_path / "unexpected.zip", names, extra=[(entry, content)])

    with pytest.raises(ValueError) as error:
        release.check_registry(archive, release.check_versions(project), project)

    assert "PACK002" in str(error.value)
    assert entry in str(error.value)


def test_check_registry_reports_pack002_for_duplicate_and_symlink_entries(project, tmp_path):
    names = release.registry_files(project)
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate = _write_registry(project, tmp_path / "duplicate.zip", [*names, "src/astrophoto/runtime.py"])
    with pytest.raises(ValueError) as error:
        release.check_registry(duplicate, release.check_versions(project), project)
    assert "PACK002" in str(error.value)
    assert "src/astrophoto/runtime.py" in str(error.value)

    symlink = tmp_path / "symlink.zip"
    config = release.metadata(project)
    with zipfile.ZipFile(symlink, "w") as archive:
        for name in names:
            content = (project / name).read_bytes()
            if name == "pyproject.toml":
                content = tomli_w.dumps({"project": config["project"], "tool": {"comfy": config["tool"]["comfy"]}}).encode("utf-8")
            archive.writestr(name, content)
        entry = zipfile.ZipInfo("src/astrophoto/link.py")
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(entry, "runtime.py")

    with pytest.raises(ValueError) as error:
        release.check_registry(symlink, release.check_versions(project), project)
    assert "PACK002" in str(error.value)
    assert "src/astrophoto/link.py" in str(error.value)


@pytest.mark.parametrize(
    ("target", "content"),
    [
        ("src/astrophoto/runtime.py", b"stale\n"),
        ("__init__.py", b""),
    ],
)
def test_check_registry_rejects_modified_or_empty_files(project, tmp_path, target, content):
    archive = _write_registry(
        project,
        tmp_path / "modified.zip",
        release.registry_files(project),
        replacements={target: content},
    )

    with pytest.raises(ValueError) as error:
        release.check_registry(archive, release.check_versions(project), project)

    assert "Empty or modified Registry file" in str(error.value)
    assert target in str(error.value)


def test_check_registry_rejects_metadata_that_drifted_from_source(project, tmp_path):
    config = release.metadata(project)
    drifted = {"project": {**config["project"], "dependencies": ["other==2.0"]}, "tool": {"comfy": config["tool"]["comfy"]}}
    archive = _write_registry(
        project,
        tmp_path / "metadata.zip",
        release.registry_files(project),
        replacements={
            "pyproject.toml": tomli_w.dumps(drifted).encode("utf-8"),
            "requirements.txt": b"other==2.0\n",
        },
    )

    with pytest.raises(ValueError, match="differs from source metadata"):
        release.check_registry(archive, release.check_versions(project), project)

    requirements = _write_registry(
        project,
        tmp_path / "requirements.zip",
        release.registry_files(project),
        replacements={"requirements.txt": b"other==2.0\n"},
    )
    with pytest.raises(ValueError, match="requirements.txt must match source dependencies"):
        release.check_registry(requirements, release.check_versions(project), project)


def test_release_version_checks_tags_and_source_requirements(project):
    assert release.check_versions(project) == "1.2.3"
    assert release.check_versions(project, tag="v1.2.3") == "1.2.3"
    with pytest.raises(ValueError, match="does not match"):
        release.check_versions(project, tag="v1.2.3-dev")

    (project / "requirements.txt").write_text("sample-lib==2.0\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="differs from pyproject.toml"):
        release.check_versions(project)


@pytest.mark.parametrize(
    ("name", "expected"),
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
def test_allowed_file_checks_delivery_boundaries(name, expected):
    assert release.allowed_file(name) is expected


def test_ci_selection_keeps_software_and_performance_suites_separate():
    for suite in ("basic_nodes", "siril"):
        selected = ci_tests.selection(suite)
        assert selected[0] == f"src/astrophoto_software/{suite}/tests"
        assert f"--ignore=src/astrophoto_software/{suite}/tests/performance" in selected
        assert "tests" not in selected

    assert "tests/integration/services" in ci_tests.selection("business")
    assert "--ignore=tests/integration/services" in ci_tests.selection("core")
