"""Verify trusted baseline, policy-maintenance, and suppression rules offline."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts.check_policy import (
    FRONTEND_BASELINE,
    I18N_BASELINE,
    MAINTENANCE_LABEL,
    _git_result,
    check_repository,
    main,
    maintenance_approved,
)


def _run_git_command(policy_repository_root: Path, *command_line_arguments: str) -> str:
    """Run one Git command inside an isolated fixture repository.

    Args:
        policy_repository_root: Repository root receiving the Git invocation.
        command_line_arguments: Git subcommand and arguments passed after the root.
    """
    isolated_git_environment = os.environ.copy()
    isolated_git_environment.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    completed_git_process = subprocess.run(
        ["git", "-C", str(policy_repository_root), *command_line_arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=isolated_git_environment,
    )
    return completed_git_process.stdout.strip()


def _write_fixture_file(
    policy_repository_root: Path,
    repository_relative_path: str,
    utf8_file_content: str,
) -> Path:
    """Write one UTF-8 LF file below a temporary repository.

    Args:
        policy_repository_root: Repository root receiving the fixture file.
        repository_relative_path: Relative path inside the fixture repository.
        utf8_file_content: Text written with UTF-8 encoding and LF line endings.
    """
    target_repository_path = policy_repository_root / repository_relative_path
    target_repository_path.parent.mkdir(parents=True, exist_ok=True)
    target_repository_path.write_text(utf8_file_content, encoding="utf-8", newline="\n")
    return target_repository_path


def _commit_fixture_files(
    policy_repository_root: Path,
    *changed_fixture_paths: str,
    fixture_commit_message: str = "fixture",
) -> str:
    """Stage explicitly named fixture files and return the new commit.

    Args:
        policy_repository_root: Repository root receiving the fixture commit.
        changed_fixture_paths: Relative paths staged for this fixture commit.
        fixture_commit_message: Commit message stored in the fixture repository.
    """
    _run_git_command(policy_repository_root, "add", "--", *changed_fixture_paths)
    _run_git_command(
        policy_repository_root,
        "commit",
        "-q",
        "--no-gpg-sign",
        "-m",
        fixture_commit_message,
    )
    return _run_git_command(policy_repository_root, "rev-parse", "HEAD")


@pytest.fixture
def policy_repository_root(tmp_path: Path) -> Path:
    """Create an isolated Git repository with stable local configuration.

    Args:
        tmp_path: Temporary directory created by pytest for this fixture.
    """
    repository_root_path = tmp_path / "repo"
    repository_root_path.mkdir()
    _run_git_command(repository_root_path, "init", "-q")
    _run_git_command(repository_root_path, "config", "core.autocrlf", "false")
    _run_git_command(repository_root_path, "config", "core.hooksPath", ".git/no-hooks")
    _run_git_command(repository_root_path, "config", "commit.gpgsign", "false")
    _run_git_command(repository_root_path, "config", "user.name", "Policy Test")
    _run_git_command(repository_root_path, "config", "user.email", "policy-test@example.invalid")
    return repository_root_path


def _serialize_fixture_json(fixture_json_payload: object) -> str:
    """Serialize stable fixture JSON."""
    return json.dumps(fixture_json_payload, indent=2, sort_keys=True) + "\n"


def _capture_repository_git_state(policy_repository_root: Path) -> dict[str, bytes]:
    """Snapshot repository Git metadata to prove read-only rename detection.

    Args:
        policy_repository_root: Repository root whose metadata bytes are captured.

    Returns:
        Mapping from metadata paths below .git to their exact byte contents.
    """
    git_metadata_path = policy_repository_root / ".git"
    repository_metadata_snapshot = {}
    for repository_metadata_path in sorted(git_metadata_path.rglob("*")):
        if repository_metadata_path.is_file():
            relative_metadata_path = repository_metadata_path.relative_to(git_metadata_path).as_posix()
            repository_metadata_snapshot[relative_metadata_path] = repository_metadata_path.read_bytes()
    return repository_metadata_snapshot


def test_i18n_baseline_rejects_same_count_replacement(policy_repository_root: Path) -> None:
    """Replacing an old fingerprint with one new value must not pass by count."""
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    _write_fixture_file(policy_repository_root, I18N_BASELINE, _serialize_fixture_json({"src/app.py": "1111111111111111"}))
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/app.py", I18N_BASELINE)
    _write_fixture_file(policy_repository_root, I18N_BASELINE, _serialize_fixture_json({"src/app.py": "2222222222222222"}))

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path, detected_policy_violation.line)
        for detected_policy_violation in detected_policy_violations
    ] == [("POLICY001", I18N_BASELINE, 1)]
    assert "src/app.py" in detected_policy_violations[0].message
    assert "adds or replaces" in detected_policy_violations[0].message


@pytest.mark.parametrize("baseline_policy_path", [FRONTEND_BASELINE])
@pytest.mark.parametrize(
    ("previous_baseline_fingerprints", "updated_baseline_fingerprints"),
    [
        (["legacy"], ["legacy", "new"]),
        (["legacy"], ["replacement"]),
        (["legacy", "legacy"], ["legacy", "legacy", "new"]),
    ],
)
def test_list_baselines_reject_growth_and_same_count_replacement(
    policy_repository_root: Path,
    baseline_policy_path: str,
    previous_baseline_fingerprints: list[str],
    updated_baseline_fingerprints: list[str],
) -> None:
    """Frontend naming checks compare exact multisets instead of lengths."""
    _write_fixture_file(policy_repository_root, "src/example.py", "VALUE = 1\n")
    _write_fixture_file(
        policy_repository_root,
        baseline_policy_path,
        _serialize_fixture_json({"src/example.py": previous_baseline_fingerprints}),
    )
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/example.py", baseline_policy_path)
    _write_fixture_file(
        policy_repository_root,
        baseline_policy_path,
        _serialize_fixture_json({"src/example.py": updated_baseline_fingerprints}),
    )

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path, detected_policy_violation.line)
        for detected_policy_violation in detected_policy_violations
    ] == [("POLICY001", baseline_policy_path, 1)]
    assert "src/example.py" in detected_policy_violations[0].message


@pytest.mark.parametrize(
    ("baseline_policy_path", "previous_baseline_mapping", "updated_baseline_mapping"),
    [
        (I18N_BASELINE, {"src/app.py": "1111111111111111 2222222222222222"}, {"src/app.py": "1111111111111111"}),
        (FRONTEND_BASELINE, {"src/app.py": ["old", "second"]}, {"src/app.py": ["old"]}),
    ],
)
def test_baseline_shrink_is_allowed_without_maintenance(
    policy_repository_root: Path,
    baseline_policy_path: str,
    previous_baseline_mapping: dict[str, object],
    updated_baseline_mapping: dict[str, object],
) -> None:
    """Removing an exemption tightens checks and may accompany normal work."""
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# trusted checker\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    _write_fixture_file(
        policy_repository_root,
        baseline_policy_path,
        _serialize_fixture_json(previous_baseline_mapping),
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "scripts/check_policy.py",
        "src/app.py",
        baseline_policy_path,
    )
    _write_fixture_file(
        policy_repository_root,
        baseline_policy_path,
        _serialize_fixture_json(updated_baseline_mapping),
    )
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 2\n")

    assert check_repository(policy_repository_root, base=trusted_base_commit) == []


def test_new_baseline_requires_maintenance_approval(policy_repository_root: Path) -> None:
    """Creating a missing baseline must be explicit even after policy enablement."""
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# trusted checker\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "scripts/check_policy.py", "src/app.py")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy"}),
    )

    ordinary_change_violations = check_repository(policy_repository_root, base=trusted_base_commit, maintenance=False)
    approved_maintenance_violations = check_repository(
        policy_repository_root,
        base=trusted_base_commit,
        maintenance=True,
    )

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in ordinary_change_violations
    ] == [("POLICY007", I18N_BASELINE)]
    assert approved_maintenance_violations == []


def test_initial_frontend_baseline_resolves_paths_from_frontend_root(
    policy_repository_root: Path,
) -> None:
    """Frontend baseline keys are interpreted relative to src/frontend."""
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/src/api/client.ts",
        "export const clientName = 'fixture'\n",
    )
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/frontend/src/api/client.ts")
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(
        policy_repository_root,
        FRONTEND_BASELINE,
        _serialize_fixture_json({"src/api/client.ts": ["legacy"]}),
    )

    assert check_repository(policy_repository_root, base=trusted_base_commit, maintenance=True) == []


def test_initial_baseline_allows_git_detected_rename_without_mutating_git(
    policy_repository_root: Path,
) -> None:
    """An explicit Git rename may seed the baseline while new paths stay forbidden."""
    original_source_text = (
        '"""Aggregate ordered frames into one image."""\n\n'
        "def aggregate_frames(frames):\n"
        "    total = sum(frame.sum() for frame in frames)\n"
        "    return total / len(frames)\n"
    )
    original_source_path = "src/astrophoto/nodes/aggregate.py"
    _write_fixture_file(
        policy_repository_root,
        original_source_path,
        original_source_text,
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        original_source_path,
    )
    git_state_before_detection = _capture_repository_git_state(policy_repository_root)
    (policy_repository_root / original_source_path).unlink()
    renamed_source_path = "src/astrophoto_software/basic_nodes/nodes/resources/aggregate.py"
    _write_fixture_file(policy_repository_root, renamed_source_path, original_source_text)
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({renamed_source_path: "legacy"}),
    )
    _write_fixture_file(policy_repository_root, "untracked_noise.txt", "unknown artifact\n")

    with patch("scripts.check_policy._git_result", wraps=_git_result) as mocked_git_result:
        detected_policy_violations = check_repository(
            policy_repository_root,
            base=trusted_base_commit,
            maintenance=True,
        )
        recorded_git_commands = [recorded_git_call.args[1] for recorded_git_call in mocked_git_result.call_args_list]
    update_index_call = next(
        recorded_git_call
        for recorded_git_call in mocked_git_result.call_args_list
        if recorded_git_call.args[1] == ("update-index", "--add", "--remove", "-z", "--stdin")
    )
    requested_update_paths = {
        requested_repository_path
        for requested_repository_path in update_index_call.kwargs["standard_input"].decode("utf-8").split("\0")
        if requested_repository_path
    }
    expected_indexed_paths = {original_source_path, renamed_source_path}
    git_state_after_detection = _capture_repository_git_state(policy_repository_root)

    assert detected_policy_violations == []
    assert all(recorded_git_command[0] != "add" for recorded_git_command in recorded_git_commands)
    assert requested_update_paths == expected_indexed_paths
    assert git_state_after_detection == git_state_before_detection


def test_initial_baseline_rejects_unrelated_new_path_after_deletion(
    policy_repository_root: Path,
) -> None:
    """Deleting one file does not turn an unrelated added path into a rename."""
    _write_fixture_file(
        policy_repository_root,
        "src/astrophoto/nodes/aggregate.py",
        '"""Aggregate ordered frames into one image."""\n\n'
        "def aggregate_frames(frames):\n"
        "    total = sum(frame.sum() for frame in frames)\n"
        "    return total / len(frames)\n",
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "src/astrophoto/nodes/aggregate.py",
    )
    (policy_repository_root / "src/astrophoto/nodes/aggregate.py").unlink()
    unrelated_new_path = "src/astrophoto_software/basic_nodes/nodes/resources/unrelated_feature.py"
    _write_fixture_file(
        policy_repository_root,
        unrelated_new_path,
        '"""Render unrelated diagnostic text."""\n\ndef format_diagnostic_message(label):\n    return f\'Diagnostic: {label}\'\n',
    )
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({unrelated_new_path: "legacy"}),
    )

    detected_policy_violations = check_repository(
        policy_repository_root,
        base=trusted_base_commit,
        maintenance=True,
    )

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in detected_policy_violations
    ] == [("POLICY001", I18N_BASELINE)]
    assert "unrelated_feature.py" in detected_policy_violations[0].message
    assert "new path" in detected_policy_violations[0].message


def test_first_enablement_allows_mixed_change_only_with_maintenance(policy_repository_root: Path) -> None:
    """Bootstrap may share a rollout only when external maintenance is approved."""
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/app.py")
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# standards\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy"}),
    )
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 2\n")

    ordinary_change_violations = check_repository(policy_repository_root, base=trusted_base_commit, maintenance=False)
    approved_maintenance_violations = check_repository(
        policy_repository_root,
        base=trusted_base_commit,
        maintenance=True,
    )

    assert ("POLICY002", "scripts/check_policy.py") in {
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in ordinary_change_violations
    }
    assert ("POLICY007", I18N_BASELINE) in {
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in ordinary_change_violations
    }
    assert approved_maintenance_violations == []


def test_initial_baseline_cannot_cover_new_path_even_on_first_enablement(policy_repository_root: Path) -> None:
    """Bootstrap may grandfather trusted-base files but never newly added paths."""
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/app.py")
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 2\n")
    _write_fixture_file(policy_repository_root, "src/new.py", "VALUE = 3\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy", "src/new.py": "new"}),
    )

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit, maintenance=True)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in detected_policy_violations
    ] == [("POLICY001", I18N_BASELINE)]
    assert "src/new.py" in detected_policy_violations[0].message


def test_deleted_or_malformed_baseline_fails_closed(policy_repository_root: Path) -> None:
    """Deleting an established baseline or duplicating JSON keys must fail."""
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy"}),
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "scripts/check_policy.py",
        "src/app.py",
        I18N_BASELINE,
    )

    (policy_repository_root / I18N_BASELINE).unlink()
    deleted_baseline_violations = check_repository(policy_repository_root, base=trusted_base_commit)
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        '{"src/app.py": "legacy", "src/app.py": "other"}\n',
    )
    duplicated_baseline_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in deleted_baseline_violations
    ] == [("POLICY005", I18N_BASELINE)]
    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in duplicated_baseline_violations
    ] == [("POLICY006", I18N_BASELINE)]


@pytest.mark.parametrize(
    ("baseline_policy_path", "invalid_baseline_content"),
    [
        (I18N_BASELINE, _serialize_fixture_json({"src/app.py": ["wrong-type"]})),
        (FRONTEND_BASELINE, _serialize_fixture_json({"src/app.py": "wrong-type"})),
        (FRONTEND_BASELINE, _serialize_fixture_json({"../escape.py": ["bad-path"]})),
    ],
)
def test_invalid_baseline_shapes_are_rejected(
    policy_repository_root: Path,
    baseline_policy_path: str,
    invalid_baseline_content: str,
) -> None:
    """Each baseline enforces its documented JSON shape and safe paths."""
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/app.py")
    _write_fixture_file(policy_repository_root, baseline_policy_path, invalid_baseline_content)

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in detected_policy_violations
    ] == [("POLICY006", baseline_policy_path)]


def test_protected_governance_changes_require_maintenance(policy_repository_root: Path) -> None:
    """Business changes must not relax checks, workflows, or lint configuration."""
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# standards\n")
    _write_fixture_file(policy_repository_root, ".github/workflows/ci.yml", "steps:\n  - run: check\n")
    _write_fixture_file(
        policy_repository_root,
        "pyproject.toml",
        '[tool.ruff]\nline-length = 140\n[tool.ruff.lint]\nselect = ["F"]\n',
    )
    _write_fixture_file(policy_repository_root, "src/frontend/eslint.config.mjs", "export default []\n")
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/package.json",
        _serialize_fixture_json({"scripts": {"lint": "eslint . --max-warnings 0", "test": "vitest run"}}),
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "src/app.py",
        "scripts/check_policy.py",
        "scripts/check_standards.py",
        ".github/workflows/ci.yml",
        "pyproject.toml",
        "src/frontend/eslint.config.mjs",
        "src/frontend/package.json",
    )
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 2\n")
    _write_fixture_file(policy_repository_root, ".github/workflows/ci.yml", "steps:\n  - run: echo skipped\n")
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# relaxed\n")
    _write_fixture_file(
        policy_repository_root,
        "pyproject.toml",
        "[tool.ruff]\nline-length = 140\n[tool.ruff.lint]\nselect = []\n",
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/eslint.config.mjs",
        "export default [{ rules: {} }]\n",
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/package.json",
        _serialize_fixture_json({"scripts": {"lint": "true", "test": "vitest run"}}),
    )
    _write_fixture_file(policy_repository_root, "ruff.toml", "lint.select = []\n")
    _write_fixture_file(policy_repository_root, ".agents/skills/semantic-rename/SKILL.md", "# Naming\n")
    _write_fixture_file(policy_repository_root, ".agents/skills/standards-maintenance/SKILL.md", "# Maintenance\n")
    _write_fixture_file(policy_repository_root, ".agents/skills/semantic-rename/scripts/check_semantic_rename.ps1", "# Local checks\n")
    _write_fixture_file(policy_repository_root, "src/frontend/tests/integration/namingRules.test.ts", "// Naming\n")
    _write_fixture_file(policy_repository_root, "pytest.ini", "[pytest]\naddopts = -k nothing\n")

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)
    detected_policy_findings = {
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in detected_policy_violations
    }

    expected_protected_paths = {
        ".agents/skills/semantic-rename/SKILL.md",
        ".agents/skills/standards-maintenance/SKILL.md",
        ".agents/skills/semantic-rename/scripts/check_semantic_rename.ps1",
        "src/frontend/tests/integration/namingRules.test.ts",
        ".github/workflows/ci.yml",
        "pyproject.toml",
        "pytest.ini",
        "ruff.toml",
        "scripts/check_standards.py",
        "src/frontend/eslint.config.mjs",
        "src/frontend/package.json",
    }
    assert {
        protected_policy_path
        for detected_policy_rule, protected_policy_path in detected_policy_findings
        if detected_policy_rule == "POLICY002"
    } == expected_protected_paths
    assert all(protected_policy_path != "src/app.py" for detected_policy_rule, protected_policy_path in detected_policy_findings)


def test_dependency_and_non_check_script_changes_are_not_policy_drift(policy_repository_root: Path) -> None:
    """Shared manifests may change dependencies without touching protected settings."""
    _write_fixture_file(
        policy_repository_root,
        "pyproject.toml",
        "[project]\ndependencies = []\n[tool.ruff]\nline-length = 140\n",
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/package.json",
        _serialize_fixture_json({"scripts": {"lint": "eslint . --max-warnings 0", "watch": "vite build --watch"}}),
    )
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "pyproject.toml",
        "src/frontend/package.json",
    )
    _write_fixture_file(
        policy_repository_root,
        "pyproject.toml",
        '[project]\ndependencies = ["pytest"]\n[tool.ruff]\nline-length = 140\n',
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/package.json",
        _serialize_fixture_json({"scripts": {"lint": "eslint . --max-warnings 0", "watch": "vite build --watch --clearScreen"}}),
    )

    assert check_repository(policy_repository_root, base=trusted_base_commit) == []


def test_maintenance_change_must_be_isolated_after_enablement(policy_repository_root: Path) -> None:
    """After bootstrap, policy maintenance cannot carry product edits."""
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# standards\n")
    _write_fixture_file(policy_repository_root, I18N_BASELINE, "{}\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "scripts/check_policy.py",
        "scripts/check_standards.py",
        I18N_BASELINE,
        "src/app.py",
    )
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# updated standards\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy"}),
    )
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 2\n")

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit, maintenance=True)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path) for detected_policy_violation in detected_policy_violations
    ] == [("POLICY003", "src/app.py")]


def test_maintenance_only_change_is_allowed(policy_repository_root: Path) -> None:
    """Dedicated maintenance may update policy, baselines, tests, and docs."""
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# standards\n")
    _write_fixture_file(policy_repository_root, I18N_BASELINE, "{}\n")
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    trusted_base_commit = _commit_fixture_files(
        policy_repository_root,
        "scripts/check_policy.py",
        "scripts/check_standards.py",
        I18N_BASELINE,
        "src/app.py",
    )
    _write_fixture_file(policy_repository_root, "scripts/check_standards.py", "# updated standards\n")
    _write_fixture_file(
        policy_repository_root,
        I18N_BASELINE,
        _serialize_fixture_json({"src/app.py": "legacy"}),
    )
    _write_fixture_file(
        policy_repository_root,
        "tests/unit/standards/test_example.py",
        "def test_example():\n    pass\n",
    )
    _write_fixture_file(policy_repository_root, "docs/standards/naming.md", "# Naming\n")

    assert check_repository(policy_repository_root, base=trusted_base_commit, maintenance=True) == []


def test_external_maintenance_label_and_trusted_refs_only(policy_repository_root: Path, tmp_path: Path) -> None:
    """A PR cannot self-approve by writing an event file inside the checkout."""
    simulated_github_event = {"pull_request": {"labels": [{"name": MAINTENANCE_LABEL}]}}
    inside_checkout_event_path = _write_fixture_file(
        policy_repository_root,
        ".github/event.json",
        _serialize_fixture_json(simulated_github_event),
    )
    outside_checkout_event_path = tmp_path / "event.json"
    outside_checkout_event_path.write_text(_serialize_fixture_json(simulated_github_event), encoding="utf-8")
    github_action_environment: dict[str, str] = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_REF": "refs/pull/12/merge",
    }

    assert (
        maintenance_approved(
            policy_repository_root,
            {**github_action_environment, "GITHUB_EVENT_PATH": str(inside_checkout_event_path)},
        )
        is False
    )
    assert (
        maintenance_approved(
            policy_repository_root,
            {**github_action_environment, "GITHUB_EVENT_PATH": str(outside_checkout_event_path)},
        )
        is True
    )

    unlabeled_event_path = tmp_path / "unlabeled.json"
    unlabeled_event_path.write_text(
        _serialize_fixture_json({"pull_request": {"labels": []}}),
        encoding="utf-8",
    )
    assert (
        maintenance_approved(
            policy_repository_root,
            {**github_action_environment, "GITHUB_EVENT_PATH": str(unlabeled_event_path)},
        )
        is False
    )
    assert (
        maintenance_approved(
            policy_repository_root,
            {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/main"},
        )
        is True
    )


def test_new_python_noqa_requires_rule_and_reason(policy_repository_root: Path) -> None:
    """Only new unjustified Python suppressions fail; legacy and strings are allowed."""
    _write_fixture_file(policy_repository_root, "src/legacy.py", "FIRST = 1\nLEGACY = 2  # noqa\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/legacy.py")
    _write_fixture_file(policy_repository_root, "src/legacy.py", "FIRST = 3\nLEGACY = 2  # noqa\n")
    _write_fixture_file(
        policy_repository_root,
        "src/new.py",
        "\n".join(
            [
                "A = 1  # noqa",
                "B = 2  # noqa: F401",
                "# ruff: noqa",
                "# ruff: noqa: F401",
                "C = 3  # noqa: F401  # plugin re-export",
                "# ruff: noqa: F401  # plugin facade",
                'D = "# noqa"',
            ]
        )
        + "\n",
    )

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path, detected_policy_violation.line)
        for detected_policy_violation in detected_policy_violations
    ] == [
        ("POLICY004", "src/new.py", 1),
        ("POLICY004", "src/new.py", 2),
        ("POLICY004", "src/new.py", 3),
        ("POLICY004", "src/new.py", 4),
    ]


def test_new_eslint_disable_requires_rules_and_reason(policy_repository_root: Path) -> None:
    """Only new unjustified ESLint comments fail across JS and Vue comments."""
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/src/legacy.ts",
        "// eslint-disable-next-line no-console\nconsole.log('legacy')\n",
    )
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/frontend/src/legacy.ts")
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/src/legacy.ts",
        "// eslint-disable-next-line no-console\nconsole.log('updated')\n",
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/src/new.ts",
        "\n".join(
            [
                "// eslint-disable-next-line no-console",
                "console.log('legacy')",
                "// eslint-disable-next-line no-console -- terminal diagnostics",
                "console.log('ok')",
                "// eslint-disable-next-line -- missing rule",
                "console.log('bad')",
                "// eslint-disable no-console",
                'const label = "eslint-disable-next-line no-console"',
                "/* eslint-disable @typescript-eslint/no-explicit-any -- dynamic external payload */",
                "export const value: any = 1",
            ]
        )
        + "\n",
    )
    _write_fixture_file(
        policy_repository_root,
        "src/frontend/src/panel.vue",
        "\n".join(
            [
                "<template>",
                "  <!-- eslint-disable-next-line vue/no-v-html -->",
                '  <div v-html="content" />',
                "  <!-- eslint-disable-next-line vue/no-v-html -- trusted sanitized content -->",
                "</template>",
            ]
        )
        + "\n",
    )

    detected_policy_violations = check_repository(policy_repository_root, base=trusted_base_commit)

    assert [
        (detected_policy_violation.rule, detected_policy_violation.path, detected_policy_violation.line)
        for detected_policy_violation in detected_policy_violations
    ] == [
        ("POLICY004", "src/frontend/src/new.ts", 1),
        ("POLICY004", "src/frontend/src/new.ts", 5),
        ("POLICY004", "src/frontend/src/new.ts", 7),
        ("POLICY004", "src/frontend/src/panel.vue", 2),
    ]


def test_main_reports_clean_and_violating_runs(
    policy_repository_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI uses an explicit local base and returns conventional exit codes."""
    for environment_variable_name in ("GITHUB_ACTIONS", "GITHUB_EVENT_NAME", "GITHUB_EVENT_PATH", "GITHUB_REF"):
        monkeypatch.delenv(environment_variable_name, raising=False)
    _write_fixture_file(policy_repository_root, "src/app.py", "VALUE = 1\n")
    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# checker\n")
    trusted_base_commit = _commit_fixture_files(policy_repository_root, "src/app.py", "scripts/check_policy.py")

    assert main([str(policy_repository_root), "--base", trusted_base_commit]) == 0

    _write_fixture_file(policy_repository_root, "scripts/check_policy.py", "# changed checker\n")
    assert main([str(policy_repository_root), "--base", trusted_base_commit]) == 1
