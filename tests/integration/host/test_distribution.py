"""The release must supply the active runtime without development trees."""

import zipfile
from pathlib import Path

import pytest
from scripts.release import REQUIRED_FILES, check_registry, check_versions, metadata

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("change", ["missing-guide", "filtered-projects", "legacy", "stale-js", "empty-css", "extra-probe"])
def test_registry_rejects_invalid_content(change, tmp_path, monkeypatch):
    import tomli_w

    paths = sorted(REQUIRED_FILES)
    if change == "filtered-projects":
        paths.remove("src/astrophoto/mcp/operations/projects.py")
    monkeypatch.setattr("scripts.release.registry_files", lambda root: paths)
    archive = tmp_path / "invalid.zip"
    config = metadata()
    with zipfile.ZipFile(archive, "w") as output:
        for name in paths:
            if change == "missing-guide" and name.endswith("projects/SKILL.md"):
                continue
            data = (ROOT / name).read_bytes()
            if name == "pyproject.toml":
                data = tomli_w.dumps({"project": config["project"], "tool": {"comfy": config["tool"]["comfy"]}}).encode()
            if change == "stale-js" and name == "js/main.js":
                data = b"stale"
            if change == "empty-css" and name == "js/assets/main.css":
                data = b""
            output.writestr(name, data)
        if change == "legacy":
            output.writestr("src/astrophoto_old/__init__.py", b"pass")
        if change == "extra-probe":
            output.writestr("js/probe.js", b"probe")
    with pytest.raises(ValueError, match="Missing Registry|Unexpected Registry|Empty or modified"):
        check_registry(archive, check_versions())


def test_release_tag_must_equal_project_version():
    version = check_versions()
    assert check_versions(tag=f"v{version}") == version
    with pytest.raises(ValueError, match="does not match"):
        check_versions(tag=f"v{version}-dev")
