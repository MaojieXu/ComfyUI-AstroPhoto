"""Exercise semantic evidence on isolated source fragments with no application imports."""

import ast
import json

import pytest
from scripts import check_standards
from scripts.standards.docstrings import check_docstrings
from scripts.standards.naming import check_callable_name
from scripts.standards.source import inspect_python_source


def collect_semantic_evidence(python_source_text):
    """Pair findings with their evidence level for one standalone production module.

    Args:
        python_source_text: Isolated snippet parsed without importing the application.

    Returns:
        Unique rule and evidence pairs, independent of diagnostic ordering.
    """
    source_module_path = "src/astrophoto/services/example.py"
    parsed_module_tree = ast.parse(python_source_text)
    diagnostic_rule_entries = inspect_python_source(source_module_path, parsed_module_tree)
    diagnostic_rule_entries.extend(check_docstrings(source_module_path, parsed_module_tree))
    return {(rule_diagnostic_entry.rule, rule_diagnostic_entry.evidence) for rule_diagnostic_entry in diagnostic_rule_entries}


def test_shared_storage_actions_reject_unknown_verbs():
    """Keep storage actions discoverable without permitting arbitrary verbs."""
    for function_name in ("reconcile_storage_operation", "resume_storage_operation", "reserve_storage_capacity"):
        assert check_callable_name(function_name) is None
    assert check_callable_name("rerecheck_storage_operation")[0] == "NAM024"


@pytest.mark.parametrize(
    "python_source_text,expected_rule_code,expected_evidence_level",
    [
        ("width_record_value = int(query['width'])", "SEM001", "E0"),
        ("source_object_result = obtain()", "SEM002", "E0"),
        ("from pathlib import Path as FilePath\nartifact_root_record = FilePath('x').resolve()", "SEM003", "E1"),
        ("import threading\noverlapping_threads_record_values = [threading.Thread() for i in range(2)]", "SEM003", "E1"),
        ("import torch\nasset_image_record = torch.from_numpy(samples)", "SEM003", "E1"),
        ("import numpy as np\nasset_image_path = np.zeros((1, 1))", "SEM003", "E1"),
        ("import asyncio\nasset_import_record = asyncio.create_task(work())", "SEM003", "E1"),
        (
            "import concurrent.futures as futures\nasset_import_executor = futures.ThreadPoolExecutor()\nasset_work_record = asset_import_executor.submit(work)",
            "SEM003",
            "E1",
        ),
        ("asset_import_asset_import_count = 0", "SEM004", "E0"),
        ("from time import perf_counter_ns as now\nasset_duration_seconds = now()", "UNT001", "E1"),
        ("import os\nimage_width_pixels = os.stat(path).st_size", "UNT001", "E1"),
        ("from pathlib import Path\nimage_width_pixels = Path('file').stat().st_size", "UNT001", "E1"),
        ("import time\nasset_start_ns = time.monotonic_ns() / 1_000_000", "UNT001", "E1"),
        ("with open('source', 'rb') as source_asset_path: pass", "SEM003", "E1"),
        ("type AssetRecordValue = str", "SEM001", "E0"),
    ],
)
def test_inferred_source_reports_evidence(python_source_text, expected_rule_code, expected_evidence_level):
    assert (expected_rule_code, expected_evidence_level) in collect_semantic_evidence(python_source_text)


@pytest.mark.parametrize(
    "parameter_description_text,expected_rule_code",
    [
        ("Source image width pixels.", "DOC009"),
        ("Value supplied as source image width pixels.", "DOC010"),
    ],
)
def test_parameter_prose_identifies_missing_context(parameter_description_text, expected_rule_code):
    python_source_text = f'''def generate_preview_samples(source_image_width_pixels, source_image_height_pixels):
    """Generate input for rendering tests.

    Args:
        source_image_width_pixels: {parameter_description_text}
        source_image_height_pixels: Number of rows.
    """
    pass'''
    assert expected_rule_code in {diagnostic_rule_code for diagnostic_rule_code, _ in collect_semantic_evidence(python_source_text)}


def test_previously_registered_field_fails_every_scan(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(check_standards, "ROOT", tmp_path)
    module_relative_path = "src/astrophoto/nodes/declarations/parameters.py"
    source_file_path = tmp_path / module_relative_path
    source_file_path.parent.mkdir(parents=True)
    source_file_path.write_text("class Region:\n    width: int", encoding="utf8")
    for _ in range(2):
        assert check_standards.main(["--path", module_relative_path, "--format", "json"]) == 1
        diagnostic_json_report = json.loads(capsys.readouterr().out)
        assert any(
            source_rule_error["symbol"] == "Region.width" and source_rule_error["rule"] == "NAM033"
            for source_rule_error in diagnostic_json_report["errors"]
        )


def test_source_syntax_failure_survives_filter(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(check_standards, "ROOT", tmp_path)
    (tmp_path / "broken_source.py").write_text("def broken(", encoding="utf8")
    assert check_standards.main(["--path", ".", "--rule", "NAM"]) == 1
    assert "ENG001" in capsys.readouterr().out
    assert check_standards.main(["--path", ".", "--summary", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["modules"] == {"broken_source.py": {"files": 1, "ENG": 1}}


def test_inventory_preserves_clean_files(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(check_standards, "ROOT", tmp_path)
    for source_file_name in ("asset_reader.py", "asset_policy.py"):
        (tmp_path / source_file_name).touch()
    inventory_cli_arguments = ["--path", ".", "--path", "asset_policy.py", "--list-files", "--format", "json"]
    assert check_standards.main(inventory_cli_arguments) == 0
    assert json.loads(capsys.readouterr().out) == ["asset_policy.py", "asset_reader.py"]


def test_conflicting_branches_clear_units():
    mixed_clock_source = "import time\nif enabled: sample = time.monotonic_ns()\nelse: sample = time.time()\ncurrent_sample_ms = sample"
    unified_clock_source = mixed_clock_source.replace("time.time()", "time.monotonic_ns()")
    assert ("UNT001", "E1") not in collect_semantic_evidence(mixed_clock_source)
    assert ("UNT001", "E1") in collect_semantic_evidence(unified_clock_source)


@pytest.mark.parametrize(
    "function_summary_text,return_description_text,expected_diagnostic_lines",
    [
        ("Do the work.", "The result.", [2, 4]),
        ("Read the selected image.", "Decoded image pixels.", []),
    ],
)
def test_boilerplate_prose_identifies_affected_section(function_summary_text, return_description_text, expected_diagnostic_lines):
    python_source_text = f'''def read_selected_image():
    """{function_summary_text}

    Returns:
        {return_description_text}
    """
    return pixels
'''
    documentation_rule_diagnostics = check_docstrings("src/library/images.py", ast.parse(python_source_text))
    assert [
        (reported_rule_diagnostic.symbol, reported_rule_diagnostic.line, reported_rule_diagnostic.evidence)
        for reported_rule_diagnostic in documentation_rule_diagnostics
        if reported_rule_diagnostic.rule == "DOC015"
    ] == [("read_selected_image", expected_line_number, "E0") for expected_line_number in expected_diagnostic_lines]
