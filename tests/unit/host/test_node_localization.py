"""Verify host-only node translation projection and resource merging."""

import json
from pathlib import Path

from tests.support.nodes.declarations import DECLARATION_EXAMPLE_BUNDLE

from astrophoto.host.nodes.localization import build_node_locale_entry, export_node_locales
from astrophoto.nodes import register_software_bundles


def test_locale_projection_uses_summary_tooltip_and_field_names():
    """Project declared labels and short help without touching ComfyUI itself."""
    registered_declaration_entries = register_software_bundles(DECLARATION_EXAMPLE_BUNDLE)
    translated_node_entry = build_node_locale_entry(registered_declaration_entries[1])
    projected_input_fields = translated_node_entry["inputs"]

    assert translated_node_entry["display_name"] == "声明变换"
    assert translated_node_entry["outputs"] == {"0": {"name": "结果"}}
    assert isinstance(projected_input_fields, dict)
    assert projected_input_fields["image"] == {"name": "图像"}
    assert projected_input_fields["factor"]["name"] == "系数"
    assert projected_input_fields["factor"]["tooltip"] == "应用于输入图像的缩放系数。"


def test_locale_export_preserves_unrelated_existing_entries(tmp_path: Path):
    """Merge generated entries while retaining translations owned elsewhere."""
    translation_target_path = tmp_path / "nodeDefs.json"
    existing_translation_entry = {"UnrelatedNode": {"display_name": "保留"}}
    translation_target_path.write_text(
        json.dumps(existing_translation_entry, ensure_ascii=False),
        encoding="utf-8",
    )

    export_node_locales(translation_target_path, DECLARATION_EXAMPLE_BUNDLE)
    exported_translation_document = json.loads(translation_target_path.read_text(encoding="utf-8"))

    assert exported_translation_document["UnrelatedNode"] == existing_translation_entry["UnrelatedNode"]
    assert exported_translation_document["AstroPhotoDeclarationTransform"]["display_name"] == "声明变换"
