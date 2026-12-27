"""Verify translation parity and exact incremental protection against inline copy."""

import json
import re

import pytest
from scripts.check_i18n import (
    BASELINE,
    CORE_LOCALES,
    FRONTEND_LOCALES,
    _check_resource_coverage,
    check_i18n,
)


@pytest.fixture
def isolated_repository_root(tmp_path):
    """Prepare only the three mandatory pairs in an isolated repository.

    Args:
        tmp_path: Pytest temporary root for the synthetic repository.
    """
    for translation_language_code, frontend_workbench_code in (
        ("en", "en"),
        ("zh-CN", "zh"),
    ):
        for locale_relative_path in (
            FRONTEND_LOCALES / f"{frontend_workbench_code}.json",
            CORE_LOCALES / translation_language_code / "errors.json",
            CORE_LOCALES / translation_language_code / "dialogs.json",
        ):
            temporary_locale_path = tmp_path / locale_relative_path
            temporary_locale_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_locale_path.write_text(
                '{"title":"Open {name}"}',
                encoding="utf-8",
            )
    return tmp_path


@pytest.mark.parametrize(
    ("invalid_catalog_text", "expected_diagnostic_code"),
    [
        ('{"title":"Changed {file}"}', "I18N002"),
        ('{"heading":"Open {name}"}', "I18N002"),
        ('{"title":"Open", "title":"Open {name}"}', "I18N001"),
        ('{"title":" "}', "I18N001"),
        ('{"title":[""]}', "I18N001"),
        ('{"title":null}', "I18N001"),
        ("{", "I18N001"),
    ],
)
def test_invalid_translation_identifies_catalog_and_rule(
    isolated_repository_root,
    invalid_catalog_text,
    expected_diagnostic_code,
):
    (isolated_repository_root / FRONTEND_LOCALES / "zh.json").write_text(
        invalid_catalog_text,
        encoding="utf-8",
    )

    reported_i18n_issues = check_i18n(isolated_repository_root)

    assert any(
        reported_diagnostic_text.startswith(f"{expected_diagnostic_code} {FRONTEND_LOCALES.as_posix()}/zh.json:")
        for reported_diagnostic_text in reported_i18n_issues
    )


def test_nested_software_help_requires_pair_with_independent_list_lengths(
    isolated_repository_root,
):
    software_locale_directory = isolated_repository_root / "src/astrophoto_software/example/i18n"
    english_locale_resource_path = software_locale_directory / "en/stretch/example.json"
    chinese_locale_resource_path = software_locale_directory / "zh-CN/stretch/example.json"
    english_locale_resource_path.parent.mkdir(parents=True)
    english_locale_resource_path.write_text(
        '{"parameters":{"tips":["Check {value}", "Inspect output"]}}',
        encoding="utf-8",
    )
    assert any(
        "zh-CN/stretch/example.json" in reported_diagnostic_text for reported_diagnostic_text in check_i18n(isolated_repository_root)
    )

    chinese_locale_resource_path.parent.mkdir(parents=True)
    chinese_locale_resource_path.write_text(
        '{"parameters":{"tips":["检查 {value} 及输出"]}}',
        encoding="utf-8",
    )

    assert check_i18n(isolated_repository_root) == []


@pytest.mark.parametrize(
    ("source_relative_path", "inline_copy_source_text"),
    [
        ("astrophoto/dialog.py", 'pick_source("file", "Select a file")'),
        ("astrophoto/dialog.py", 'message = "文案" if language == "zh" else "Copy"'),
        ("astrophoto_software/example/node.py", 'label = LocalizedTextValue("Value", "值")'),
        ("frontend/src/notice.ts", "notify('Choose an image')"),
        ("frontend/src/notice.ts", "const name = zh ? '选择' : 'Select'"),
        ("frontend/src/label.vue", '<input placeholder="Search">'),
        ("frontend/src/label.vue", "<button>Save</button>"),
    ],
)
def test_new_inline_copy_in_product_code_reports_source_line(
    isolated_repository_root,
    source_relative_path,
    inline_copy_source_text,
):
    source_file_path = isolated_repository_root / "src" / source_relative_path
    source_file_path.parent.mkdir(parents=True, exist_ok=True)
    source_file_path.write_text(
        "\n" + inline_copy_source_text,
        encoding="utf-8",
    )

    (reported_diagnostic_text,) = check_i18n(isolated_repository_root)

    assert reported_diagnostic_text.startswith(f"I18N003 src/{source_relative_path}:2:")


def test_same_file_baseline_does_not_allow_extra_or_changed_copy(
    isolated_repository_root,
):
    source_file_path = isolated_repository_root / "src/astrophoto/dialog.py"
    baseline_source_line = 'label = LocalizedTextValue("Value", "值")\n'
    source_file_path.write_text(baseline_source_line, encoding="utf-8")
    baseline_copy_signature = re.search(
        r"\[(\w+)\]$",
        check_i18n(isolated_repository_root)[0],
    )[1]
    (isolated_repository_root / BASELINE).parent.mkdir()
    (isolated_repository_root / BASELINE).write_text(
        json.dumps({"src/astrophoto/dialog.py": baseline_copy_signature}),
        encoding="utf-8",
    )
    source_file_path.write_text(
        "\n" + baseline_source_line,
        encoding="utf-8",
    )
    assert check_i18n(isolated_repository_root) == []

    source_file_path.write_text(
        baseline_source_line + baseline_source_line + baseline_source_line.replace("Value", "Label"),
        encoding="utf-8",
    )

    assert len(check_i18n(isolated_repository_root)) == 2


def test_internal_diagnostics_and_translation_calls_are_allowed(
    isolated_repository_root,
):
    (isolated_repository_root / "src/astrophoto/example.py").write_text(
        '"""Select a source."""\nlogger.info("asset.loaded")\nlabel = translate("dialogs.select_source")\n', encoding="utf-8"
    )
    (isolated_repository_root / "src/frontend/src/notice.ts").write_text(
        "// 说明\nnotify(t('label'))",
        encoding="utf-8",
    )
    (isolated_repository_root / "src/frontend/src/notice.test.ts").write_text(
        "notify('Test only')",
        encoding="utf-8",
    )

    assert check_i18n(isolated_repository_root) == []


def test_resource_coverage_rejects_missing_node_mirror(tmp_path):
    """Report a missing locale mirror for a declared production node."""
    source_file_path = tmp_path / "src/astrophoto_software/example/nodes/stretch/example.py"
    source_file_path.parent.mkdir(parents=True)
    source_file_path.write_text(
        "from astrophoto.nodes import HostNodeDefinition\nEXAMPLE_NODE_DEFINITION = HostNodeDefinition('Example')\n",
        encoding="utf-8",
    )

    resource_coverage_issues = list(_check_resource_coverage(tmp_path))

    assert any("missing resource mirror" in resource_coverage_issue for resource_coverage_issue in resource_coverage_issues)
    assert any("example/i18n/en/stretch/example.json" in resource_coverage_issue for resource_coverage_issue in resource_coverage_issues)


def test_resource_coverage_accepts_matching_bilingual_mirror(tmp_path):
    """Accept one production node with both locale mirror files."""
    source_file_path = tmp_path / "src/astrophoto_software/example/nodes/stretch/example.py"
    source_file_path.parent.mkdir(parents=True)
    source_file_path.write_text(
        "from astrophoto.nodes import HostNodeDefinition\nEXAMPLE_NODE_DEFINITION = HostNodeDefinition('Example')\n",
        encoding="utf-8",
    )
    for language_directory_name in ("en", "zh-CN"):
        resource_file_path = tmp_path / "src/astrophoto_software/example/i18n" / language_directory_name / "stretch/example.json"
        resource_file_path.parent.mkdir(parents=True)
        resource_file_path.write_text("{}", encoding="utf-8")

    assert list(_check_resource_coverage(tmp_path)) == []


def test_node_declarations_accept_inline_bilingual_copy(isolated_repository_root):
    """Accept inline node titles and still reject missing or mismatched translations."""
    source_file_path = isolated_repository_root / "src/astrophoto_software/example/nodes/asset.py"
    source_file_path.parent.mkdir(parents=True)
    source_file_path.write_text(
        'NODE = HostNodeDefinition("Example", LocalizedTextValue("Image {name}", "图像 {name}"))\n',
        encoding="utf-8",
    )
    assert check_i18n(isolated_repository_root) == []
    source_file_path.write_text(
        'NODE = HostNodeDefinition("Example", LocalizedTextValue("Image {name}", "图像"))\n',
        encoding="utf-8",
    )
    assert any("I18N003" in reported_i18n_issue for reported_i18n_issue in check_i18n(isolated_repository_root))
    source_file_path.write_text(
        'NODE = create_frame_definition(title={"en": "Image", "zh": ""})\n',
        encoding="utf-8",
    )
    assert any("I18N003" in reported_i18n_issue for reported_i18n_issue in check_i18n(isolated_repository_root))
