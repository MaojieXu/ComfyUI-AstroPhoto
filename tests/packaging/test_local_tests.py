"""Verify local regression scope, accounting and worker isolation on a miniature checkout."""

import csv
import json
import shutil

import pytest
from scripts import ci_tests, local_tests


@pytest.mark.parametrize(
    ("bundle_relative_path", "replacement_file_bytes", "expected_error_text"),
    [
        ("assets/main.css", None, "Missing or empty"),
        ("main.js", b"", "Missing or empty"),
        ("main.js", b"modified", "Bundle differs"),
        ("extra.js", b"extra", "Bundle differs"),
    ],
)
def test_bundle_check_rejects_changed_output(tmp_path, monkeypatch, bundle_relative_path, replacement_file_bytes, expected_error_text):
    """Reject missing, empty, modified or additional build output."""
    monkeypatch.setattr(local_tests, "ROOT", tmp_path)
    source_bundle_root = tmp_path / "js"
    built_bundle_root = tmp_path / "bundle"
    (source_bundle_root / "assets").mkdir(parents=True)
    (source_bundle_root / "main.js").write_bytes(b"export {}")
    (source_bundle_root / "assets/main.css").write_bytes(b"body{}")
    shutil.copytree(source_bundle_root, built_bundle_root)
    local_tests.check_bundle(tmp_path)

    changed_bundle_path = built_bundle_root / bundle_relative_path
    if replacement_file_bytes is None:
        changed_bundle_path.unlink()
    else:
        changed_bundle_path.write_bytes(replacement_file_bytes)
        if replacement_file_bytes == b"":
            # Matching empty files must still fail the required-output check.
            (source_bundle_root / bundle_relative_path).write_bytes(b"")
    with pytest.raises(ValueError, match=expected_error_text):
        local_tests.check_bundle(tmp_path)


def test_quick_runs_only_selected_parameter_without_collecting_other_files(tmp_path, monkeypatch):
    """An unrelated file fails on import and the unselected parameter fails on execution."""
    fixture_project_root = tmp_path / "project"
    fixture_script_root = fixture_project_root / "scripts"
    fixture_script_root.mkdir(parents=True)
    for worker_script_name in ("pytest_worker.py", "pytest_collection.py"):
        shutil.copyfile(local_tests.ROOT / "scripts" / worker_script_name, fixture_script_root / worker_script_name)
    (fixture_project_root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    for unrelated_test_directory in ("tests/unit", "tests/packaging"):
        unrelated_test_path = fixture_project_root / unrelated_test_directory / "test_unrelated.py"
        unrelated_test_path.parent.mkdir(parents=True)
        unrelated_test_path.write_text("raise AssertionError('unrelated file collected')\n", encoding="utf-8")
    selected_test_path = "tests/unit/test_sample.py"
    (fixture_project_root / selected_test_path).write_text(
        "import pytest\n"
        "class TestSelection:\n"
        "    @pytest.mark.parametrize('value', [1, 2])\n"
        "    def test_value(self, value):\n"
        "        assert value == 2\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(local_tests, "ROOT", fixture_project_root)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    selected_case_id = f"{selected_test_path}::TestSelection::test_value[2]"
    _, selected_test_tasks = local_tests.plan(["quick", "--include", selected_case_id, "--include", selected_case_id])
    assert selected_test_tasks == [local_tests.Task("quick", (selected_case_id,))]
    fixture_report_root = tmp_path / "report"
    assert local_tests.run_plan(selected_test_tasks, fixture_report_root) == 0
    worker_test_report = json.loads((fixture_report_root / "quick/pytest.json").read_text(encoding="utf-8"))
    assert worker_test_report["collected"] == [selected_case_id]
    assert worker_test_report["counts"] == {"passed": 1}


def test_quick_preserves_distinct_nodes_and_merges_explicit_parents(tmp_path, monkeypatch):
    """Order must not force a child to run twice or implicitly include its siblings."""
    selected_test_path = "tests/packaging/test_example.py"
    (tmp_path / selected_test_path).parent.mkdir(parents=True)
    (tmp_path / selected_test_path).touch()
    monkeypatch.setattr(local_tests, "ROOT", tmp_path)
    selected_test_class = f"{selected_test_path}::TestExample"
    selected_test_method = f"{selected_test_class}::test_value"
    first_case_id = f"{selected_test_method}[one]"
    second_case_id = f"{selected_test_method}[two::three]"
    quick_plan_arguments = ["quick", "--include", first_case_id, "--include", second_case_id]
    _, selected_test_tasks = local_tests.plan(quick_plan_arguments)
    assert selected_test_tasks[0].args == (first_case_id, second_case_id)
    for parent_test_selection in (selected_test_method, selected_test_class, selected_test_path):
        quick_plan_arguments.extend(("--include", parent_test_selection))
        _, selected_test_tasks = local_tests.plan(quick_plan_arguments)
        assert selected_test_tasks == [local_tests.Task("quick", (parent_test_selection,))]


def test_targeted_modules_merge_only_selected_paths_and_direct_consumers():
    _, selected_test_tasks = local_tests.plan(
        ["targeted", "assets", "http", "assets", "basic_nodes", "--include", "tests/integration/services/assets/test_service.py"]
    )
    assert [selected_test_task.name for selected_test_task in selected_test_tasks] == ["targeted", "basic_nodes"]
    selected_pytest_paths = selected_test_tasks[0].args
    assert "tests/unit/services/assets" in selected_pytest_paths
    assert "tests/unit/api" in selected_pytest_paths
    assert "tests/unit/host" not in selected_pytest_paths
    assert "tests/contract/http" in selected_pytest_paths
    assert "tests/contract/http/test_assets.py" not in selected_pytest_paths
    assert "tests/integration/services/assets" in selected_pytest_paths
    assert "tests/integration/services/assets/test_service.py" not in selected_pytest_paths
    assert "tests/contract/mcp/test_assets.py" in selected_pytest_paths
    assert selected_test_tasks[1].args == tuple(ci_tests.selection("basic_nodes"))
    for module_test_paths in local_tests.SCOPES.values():
        for module_test_path in module_test_paths:
            assert "/" in module_test_path
            assert (local_tests.ROOT / "tests" / module_test_path).exists(), module_test_path


def test_targeted_paths_exclude_unselected_suites():
    selected_test_directory = "tests/unit/core/config"
    selected_test_file = "tests/integration/core/config/test_invalid_documents.py"
    _, selected_test_tasks = local_tests.plan(
        [
            "targeted",
            "--include",
            f"{selected_test_directory}/test_config.py",
            "--include",
            selected_test_directory,
            "--include",
            selected_test_file,
        ]
    )
    assert selected_test_tasks == [local_tests.Task("targeted", (selected_test_directory, selected_test_file))]


def test_software_selection_never_schedules_public_pytest(tmp_path, monkeypatch):
    """Keep the independent suite separate even when its file is also selected."""
    software_test_file = "src/astrophoto_software/basic_nodes/tests/unit/test_sample.py"
    (tmp_path / software_test_file).parent.mkdir(parents=True)
    (tmp_path / software_test_file).touch()
    monkeypatch.setattr(local_tests, "ROOT", tmp_path)
    _, selected_test_tasks = local_tests.plan(["quick", "--include", software_test_file])
    assert selected_test_tasks == [local_tests.Task("basic_nodes", (software_test_file,))]
    _, selected_test_tasks = local_tests.plan(["targeted", "basic_nodes", "--include", software_test_file])
    assert selected_test_tasks == [local_tests.Task("basic_nodes", tuple(ci_tests.selection("basic_nodes")))]


@pytest.mark.parametrize(
    "invalid_plan_arguments",
    [
        [],
        ["quick"],
        ["quick", "--include", "tests/unit/core"],
        ["quick", "--include", "tests/unit/core/test_missing.py"],
        ["quick", "--include", "tests/packaging/test_local_tests.py::"],
        ["quick", "--include", "tests/packaging/test_local_tests.py::test_example["],
        ["targeted"],
        ["targeted", "missing"],
        ["quick", "media"],
        ["targeted", "--include", "tests"],
        ["targeted", "--include", "tests/unit"],
        ["targeted", "--include", "tests/packaging"],
        ["targeted", "--include", "tests/integration"],
        ["targeted", "--include", "tests/contract"],
        ["targeted", "--include", "tests/unit/core::test_example"],
        ["targeted", "--include", "tests/performance"],
        ["public", "assets"],
        ["full", "--include", "tests/integration"],
        ["targeted", "--include", "tests/integration/../performance"],
        ["targeted", "--include", "tests/integration/conftest.py"],
        ["targeted", "--frontend", "tests/performance/unknown.test.ts"],
        ["quick", "--serial", "--include", "tests/packaging/test_local_tests.py"],
    ],
)
def test_invalid_scope_never_expands_to_full(invalid_plan_arguments):
    with pytest.raises(SystemExit) as rejected_plan_error:
        local_tests.plan(invalid_plan_arguments)
    assert rejected_plan_error.value.code == 2


def test_full_preview_is_read_only_and_serial_fallback_is_exclusive(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(local_tests, "ROOT", tmp_path)
    assert local_tests.main(["full", "--plan"]) == 0
    preview_task_names = [preview_output_line.split()[0] for preview_output_line in capsys.readouterr().out.splitlines()]
    assert preview_task_names[:5] == ["inventory", "core", "business", "basic_nodes", "siril"]
    assert {"node", "component", "browser", "build", "policy", "metadata", "lint", "typecheck", "test-types"} <= set(preview_task_names)
    assert "all" not in preview_task_names
    assert not (tmp_path / ".artifact").exists()
    _, serial_test_tasks = local_tests.plan(["public", "--serial"])
    assert [serial_test_task.name for serial_test_task in serial_test_tasks] == ["all"]


@pytest.mark.parametrize(
    "primary_case_ids,secondary_case_ids",
    [(["a"], ["a", "b"]), (["a"], ["other"]), (["a"], []), (["a", "a"], ["b"])],
)
def test_partition_rejects_missing_extra_or_duplicate_cases(primary_case_ids, secondary_case_ids):
    with pytest.raises(ValueError, match="Invalid public split"):
        local_tests.check_partition(["a", "b"], primary_case_ids, secondary_case_ids)


def test_public_workers_isolate_resources_and_propagate_failure(tmp_path, monkeypatch):
    """Run only synthetic tests, including a failed call and a skipped case."""
    fixture_project_root = tmp_path / "project"
    fixture_script_root = fixture_project_root / "scripts"
    fixture_script_root.mkdir(parents=True)
    for worker_script_name in ("pytest_worker.py", "pytest_collection.py"):
        shutil.copyfile(local_tests.ROOT / "scripts" / worker_script_name, fixture_script_root / worker_script_name)
    for business_test_path in ci_tests.BUSINESS:
        (fixture_project_root / business_test_path).mkdir(parents=True)
    workload_test_root = fixture_project_root / "tests/performance"
    workload_test_root.mkdir()
    (workload_test_root / "test_never_collect.py").write_text("raise AssertionError('unexpected workload')\n", encoding="utf-8")
    (fixture_project_root / "tests/test_sample.py").write_text(
        "import pytest\n"
        "@pytest.mark.parametrize('value', [1, 2])\n"
        "def test_primary(value, tmp_path):\n"
        "    if value == 1:\n"
        "        pytest.skip('optional')\n"
        "    assert tmp_path.is_dir()\n",
        encoding="utf-8",
    )
    (fixture_project_root / "tests/integration/services/test_sample.py").write_text(
        "def test_secondary(tmp_path):\n    assert False, 'synthetic failure'\n",
        encoding="utf-8",
    )
    (fixture_project_root / "pytest.ini").write_text("[pytest]\naddopts = --import-mode=importlib\n", encoding="utf-8")
    monkeypatch.setattr(local_tests, "ROOT", fixture_project_root)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    fixture_report_root = tmp_path / "report"
    _, public_test_tasks = local_tests.plan(["public"])
    assert local_tests.run_plan(public_test_tasks, fixture_report_root) == 1
    regression_run_summary = json.loads((fixture_report_root / "summary.json").read_text(encoding="utf-8"))
    assert regression_run_summary["failed_tasks"] == ["business"]
    assert regression_run_summary["counts"] == {"passed": 1, "skipped": 1, "failed": 1, "incomplete": 0}
    assert regression_run_summary["public_partition"] == {"inventory": 3, "core": 2, "business": 1}
    assert 0 < regression_run_summary["public_seconds"] <= regression_run_summary["seconds"]
    assert regression_run_summary["tasks"][0]["collected"] == 3
    with (fixture_report_root / "timings.csv").open(encoding="utf-8-sig", newline="") as timing_file_stream:
        observed_test_rows = list(csv.DictReader(timing_file_stream))
    assert len(observed_test_rows) == 3
    assert {test_case_row["suite"] for test_case_row in observed_test_rows} == {"core", "business"}
    assert all(float(test_case_row["seconds"]) >= 0 for test_case_row in observed_test_rows)
    for test_suite_name in ("core", "business"):
        assert (fixture_report_root / test_suite_name / "cache").is_dir()
    assert not (fixture_project_root / ".venv").exists()


def test_failed_inventory_blocks_both_public_workers(tmp_path, monkeypatch):
    """An incomplete inventory must not authorize either shard to start."""
    invoked_task_names = []

    def record_inventory_failure(planned_test_task, test_output_directory):
        """Report a failed collection without starting any subprocess.

        Args:
            planned_test_task: Planned collection or execution task.
            test_output_directory: Unique report folder for this run.

        Returns:
            Failed task record for the final summary.
        """
        invoked_task_names.append(planned_test_task.name)
        return {"name": planned_test_task.name, "exit": 2}

    monkeypatch.setattr(local_tests, "run_task", record_inventory_failure)
    _, public_test_tasks = local_tests.plan(["public"])
    fixture_report_root = tmp_path / "report"
    assert local_tests.run_plan(public_test_tasks, fixture_report_root) == 1
    assert invoked_task_names == ["inventory"]
    regression_run_summary = json.loads((fixture_report_root / "summary.json").read_text(encoding="utf-8"))
    assert regression_run_summary["failed_tasks"] == ["inventory"]
    assert regression_run_summary["public_partition"] is None
    assert [test_task_record["blocked_by"] for test_task_record in regression_run_summary["tasks"][1:]] == ["inventory", "inventory"]


@pytest.mark.parametrize("selected_test_tier", ["quick", "targeted"])
def test_frontend_reports_only_the_selected_test_file(tmp_path, monkeypatch, selected_test_tier):
    """Check the frontend command and duration conversion without starting a browser."""
    frontend_relative_path = "src/api/example.test.ts"
    frontend_test_path = tmp_path / "src/frontend" / frontend_relative_path
    frontend_test_path.parent.mkdir(parents=True)
    frontend_test_path.touch()
    monkeypatch.setattr(local_tests, "ROOT", tmp_path)
    monkeypatch.setattr(shutil, "which", lambda *tool_search_arguments, **tool_search_options: "pnpm.ps1")
    _, selected_test_tasks = local_tests.plan(
        [selected_test_tier, "--frontend", frontend_relative_path, "--frontend", frontend_relative_path]
    )
    assert [selected_test_task.name for selected_test_task in selected_test_tasks] == ["frontend"]
    fixture_report_root = tmp_path / "report"
    frontend_report_root = fixture_report_root / "frontend"
    frontend_report_root.mkdir(parents=True)
    frontend_test_command = local_tests.command(selected_test_tasks[0], frontend_report_root)
    assert frontend_test_command.count(frontend_relative_path) == 1
    assert f"--outputFile.json={frontend_report_root / 'vitest.json'}" in frontend_test_command
    frontend_report_payload = {
        "testResults": [
            {"name": str(frontend_test_path), "assertionResults": [{"fullName": "renders", "status": "passed", "duration": 125}]}
        ]
    }
    (frontend_report_root / "vitest.json").write_text(json.dumps(frontend_report_payload), encoding="utf-8")
    local_tests.write_timings(selected_test_tasks, fixture_report_root)
    with (fixture_report_root / "timings.csv").open(encoding="utf-8-sig", newline="") as timing_file_stream:
        observed_test_rows = list(csv.DictReader(timing_file_stream))
    assert len(observed_test_rows) == 1
    assert observed_test_rows[0]["file"] == f"src/frontend/{frontend_relative_path}"
    assert observed_test_rows[0]["seconds"] == "0.125"
