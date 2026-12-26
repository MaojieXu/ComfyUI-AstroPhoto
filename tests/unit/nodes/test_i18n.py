"""Verify bilingual node resource loading and failure diagnostics."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from astrophoto.nodes import (
    LocalizedTextValue,
    NodeInputPort,
    NodeParameterDescriptor,
    load_localized_node_catalog,
)


def write_bilingual_resource_pair(
    resource_root_path: Path,
    relative_resource_path: Path,
    english_resource_document: dict[str, object],
    chinese_resource_document: dict[str, object],
) -> None:
    """Write matching English and Chinese resource documents into a fixture root.

    Args:
        resource_root_path: Temporary Software resource root.
        relative_resource_path: Locale-independent resource path.
        english_resource_document: English document to serialize.
        chinese_resource_document: Chinese document to serialize.
    """
    for language_directory_name, localized_resource_document in (
        ("en", english_resource_document),
        ("zh-CN", chinese_resource_document),
    ):
        resource_file_path = resource_root_path / "i18n" / language_directory_name / relative_resource_path
        resource_file_path.parent.mkdir(parents=True, exist_ok=True)
        resource_file_path.write_text(
            json.dumps(localized_resource_document, ensure_ascii=False),
            encoding="utf-8",
        )


def create_localized_choice_parameter(localized_choice_help):
    """Create the choice parameter used to verify localized help wiring.

    Args:
        localized_choice_help: Loaded localized help record for the choice parameter.
    """
    return NodeParameterDescriptor.create_choice_parameter(
        "mode",
        localized_help_record=localized_choice_help,
        default_parameter_value="first",
        choice_option_values=("first", "second"),
    )


@pytest.mark.parametrize(
    "node_parameter_factory, factory_keyword_arguments",
    [
        (NodeParameterDescriptor.create_boolean_parameter, {"is_default_parameter_value": True}),
        (NodeParameterDescriptor.create_integer_parameter, {"default_parameter_value": 2}),
        (NodeParameterDescriptor.create_float_parameter, {"default_parameter_value": 2}),
        (NodeParameterDescriptor.create_choice_parameter, {"default_parameter_value": "first", "choice_option_values": ("first",)}),
        (NodeParameterDescriptor.create_rectangle_parameter, {}),
        (NodeParameterDescriptor.create_points_parameter, {}),
        (NodeParameterDescriptor.create_regions_parameter, {}),
    ],
)
def test_parameter_help_preserves_direct_overrides(node_parameter_factory, factory_keyword_arguments):
    declared_parameter_label = LocalizedTextValue("Amount", "数量")
    declared_parameter_description = LocalizedTextValue("Direct", "直接说明")
    localized_help_record = SimpleNamespace(
        label=LocalizedTextValue("Default", "默认"),
        description=LocalizedTextValue("Fallback", "备用说明"),
        summary=LocalizedTextValue("Summary", "摘要"),
        tips=(LocalizedTextValue("Tip", "提示"),),
    )
    if not factory_keyword_arguments:
        factory_keyword_arguments = {
            "relative_input_port": NodeInputPort.create_image_input("source", port_display_label=declared_parameter_label)
        }
    declared_node_parameter = node_parameter_factory(
        "amount",
        parameter_display_label=declared_parameter_label,
        parameter_description_text=declared_parameter_description,
        localized_help_record=localized_help_record,
        **factory_keyword_arguments,
    )
    assert declared_node_parameter.parameter_display_label is declared_parameter_label
    assert declared_node_parameter.parameter_description_text is declared_parameter_description
    assert declared_node_parameter.parameter_summary_text is localized_help_record.summary
    assert declared_node_parameter.parameter_tip_texts == localized_help_record.tips
    assert declared_node_parameter.option_display_labels == ()


def test_loader_builds_node_catalog_and_parameter_help(tmp_path: Path):
    """Resolve nested Text fields and structured parameter help from both locales."""
    node_module_path = tmp_path / "nodes" / "stretch" / "example.py"
    node_module_path.parent.mkdir(parents=True)
    node_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    write_bilingual_resource_pair(
        tmp_path,
        Path("stretch/example.json"),
        {
            "title": "Stretch Example",
            "category": "Stretch",
            "description": "Example node.",
            "inputs": {"image": "Image"},
            "outputs": {"result": "Result"},
            "parameters": {
                "mode": {
                    "label": "Mode",
                    "summary": "Choose one mode.",
                    "description": "Detailed mode help.",
                    "tips": ["Compare both modes."],
                    "options": {"first": "First", "second": "Second"},
                }
            },
        },
        {
            "title": "拉伸示例",
            "category": "拉伸",
            "description": "示例节点。",
            "inputs": {"image": "图像"},
            "outputs": {"result": "结果"},
            "parameters": {
                "mode": {
                    "label": "模式",
                    "summary": "选择一种模式。",
                    "description": "模式详细说明。",
                    "tips": ["比较两种模式。"],
                    "options": {"first": "第一", "second": "第二"},
                }
            },
        },
    )

    loaded_node_catalog = load_localized_node_catalog(node_module_path)
    parameter_help_record = loaded_node_catalog.parameters.mode
    declared_choice_parameter = create_localized_choice_parameter(parameter_help_record)

    assert loaded_node_catalog.title == LocalizedTextValue("Stretch Example", "拉伸示例")
    assert loaded_node_catalog.inputs.image == LocalizedTextValue("Image", "图像")
    assert declared_choice_parameter.parameter_display_label == LocalizedTextValue("Mode", "模式")
    assert declared_choice_parameter.parameter_summary_text == LocalizedTextValue("Choose one mode.", "选择一种模式。")
    assert declared_choice_parameter.parameter_description_text == LocalizedTextValue("Detailed mode help.", "模式详细说明。")
    assert declared_choice_parameter.parameter_tip_texts == (LocalizedTextValue("Compare both modes.", "比较两种模式。"),)
    assert declared_choice_parameter.option_display_labels == (
        LocalizedTextValue("First", "第一"),
        LocalizedTextValue("Second", "第二"),
    )


def test_loader_reads_bundle_resource_from_software_root(tmp_path: Path):
    """Read bundle metadata when no nodes directory exists."""
    bundle_module_path = tmp_path / "bundle.py"
    bundle_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    write_bilingual_resource_pair(
        tmp_path,
        Path("bundle.json"),
        {"name": "Example", "description": "Example software."},
        {"name": "示例", "description": "示例软件。"},
    )

    loaded_bundle_catalog = load_localized_node_catalog(bundle_module_path)

    assert loaded_bundle_catalog.name == LocalizedTextValue("Example", "示例")
    assert loaded_bundle_catalog.description == LocalizedTextValue("Example software.", "示例软件。")


def test_loader_rejects_missing_chinese_resource(tmp_path: Path):
    """Fail when one required locale resource is absent."""
    node_module_path = tmp_path / "nodes" / "example.py"
    node_module_path.parent.mkdir(parents=True)
    node_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    english_resource_path = tmp_path / "i18n" / "en" / "example.json"
    english_resource_path.parent.mkdir(parents=True)
    english_resource_path.write_text('{"title":"Example"}', encoding="utf-8")

    with pytest.raises(ValueError, match="Missing translation resource"):
        load_localized_node_catalog(node_module_path)


def test_loader_rejects_language_key_mismatch(tmp_path: Path):
    """Fail instead of falling back when locale key sets diverge."""
    node_module_path = tmp_path / "nodes" / "example.py"
    node_module_path.parent.mkdir(parents=True)
    node_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    write_bilingual_resource_pair(
        tmp_path,
        Path("example.json"),
        {"name": "Example", "description": "Example software."},
        {"name": "示例", "extra": "额外字段"},
    )

    with pytest.raises(ValueError, match="Translation key mismatch"):
        load_localized_node_catalog(node_module_path)


def test_loader_rejects_duplicate_json_key(tmp_path: Path):
    """Reject duplicate JSON keys rather than silently overwriting copy."""
    node_module_path = tmp_path / "nodes" / "example.py"
    node_module_path.parent.mkdir(parents=True)
    node_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    raw_resource_text = '{"name":"First","name":"Second","description":"Example"}'
    for language_directory_name in ("en", "zh-CN"):
        resource_file_path = tmp_path / "i18n" / language_directory_name / "example.json"
        resource_file_path.parent.mkdir(parents=True, exist_ok=True)
        resource_file_path.write_text(raw_resource_text, encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate translation key"):
        load_localized_node_catalog(node_module_path)


def test_loader_rejects_unknown_resource_field(tmp_path: Path):
    """Reject resource fields outside the published node schema."""
    node_module_path = tmp_path / "nodes" / "example.py"
    node_module_path.parent.mkdir(parents=True)
    node_module_path.write_text('"""Fixture."""\n', encoding="utf-8")
    invalid_resource_document = {
        "title": "Example",
        "description": "Example node.",
        "inputs": {},
        "outputs": {},
        "parameters": {},
        "unexpected": "value",
    }
    write_bilingual_resource_pair(
        tmp_path,
        Path("example.json"),
        invalid_resource_document,
        invalid_resource_document,
    )

    with pytest.raises(ValueError, match="Invalid node resource fields"):
        load_localized_node_catalog(node_module_path)
