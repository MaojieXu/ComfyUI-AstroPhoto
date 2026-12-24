"""Verify translation parity and exact incremental protection against inline copy."""

import json
import re

import pytest
from scripts.check_i18n import BASELINE, CORE_LOCALES, FRONTEND_LOCALES, check_i18n


@pytest.fixture
def project(tmp_path):
    """Prepare only the three mandatory pairs in an isolated repository."""
    for lang, workbench in (("en", "en"), ("zh-CN", "zh")):
        for path in (FRONTEND_LOCALES / f"{workbench}.json", CORE_LOCALES / lang / "errors.json", CORE_LOCALES / lang / "dialogs.json"):
            target = tmp_path / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('{"title":"Open {name}"}', encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("text", "code"),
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
def test_invalid_translation_identifies_catalog_and_rule(project, text, code):
    (project / FRONTEND_LOCALES / "zh.json").write_text(text, encoding="utf-8")

    issues = check_i18n(project)

    assert any(issue.startswith(f"{code} {FRONTEND_LOCALES.as_posix()}/zh.json:") for issue in issues)


def test_nested_software_help_requires_a_pair_but_can_have_different_list_lengths(project):
    directory = project / "src/astrophoto_software/example/i18n"
    english = directory / "en/stretch/example.json"
    chinese = directory / "zh-CN/stretch/example.json"
    english.parent.mkdir(parents=True)
    english.write_text('{"parameters":{"tips":["Check {value}", "Inspect output"]}}', encoding="utf-8")
    assert any("zh-CN/stretch/example.json" in issue for issue in check_i18n(project))

    chinese.parent.mkdir(parents=True)
    chinese.write_text('{"parameters":{"tips":["检查 {value} 及输出"]}}', encoding="utf-8")

    assert check_i18n(project) == []


@pytest.mark.parametrize(
    ("source", "text"),
    [
        ("astrophoto/dialog.py", 'pick_source("file", "Select a file")'),
        ("astrophoto/dialog.py", 'message = "文案" if language == "zh" else "Copy"'),
        ("astrophoto_software/example/node.py", 'label = Text("Value", "值")'),
        ("frontend/src/notice.ts", "notify('Choose an image')"),
        ("frontend/src/notice.ts", "const name = zh ? '选择' : 'Select'"),
        ("frontend/src/label.vue", '<input placeholder="Search">'),
        ("frontend/src/label.vue", "<button>Save</button>"),
    ],
)
def test_new_inline_copy_in_product_code_reports_source_line(project, source, text):
    path = project / "src" / source
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n" + text, encoding="utf-8")

    (issue,) = check_i18n(project)

    assert issue.startswith(f"I18N003 src/{source}:2:")


def test_same_file_baseline_does_not_allow_extra_or_changed_copy(project):
    path = project / "src/astrophoto/dialog.py"
    line = 'label = Text("Value", "值")\n'
    path.write_text(line, encoding="utf-8")
    signature = re.search(r"\[(\w+)\]$", check_i18n(project)[0])[1]
    (project / BASELINE).parent.mkdir()
    (project / BASELINE).write_text(json.dumps({"src/astrophoto/dialog.py": signature}), encoding="utf-8")
    path.write_text("\n" + line, encoding="utf-8")
    assert check_i18n(project) == []

    path.write_text(line + line + line.replace("Value", "Label"), encoding="utf-8")

    assert len(check_i18n(project)) == 2


def test_internal_diagnostics_and_translation_calls_are_allowed(project):
    (project / "src/astrophoto/example.py").write_text(
        '"""Select a source."""\nlogger.info("asset.loaded")\nlabel = translate("dialogs.select_source")\n', encoding="utf-8"
    )
    (project / "src/frontend/src/notice.ts").write_text("// 说明\nnotify(t('label'))", encoding="utf-8")
    (project / "src/frontend/src/notice.test.ts").write_text("notify('Test only')", encoding="utf-8")

    assert check_i18n(project) == []
