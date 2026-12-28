"""Enforce trusted Git baselines, policy stability, and justified suppressions."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
import tomllib
from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.standards.diagnostics import Diagnostic

ROOT = Path(__file__).resolve().parents[1]
MAINTENANCE_LABEL = "standards-maintenance"
I18N_BASELINE = "scripts/i18n_baseline.json"
FRONTEND_BASELINE = "src/frontend/eslint/naming-baseline.json"
FRONTEND_BASELINE_ROOT = "src/frontend/"
BASELINES = {
    I18N_BASELINE: "space_tokens",
    FRONTEND_BASELINE: "list",
}
PROTECTED_FILES = frozenset(
    {
        ".github/CODEOWNERS",
        "AGENTS.md",
        ".agents/skills/semantic-rename/SKILL.md",
        ".agents/skills/standards-maintenance/SKILL.md",
        "scripts/check_policy.py",
        "scripts/check_standards.py",
        ".agents/skills/semantic-rename/scripts/check_semantic_rename.ps1",
        "scripts/check_semantic_rename.ps1",  # Protect deletion of the former entry and prevent unreviewed reinstatement.
        "scripts/check_architecture.py",
        "scripts/check_i18n.py",
        "scripts/ci_tests.py",
        "scripts/pytest_collection.py",
        "scripts/release.py",
        "src/astrophoto/AGENTS.md",
        "src/frontend/AGENTS.md",
        "src/frontend/eslint.config.mjs",
        "src/frontend/tests/integration/namingRules.test.ts",
    }
)
PROTECTED_PREFIXES = (
    ".github/workflows/",
    "docs/standards/",
    "scripts/standards/",
    "src/frontend/eslint/",
    "tests/unit/architecture/",
    "tests/unit/standards/",
)
PROTECTED_CONFIG_NAMES = frozenset({"pytest.ini", "tox.ini", "setup.cfg", "ruff.toml", ".ruff.toml"})
PROJECTED_FILES = ("pyproject.toml", "src/frontend/package.json")
FRONTEND_CHECK_SCRIPTS = ("build", "lint", "test", "typecheck", "typecheck:test")
MAINTENANCE_DOC_PREFIXES = (".agents/notes/", "docs/")
MAINTENANCE_DOC_FILES = frozenset({"scripts/README.md"})
SCAN_SUFFIXES = frozenset({".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue"})
SCAN_EXCLUDED_PREFIXES = (".artifact/", "js/", "reference/", "src/frontend/dist/", "src/frontend/node_modules/")

_PYTHON_SUFFIXES = frozenset({".py", ".pyi"})
_PYTHON_NOQA = re.compile(r"^#\s*(?:(?:ruff|flake8)\s*:\s*)?noqa\b(?P<tail>.*)$", re.IGNORECASE)
_PYTHON_CODE = re.compile(r"[A-Za-z]+[0-9]+")
_ESLINT_DIRECTIVE = re.compile(r"^\s*(?:\*+\s*)?(?P<directive>eslint-disable(?:-next-line|-line)?(?![-\w]))")
_ESLINT_RULE = re.compile(r"(?:@[\w.-]+/)?[\w.-]+(?:/[\w.-]+)*")


class GitError(RuntimeError):
    """Report a Git command or trusted-base resolution failure."""


@dataclass(frozen=True, slots=True)
class ChangedFile:
    """Describe one working-tree difference from the trusted Git base."""

    path: str
    status: str
    old_path: str | None = None


@dataclass(frozen=True, slots=True)
class Suppression:
    """Describe one inline suppression comment and whether it gives a reason."""

    line: int
    key: str
    qualified: bool


def _git_result(
    root: Path,
    args: Sequence[str],
    environment: Mapping[str, str] | None = None,
    standard_input: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git without shell expansion or user diff drivers."""
    command = [
        "git",
        "-C",
        str(root),
        "--no-pager",
        "-c",
        "core.quotepath=false",
        *args,
    ]
    return subprocess.run(
        command,
        capture_output=True,
        check=False,
        env=environment,
        input=standard_input,
    )


def _git(root: Path, *args: str) -> bytes:
    """Run Git and propagate failures with the command context."""
    result = _git_result(root, args)
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args)} failed: {detail or f'exit {result.returncode}'}")
    return result.stdout


def _repository_root(root: Path) -> Path:
    """Resolve and verify the exact Git worktree root."""
    root = root.resolve()
    try:
        top = Path(_git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve()
    except (GitError, UnicodeDecodeError) as exc:
        raise GitError(f"not a Git worktree: {root}") from exc
    if top != root:
        raise GitError(f"root must be the repository root: {root}")
    return root


def _git_blob(root: Path, revision: str, relative: str) -> bytes | None:
    """Read an optional blob from a trusted Git revision."""
    result = _git_result(root, ("cat-file", "blob", f"{revision}:{relative}"))
    return result.stdout if result.returncode == 0 else None


def _git_object_directory(root: Path) -> Path:
    """Resolve the repository object directory without writing through Git."""
    raw = _git(root, "rev-parse", "--git-path", "objects").decode("utf-8").strip()
    path = Path(raw)
    return (path if path.is_absolute() else root / path).resolve()


def _git_deleted_paths(root: Path, base: str) -> list[str]:
    """Return tracked working-tree deletions against the trusted base."""
    raw = _git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--no-renames",
        "--diff-filter=D",
        "--no-ext-diff",
        base,
        "--",
    )
    tokens = raw.decode("utf-8", "surrogateescape").split("\0")
    deleted_paths: list[str] = []
    position = 0
    while position + 1 < len(tokens):
        status = tokens[position]
        path = tokens[position + 1]
        position += 2
        if status.startswith("D") and path:
            deleted_paths.append(path)
    return sorted(set(deleted_paths))


def _detect_git_renames(
    root: Path,
    base: str,
    target_paths: Sequence[str],
) -> dict[str, str]:
    """Return Git-detected renames from a trusted base to the working tree.

    A temporary index and object directory keep rename detection read-only for
    the repository itself. Only tracked deletions and explicitly requested
    current target paths enter that temporary index.
    """
    repository_objects = _git_object_directory(root)
    deleted_paths = _git_deleted_paths(root, base)
    added_paths = sorted({path for path in target_paths if _valid_repo_path(path)})
    indexed_paths = sorted(set(deleted_paths) | set(added_paths))
    with tempfile.TemporaryDirectory(prefix="astrophoto-policy-") as temporary_directory:
        temporary_root = Path(temporary_directory)
        temporary_index = temporary_root / "index"
        temporary_objects = temporary_root / "objects"
        temporary_objects.mkdir()
        environment = os.environ.copy()
        environment.update(
            {
                "GIT_INDEX_FILE": str(temporary_index),
                "GIT_OBJECT_DIRECTORY": str(temporary_objects),
                "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(repository_objects),
            }
        )
        read_tree_command = ("read-tree", base)
        read_tree_result = _git_result(root, read_tree_command, environment)
        if read_tree_result.returncode:
            detail = read_tree_result.stderr.decode("utf-8", "replace").strip()
            raise GitError(f"git {' '.join(read_tree_command)} failed: {detail or f'exit {read_tree_result.returncode}'}")
        if indexed_paths:
            payload = ("\0".join(indexed_paths) + "\0").encode("utf-8", "surrogateescape")
            update_command = ("update-index", "--add", "--remove", "-z", "--stdin")
            update_result = _git_result(root, update_command, environment, standard_input=payload)
            if update_result.returncode:
                detail = update_result.stderr.decode("utf-8", "replace").strip()
                raise GitError(f"git {' '.join(update_command)} failed: {detail or f'exit {update_result.returncode}'}")
        diff_command = (
            "diff",
            "--cached",
            "--name-status",
            "-z",
            "--find-renames",
            "--diff-filter=R",
            "--no-ext-diff",
            base,
            "--",
        )
        diff_result = _git_result(root, diff_command, environment)
        if diff_result.returncode:
            detail = diff_result.stderr.decode("utf-8", "replace").strip()
            raise GitError(f"git {' '.join(diff_command)} failed: {detail or f'exit {diff_result.returncode}'}")
        tokens = diff_result.stdout.decode("utf-8", "surrogateescape").split("\0")
        renames: dict[str, str] = {}
        position = 0
        while position < len(tokens):
            status = tokens[position]
            position += 1
            if not status:
                continue
            if status[0] != "R" or position + 1 >= len(tokens):
                position += 1
                continue
            old_path = tokens[position]
            new_path = tokens[position + 1]
            position += 2
            renames[new_path] = old_path
        return renames


def _baseline_repository_path(baseline_path: str, entry_path: str) -> str:
    """Resolve a baseline key against the root used by its checker."""
    if baseline_path == FRONTEND_BASELINE:
        return f"{FRONTEND_BASELINE_ROOT}{entry_path}"
    return entry_path


def _is_zero_oid(value: str) -> bool:
    """Detect the all-zero before SHA used for a newly created branch or tag."""
    return bool(value) and set(value) == {"0"}


def _valid_repo_path(value: str) -> bool:
    """Require canonical repository-relative POSIX paths."""
    if not value or value.startswith("/") or "\\" in value or re.match(r"^[A-Za-z]:", value):
        return False
    if any(ord(character) < 32 for character in value):
        return False
    if any(part in {"", ".", ".."} for part in value.split("/")):
        return False
    return PurePosixPath(value).as_posix() == value


def _trusted_event_path(root: Path, environ: Mapping[str, str]) -> Path | None:
    """Return the GitHub event file only when it lives outside the checkout."""
    if environ.get("GITHUB_ACTIONS") != "true":
        return None
    raw = environ.get("GITHUB_EVENT_PATH")
    if not raw:
        return None
    try:
        path = Path(raw).resolve()
        if path.is_relative_to(root.resolve()):
            return None
    except OSError:
        return None
    return path


def _read_event(root: Path, environ: Mapping[str, str]) -> dict[str, Any] | None:
    """Read the GitHub event payload from the runner-provided location."""
    path = _trusted_event_path(root, environ)
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def maintenance_approved(root: Path, environ: Mapping[str, str] | None = None) -> bool:
    """Authorize maintenance only from an external event label or trusted ref."""
    environment = os.environ if environ is None else environ
    if environment.get("GITHUB_ACTIONS") != "true":
        return False
    event_name = environment.get("GITHUB_EVENT_NAME", "")
    ref = environment.get("GITHUB_REF", "")
    if event_name in {"push", "workflow_dispatch", "workflow_call"} and (ref == "refs/heads/main" or ref.startswith("refs/tags/")):
        return True
    if event_name != "pull_request":
        return False
    event = _read_event(root, environment)
    if event is None:
        return False
    pull_request = event.get("pull_request")
    labels = pull_request.get("labels") if isinstance(pull_request, dict) else None
    if not isinstance(labels, list):
        return False
    return any(isinstance(label, dict) and label.get("name") == MAINTENANCE_LABEL for label in labels)


def _base_from_event(root: Path, environ: Mapping[str, str]) -> str | None:
    """Use GitHub's trusted base SHA instead of a branch name that can move."""
    if environ.get("GITHUB_ACTIONS") != "true":
        return None
    event_name = environ.get("GITHUB_EVENT_NAME", "")
    event = _read_event(root, environ)
    if event is None:
        return None
    if event_name == "pull_request":
        pull_request = event.get("pull_request")
        base = pull_request.get("base") if isinstance(pull_request, dict) else None
        sha = base.get("sha") if isinstance(base, dict) else None
        return sha if isinstance(sha, str) and sha else None
    if event_name == "merge_group":
        merge_group = event.get("merge_group")
        sha = merge_group.get("base_sha") if isinstance(merge_group, dict) else None
        return sha if isinstance(sha, str) and sha else None
    if event_name == "push":
        before = event.get("before")
        if isinstance(before, str) and before and not _is_zero_oid(before):
            return before
    return None


def _resolve_base(root: Path, explicit: str | None, environ: Mapping[str, str] | None = None) -> str:
    """Resolve the trusted Git comparison commit to an immutable object ID."""
    environment = os.environ if environ is None else environ
    reference = explicit or _base_from_event(root, environment) or "origin/main"
    result = _git_result(root, ("rev-parse", "--verify", f"{reference}^{{commit}}"))
    if result.returncode:
        raise GitError(f"cannot resolve trusted Git base {reference!r}; fetch full history or pass --base")
    return result.stdout.decode("utf-8").strip()


def _changed_files(root: Path, base: str) -> list[ChangedFile]:
    """List all committed, staged, unstaged, and untracked changes from base."""
    raw = _git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--find-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--diff-filter=ACDMRTUXB",
        base,
        "--",
    )
    tokens = raw.decode("utf-8", "surrogateescape").split("\0")
    changes: list[ChangedFile] = []
    index = 0
    while index < len(tokens):
        status = tokens[index]
        index += 1
        if not status:
            continue
        if status[0] in {"R", "C"}:
            if index + 1 >= len(tokens):
                break
            old_path = tokens[index]
            new_path = tokens[index + 1]
            index += 2
            changes.append(ChangedFile(new_path, status, old_path))
        else:
            if index >= len(tokens):
                break
            changes.append(ChangedFile(tokens[index], status))
            index += 1
    known = {change.path for change in changes}
    raw_untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    for path in raw_untracked.decode("utf-8", "surrogateescape").split("\0"):
        if path and path not in known:
            changes.append(ChangedFile(path, "A"))
    return sorted(changes, key=lambda item: (item.path, item.status, item.old_path or ""))


def _touched_paths(changes: Sequence[ChangedFile]) -> set[str]:
    """Return both sides of every change, including renames."""
    paths: set[str] = set()
    for change in changes:
        paths.add(change.path)
        if change.old_path:
            paths.add(change.old_path)
    return paths


def _read_base_text(root: Path, base: str, relative: str) -> tuple[str | None, str | None]:
    """Read a trusted UTF-8 file without consulting the working tree."""
    blob = _git_blob(root, base, relative)
    if blob is None:
        return None, None
    try:
        return blob.decode("utf-8-sig"), None
    except UnicodeDecodeError as exc:
        return None, str(exc)


def _read_current(root: Path, relative: str) -> tuple[str | None, str | None]:
    """Read a regular repository file without following symlinks or escapes."""
    if not _valid_repo_path(relative):
        return None, f"invalid repository path {relative!r}"
    path = root.joinpath(*relative.split("/"))
    try:
        exists = path.exists() or path.is_symlink()
    except OSError as exc:
        return None, str(exc)
    if not exists:
        return None, None
    if path.is_symlink():
        return None, f"refusing symbolic link {relative!r}"
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        return None, str(exc)
    if not resolved.is_relative_to(root):
        return None, f"path escapes repository boundary: {relative!r}"
    if not path.is_file():
        return None, f"path is not a regular file: {relative!r}"
    try:
        return path.read_text(encoding="utf-8-sig"), None
    except (OSError, UnicodeDecodeError) as exc:
        return None, str(exc)


def _worktree_exists(root: Path, relative: str) -> bool:
    """Return whether a safe regular file exists at a repository-relative path."""
    text, error = _read_current(root, relative)
    return text is not None and error is None


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate JSON keys before decoding can overwrite an earlier value."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _load_json(text: str) -> object:
    """Decode JSON while preserving duplicate-key rejection."""
    return json.loads(text, object_pairs_hook=_unique_object)


def _parse_baseline(text: str, kind: str) -> dict[str, Counter[str]]:
    """Validate a baseline mapping and turn every entry into a multiset."""
    data = _load_json(text)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    result: dict[str, Counter[str]] = {}
    for path, value in data.items():
        if not isinstance(path, str) or not _valid_repo_path(path):
            raise ValueError(f"invalid baseline path {path!r}")
        if kind == "space_tokens":
            if not isinstance(value, str):
                raise ValueError(f"{path!r} must map to a space-separated fingerprint string")
            tokens = value.split()
        else:
            if not isinstance(value, list) or not all(
                isinstance(token, str) and token and not any(character.isspace() for character in token) for token in value
            ):
                raise ValueError(f"{path!r} must map to a list of non-empty fingerprints")
            tokens = value
        result[path] = Counter(tokens)
    return result


def _baseline_counts(baseline: Mapping[str, Counter[str]]) -> Counter[tuple[str, str]]:
    """Flatten path-local multisets for monotonic comparison."""
    counts: Counter[tuple[str, str]] = Counter()
    for path, tokens in baseline.items():
        for token, count in tokens.items():
            counts[path, token] = count
    return counts


def _tracked_blob_paths(root: Path, base: str) -> set[str]:
    """Collect original file identities with one Git call, excluding submodules."""
    entries = _git(root, "ls-tree", "-r", "-z", base).split(b"\0")
    return {
        path.decode("utf-8", "surrogateescape")
        for entry in entries
        if entry
        for metadata, path in [entry.split(b"\t", 1)]
        if metadata.split()[1] == b"blob"
    }


def _initial_baseline_targets(root: Path, base: str, tracked_paths: set[str]) -> list[str]:
    """Collect explicit current paths that initial baselines need to validate."""
    targets: set[str] = set()
    for baseline_path, kind in BASELINES.items():
        base_text, base_error = _read_base_text(root, base, baseline_path)
        if base_error or base_text is not None:
            continue
        current_text, current_error = _read_current(root, baseline_path)
        if current_error or current_text is None:
            continue
        try:
            current = _parse_baseline(current_text, kind)
        except ValueError:
            continue
        for entry_path in current:
            repository_path = _baseline_repository_path(baseline_path, entry_path)
            if _worktree_exists(root, repository_path) and repository_path not in tracked_paths:
                targets.add(repository_path)
    return sorted(targets)


def _check_baselines(root: Path, base: str, maintenance: bool) -> tuple[list[Diagnostic], set[str]]:
    """Reject baseline growth and replacements while permitting shrink-only cleanup."""
    violations: list[Diagnostic] = []
    governance: set[str] = set()
    detected_renames: dict[str, str] | None = None
    tracked_paths = _tracked_blob_paths(root, base) if maintenance else set()
    for baseline_path, kind in BASELINES.items():
        base_text, base_error = _read_base_text(root, base, baseline_path)
        if base_error:
            violations.append(Diagnostic(baseline_path, 1, "POLICY006", "baseline", f"cannot decode trusted baseline: {base_error}"))
            continue
        current_text, current_error = _read_current(root, baseline_path)
        if current_error:
            violations.append(Diagnostic(baseline_path, 1, "POLICY006", "baseline", f"cannot read current baseline: {current_error}"))
            continue
        if base_text is None:
            if current_text is None:
                continue
            try:
                current = _parse_baseline(current_text, kind)
            except ValueError as exc:
                violations.append(Diagnostic(baseline_path, 1, "POLICY006", "baseline", f"invalid baseline: {exc}"))
                continue
            governance.add(baseline_path)
            if not maintenance:
                violations.append(
                    Diagnostic(
                        baseline_path,
                        1,
                        "POLICY007",
                        "baseline",
                        "baseline is absent from the trusted base; initial creation requires a standards-maintenance change",
                    )
                )
                continue
            for entry_path in sorted(current):
                repository_path = _baseline_repository_path(baseline_path, entry_path)
                if not _worktree_exists(root, repository_path):
                    violations.append(
                        Diagnostic(
                            baseline_path,
                            1,
                            "POLICY001",
                            "baseline",
                            f"initial baseline records {entry_path!r} ({repository_path!r}), which is missing from the current tree",
                        )
                    )
                    continue
                if repository_path in tracked_paths:
                    continue
                if detected_renames is None:
                    detected_renames = _detect_git_renames(root, base, _initial_baseline_targets(root, base, tracked_paths))
                if repository_path not in detected_renames:
                    violations.append(
                        Diagnostic(
                            baseline_path,
                            1,
                            "POLICY001",
                            "baseline",
                            f"initial baseline records new path {entry_path!r} ({repository_path!r}); only paths in the trusted base or Git-detected renames are allowed",
                        )
                    )
            continue
        try:
            previous = _parse_baseline(base_text, kind)
        except ValueError as exc:
            violations.append(Diagnostic(baseline_path, 1, "POLICY006", "baseline", f"invalid trusted-base baseline: {exc}"))
            continue
        if current_text is None:
            violations.append(
                Diagnostic(
                    baseline_path,
                    1,
                    "POLICY005",
                    "baseline",
                    "baseline file required by the trusted base is missing; restore it",
                )
            )
            continue
        try:
            current = _parse_baseline(current_text, kind)
        except ValueError as exc:
            violations.append(Diagnostic(baseline_path, 1, "POLICY006", "baseline", f"invalid baseline: {exc}"))
            continue
        additions: dict[str, list[tuple[str, int]]] = {}
        difference = _baseline_counts(current) - _baseline_counts(previous)
        for (entry_path, token), count in difference.items():
            additions.setdefault(entry_path, []).append((token, count))
        if not additions:
            continue
        governance.add(baseline_path)
        if maintenance:
            for entry_path in sorted(additions):
                repository_path = _baseline_repository_path(baseline_path, entry_path)
                if repository_path not in tracked_paths or not _worktree_exists(root, repository_path):
                    violations.append(
                        Diagnostic(
                            baseline_path,
                            1,
                            "POLICY001",
                            "baseline",
                            f"cannot add fingerprint(s) for {entry_path!r} ({repository_path!r}); only paths present in the trusted base and current tree may be baselined",
                        )
                    )
            continue
        for entry_path in sorted(additions):
            added = sorted(additions[entry_path])
            total = sum(count for _, count in added)
            shown = ", ".join(repr(token) for token, _ in added[:3])
            suffix = "" if len(added) <= 3 else ", ..."
            violations.append(
                Diagnostic(
                    baseline_path,
                    1,
                    "POLICY001",
                    "baseline",
                    f"adds or replaces {total} fingerprint(s) for {entry_path!r} ({shown}{suffix}); fix the finding or use a standards-maintenance change",
                )
            )
    return violations, governance


def _projection(path: str, data: dict[str, Any]) -> dict[str, Any]:
    """Extract only standards-bearing configuration from a shared manifest."""
    if path == "pyproject.toml":
        tool = data.get("tool")
        tool_map = tool if isinstance(tool, dict) else {}
        pytest_config = tool_map.get("pytest")
        ini_options = pytest_config.get("ini_options") if isinstance(pytest_config, dict) else None
        return {"ruff": tool_map.get("ruff"), "pytest.ini_options": ini_options}
    scripts = data.get("scripts")
    script_map = (
        {key: scripts.get(key) for key in FRONTEND_CHECK_SCRIPTS}
        if isinstance(scripts, dict)
        else {key: None for key in FRONTEND_CHECK_SCRIPTS}
    )
    return {"eslintConfig": data.get("eslintConfig"), "scripts": script_map}


def _without_projection(path: str, data: dict[str, Any]) -> dict[str, Any]:
    """Remove standards-bearing keys before checking a maintenance-only diff."""
    result = deepcopy(data)
    if path == "pyproject.toml":
        tool = result.get("tool")
        if isinstance(tool, dict):
            tool.pop("ruff", None)
            pytest_config = tool.get("pytest")
            if isinstance(pytest_config, dict):
                pytest_config.pop("ini_options", None)
                if not pytest_config:
                    tool.pop("pytest", None)
            if not tool:
                result.pop("tool", None)
        return result
    scripts = result.get("scripts")
    if isinstance(scripts, dict):
        for key in FRONTEND_CHECK_SCRIPTS:
            scripts.pop(key, None)
        if not scripts:
            result.pop("scripts", None)
    result.pop("eslintConfig", None)
    return result


def _parse_projection_file(path: str, text: str) -> dict[str, Any]:
    """Parse a protected shared manifest into a mapping."""
    if path == "pyproject.toml":
        data = tomllib.loads(text)
    else:
        data = _load_json(text)
    if not isinstance(data, dict):
        raise ValueError("expected a top-level object")
    return data


def _projection_changed(root: Path, base: str, path: str) -> tuple[bool, str | None]:
    """Compare standards-bearing settings in a shared configuration file."""
    base_text, base_error = _read_base_text(root, base, path)
    if base_error:
        return False, f"cannot read trusted {path}: {base_error}"
    current_text, current_error = _read_current(root, path)
    if current_error:
        return False, f"cannot read current {path}: {current_error}"
    if base_text is None and current_text is None:
        return False, None
    if base_text is None or current_text is None:
        return True, None
    try:
        base_data = _parse_projection_file(path, base_text)
    except (ValueError, tomllib.TOMLDecodeError) as exc:
        return False, f"cannot parse trusted {path}: {exc}"
    try:
        current_data = _parse_projection_file(path, current_text)
    except (ValueError, tomllib.TOMLDecodeError) as exc:
        return False, f"cannot parse current {path}: {exc}"
    return _projection(path, base_data) != _projection(path, current_data), None


def _projection_only_change(root: Path, base: str, path: str) -> bool:
    """Return whether a shared manifest changed only its standards projection."""
    base_text, _ = _read_base_text(root, base, path)
    current_text, _ = _read_current(root, path)
    if base_text is None or current_text is None:
        return False
    try:
        base_data = _parse_projection_file(path, base_text)
        current_data = _parse_projection_file(path, current_text)
    except (ValueError, tomllib.TOMLDecodeError):
        return False
    return _without_projection(path, base_data) == _without_projection(path, current_data)


def _is_protected_path(path: str) -> bool:
    """Return whether a path encodes standards, checks, or workflow authority."""
    if path in BASELINES:
        return False
    if path in PROTECTED_FILES or any(path.startswith(prefix) for prefix in PROTECTED_PREFIXES):
        return True
    name = PurePosixPath(path).name
    return name in PROTECTED_CONFIG_NAMES or name.startswith("eslint.config.")


def _is_maintenance_path(root: Path, base: str, path: str) -> bool:
    """Return whether a path belongs in a dedicated maintenance-only diff."""
    if _is_protected_path(path) or path in BASELINES:
        return True
    if path in PROJECTED_FILES:
        return _projection_only_change(root, base, path)
    if path in MAINTENANCE_DOC_FILES or any(path.startswith(prefix) for prefix in MAINTENANCE_DOC_PREFIXES):
        return True
    return False


def _protected_changes(root: Path, base: str, touched: set[str]) -> tuple[dict[str, str], list[Diagnostic]]:
    """Find direct policy edits and protected configuration projections."""
    reasons: dict[str, str] = {}
    violations: list[Diagnostic] = []
    for path in sorted(touched):
        if not _is_protected_path(path):
            continue
        reasons[path] = "protected policy, checker, workflow, or standards test changed"
        _text, error = _read_current(root, path)
        if error:
            violations.append(Diagnostic(path, 1, "POLICY006", "policy", error))
    for path in PROJECTED_FILES:
        if path not in touched:
            continue
        changed, error = _projection_changed(root, base, path)
        if error:
            violations.append(Diagnostic(path, 1, "POLICY006", "configuration", error))
        elif changed:
            reasons[path] = "protected standards configuration changed"
    return reasons, violations


def _first_enablement(root: Path, base: str) -> bool:
    """Detect rollout before check_policy existed in the trusted base."""
    return _git_blob(root, base, "scripts/check_policy.py") is None


def _parse_python_noqa(comment: str, line: int) -> Suppression | None:
    """Parse a noqa comment and require a rule list plus a reason."""
    match = _PYTHON_NOQA.match(comment.strip())
    if match is None:
        return None
    tail = match.group("tail").strip()
    qualified = False
    if tail.startswith(":"):
        after = tail[1:].lstrip()
        cursor = 0
        codes: list[str] = []
        while True:
            code_match = _PYTHON_CODE.match(after, cursor)
            if code_match is None:
                break
            codes.append(code_match.group(0))
            cursor = code_match.end()
            separator = re.match(r"\s*,\s*|\s+", after[cursor:])
            if separator is None:
                break
            next_position = cursor + separator.end()
            if _PYTHON_CODE.match(after, next_position) is None:
                break
            cursor = next_position
        remainder = after[cursor:].strip()
        remainder = remainder.lstrip("#-:(").strip()
        if remainder.endswith(")"):
            remainder = remainder[:-1].rstrip()
        qualified = bool(codes) and any(character.isalnum() for character in remainder)
    key = re.sub(r"\s+", " ", comment.strip())
    return Suppression(line, key, qualified)


def _python_suppressions(source: str) -> list[Suppression]:
    """Collect only real Python comments so string literals are ignored."""
    found: list[Suppression] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                parsed = _parse_python_noqa(token.string, token.start[0])
                if parsed is not None:
                    found.append(parsed)
    except (IndentationError, tokenize.TokenError):
        pass
    return found


def _append_block_comment(comments: list[tuple[int, str]], start_line: int, content: str) -> None:
    """Preserve line numbers for directives inside multiline block comments."""
    for offset, part in enumerate(content.split("\n")):
        comments.append((start_line + offset, part))


def _frontend_comment_lines(source: str) -> list[tuple[int, str]]:
    """Extract JavaScript and HTML comments without scanning string literals."""
    comments: list[tuple[int, str]] = []
    index = 0
    line = 1
    length = len(source)
    quote: str | None = None
    block: str | None = None
    block_line = 1
    block_chars: list[str] = []
    while index < length:
        character = source[index]
        next_character = source[index + 1] if index + 1 < length else ""
        if block is not None:
            if block == "/*" and character == "*" and next_character == "/":
                _append_block_comment(comments, block_line, "".join(block_chars))
                block = None
                block_chars.clear()
                index += 2
                continue
            if block == "<!--" and source.startswith("-->", index):
                _append_block_comment(comments, block_line, "".join(block_chars))
                block = None
                block_chars.clear()
                index += 3
                continue
            block_chars.append(character)
            if character == "\n":
                line += 1
            index += 1
            continue
        if quote is not None:
            if character == "\\":
                index += 2
                continue
            if character == quote:
                quote = None
            elif character == "\n" and quote != "`":
                quote = None
            if character == "\n":
                line += 1
            index += 1
            continue
        if character in {"'", '"', "`"}:
            quote = character
            index += 1
            continue
        if source.startswith("//", index):
            end = source.find("\n", index + 2)
            if end == -1:
                end = length
            comments.append((line, source[index + 2 : end]))
            index = end
            continue
        if source.startswith("/*", index):
            block = "/*"
            block_line = line
            block_chars = []
            index += 2
            continue
        if source.startswith("<!--", index):
            block = "<!--"
            block_line = line
            block_chars = []
            index += 4
            continue
        if character == "\n":
            line += 1
        index += 1
    if block is not None:
        _append_block_comment(comments, block_line, "".join(block_chars))
    return comments


def _parse_eslint_directive(comment: str, line: int) -> Suppression | None:
    """Parse an ESLint disable comment and require named rules plus a reason."""
    match = _ESLINT_DIRECTIVE.match(comment)
    if match is None:
        return None
    directive = match.group("directive")
    rest = comment[match.end() :].strip()
    rules_part, separator, reason = rest.partition("--")
    rules = [token for token in re.split(r"[\s,]+", rules_part.strip()) if token]
    valid_rules = bool(rules) and all(_ESLINT_RULE.fullmatch(token) for token in rules)
    qualified = bool(separator) and valid_rules and any(character.isalnum() for character in reason)
    key = re.sub(r"\s+", " ", f"{directive} {rest}".strip())
    return Suppression(line, key, qualified)


def _frontend_suppressions(source: str) -> list[Suppression]:
    """Collect new-style ESLint disable comments in JavaScript, TypeScript, and Vue."""
    found: list[Suppression] = []
    for line, comment in _frontend_comment_lines(source):
        parsed = _parse_eslint_directive(comment, line)
        if parsed is not None:
            found.append(parsed)
    return found


def _is_scanned_source(path: str) -> bool:
    """Limit suppression scanning to maintained source files."""
    if path.startswith(SCAN_EXCLUDED_PREFIXES):
        return False
    return PurePosixPath(path).suffix in SCAN_SUFFIXES


def _suppression_findings(root: Path, base: str, changes: Sequence[ChangedFile]) -> list[Diagnostic]:
    """Report unjustified suppressions newly introduced in changed source files."""
    findings: list[Diagnostic] = []
    for change in changes:
        if not _is_scanned_source(change.path):
            continue
        current_text, current_error = _read_current(root, change.path)
        if current_error:
            findings.append(Diagnostic(change.path, 1, "POLICY006", "source", current_error))
            continue
        if current_text is None:
            continue
        is_python = PurePosixPath(change.path).suffix in _PYTHON_SUFFIXES
        parser = _python_suppressions if is_python else _frontend_suppressions
        base_path = change.old_path or change.path
        base_text, _base_error = _read_base_text(root, base, base_path)
        previous = Counter(item.key for item in (parser(base_text) if base_text is not None else []) if not item.qualified)
        for item in parser(current_text):
            if item.qualified:
                continue
            if previous[item.key]:
                previous[item.key] -= 1
                continue
            if is_python:
                message = "new noqa comment must name rule code(s) and include a reason, for example '# noqa: F401  # plugin re-export'"
            else:
                message = (
                    "new eslint-disable comment must name rule(s) and use a reason, "
                    "for example 'eslint-disable-next-line no-console -- terminal diagnostics'"
                )
            findings.append(Diagnostic(change.path, item.line, "POLICY004", "suppression", message))
    return findings


def check_repository(
    root: Path = ROOT,
    *,
    base: str | None = None,
    maintenance: bool = False,
) -> list[Diagnostic]:
    """Check all policy invariants against a trusted Git base."""
    repository = _repository_root(Path(root))
    base_sha = _resolve_base(repository, base)
    changes = _changed_files(repository, base_sha)
    touched = _touched_paths(changes)
    violations, baseline_governance = _check_baselines(repository, base_sha, maintenance)
    protected_reasons, protected_errors = _protected_changes(repository, base_sha, touched)
    violations.extend(protected_errors)
    governance = set(protected_reasons) | baseline_governance
    if not maintenance:
        for path, reason in sorted(protected_reasons.items()):
            violations.append(
                Diagnostic(
                    path,
                    1,
                    "POLICY002",
                    "policy",
                    f"{reason}; use a dedicated standards-maintenance change",
                )
            )
    elif governance and not _first_enablement(repository, base_sha):
        for path in sorted(touched):
            if not _is_maintenance_path(repository, base_sha, path):
                violations.append(
                    Diagnostic(
                        path,
                        1,
                        "POLICY003",
                        "maintenance",
                        "standards-maintenance change includes non-policy path; split the business change from policy maintenance",
                    )
                )
    violations.extend(_suppression_findings(repository, base_sha, changes))
    return sorted(violations, key=lambda item: (item.path, item.line, item.rule, item.message))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the policy checker and return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--base", help="Trusted Git revision used as the comparison baseline")
    args = parser.parse_args(argv)
    environment = os.environ
    if environment.get("GITHUB_ACTIONS") == "true" and args.base is not None:
        parser.error("--base cannot override the trusted GitHub base in GitHub Actions")
    try:
        violations = check_repository(
            args.root,
            base=args.base,
            maintenance=maintenance_approved(args.root.resolve(), environment),
        )
    except (GitError, OSError, ValueError) as exc:
        print(f"POLICY000 {exc}")
        return 2
    for item in violations:
        print(item)
    return int(bool(violations))


if __name__ == "__main__":
    raise SystemExit(main())
