"""Verify the CLI and historical finding budget against isolated project files."""

import json

import pytest
from scripts import check_standards
from scripts.standards.baseline import BASELINE, finding_signature, read_legacy_signatures, remaining_findings
from scripts.standards.diagnostics import Diagnostic


def test_history_matches_occurrences_without_line_numbers():
    previous_source_file = "tests/unit/test_asset.py"
    historical_rule_record = Diagnostic(previous_source_file, 1, "NAM003", "load_asset_image.session", "Unknown session")
    moved_rule_record = Diagnostic(previous_source_file, 9, "NAM003", "load_asset_image.session", "Unknown session")
    new_owner_record = Diagnostic(previous_source_file, 2, "NAM003", "load_next_image.session", "Unknown session")
    module_history_map = {previous_source_file: [finding_signature(historical_rule_record)]}
    current_rule_records = [moved_rule_record, new_owner_record, moved_rule_record]
    assert list(remaining_findings(current_rule_records, module_history_map)) == [new_owner_record, moved_rule_record]


@pytest.mark.parametrize(
    "core_module_path", ["src/astrophoto/core/new.py", "tests/unit/core/test_example.py", "tests/integration/core/test_example.py"]
)
def test_core_ignores_matching_history(tmp_path, core_module_path):
    invalid_core_finding = Diagnostic(core_module_path, 3, "NAM022", "load_image", "Missing qualifier")
    invalid_history_map = {core_module_path: [finding_signature(invalid_core_finding)]}
    (tmp_path / BASELINE).parent.mkdir(parents=True)
    (tmp_path / BASELINE).write_text(json.dumps(invalid_history_map), encoding="utf8")
    with pytest.raises(ValueError):
        read_legacy_signatures(tmp_path)
    assert list(remaining_findings([invalid_core_finding], invalid_history_map)) == [invalid_core_finding]


def test_cli_finds_untracked_module_and_reports_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(check_standards, "ROOT", tmp_path)
    (tmp_path / BASELINE).parent.mkdir(parents=True)
    (tmp_path / BASELINE).write_text("{}", encoding="utf8")
    isolated_module_path = tmp_path / "src/astrophoto/core/io.py"
    isolated_module_path.parent.mkdir(parents=True)
    isolated_module_path.write_text("def load_image(): pass", encoding="utf8")
    command_line_options = ["--path", "src", "--format", "json", "--rule", "NAM022"]
    assert check_standards.main(command_line_options) == 1
    diagnostic_json_document = json.loads(capsys.readouterr().out)
    assert diagnostic_json_document["files"] == 1
    assert [entry_rule_record["rule"] for entry_rule_record in diagnostic_json_document["errors"]] == ["NAM022"]
    isolated_module_path.write_text("def load_asset_image(): pass", encoding="utf8")
    assert check_standards.main(command_line_options) == 0
    isolated_module_path.write_text("def (", encoding="utf8")
    assert check_standards.main(command_line_options) == 1


@pytest.mark.parametrize("invalid_cli_arguments", [["--rule", "NAM999"], ["--path", "no_such_folder"], ["--path", ".."]])
def test_bad_cli_selection_fails(invalid_cli_arguments):
    with pytest.raises(SystemExit) as captured_cli_exception:
        check_standards.main(invalid_cli_arguments)
    assert captured_cli_exception.value.code == 2
