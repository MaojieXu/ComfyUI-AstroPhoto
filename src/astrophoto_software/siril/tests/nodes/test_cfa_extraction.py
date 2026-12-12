import asyncio

import pytest


@pytest.mark.parametrize(
    ("node_id", "outputs"),
    [
        ("AstroPhotoSiril_extract_Green", [("image_result", "IMAGE_PATH"), ("folder_result", "FOLDER_PATH")]),
        ("AstroPhotoSirilExtractHa", [("image_result", "IMAGE_PATH"), ("folder_result", "FOLDER_PATH")]),
        ("AstroPhotoSiril_extract_HaOIII", [("ha_image_result", "IMAGE_PATH"), ("oiii_image_result", "IMAGE_PATH"), ("ha_folder_result", "FOLDER_PATH"), ("oiii_folder_result", "FOLDER_PATH")]),
    ],
)
def test_cfa_extraction_node_contract(extension, node_id, outputs):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    classes = asyncio.run(plugin.get_node_list())
    schema = next(node.define_schema() for node in classes if node.define_schema().node_id == node_id)
    assert [(item.id, item.io_type) for item in schema.inputs[:2]] == [("image_path", "IMAGE_PATH"), ("folder_path", "FOLDER_PATH")]
    assert all(item.options.get("optional") for item in schema.inputs[:2])
    assert [(item.id, item.io_type) for item in schema.outputs] == outputs
    assert schema.category == "AstroPhoto/Siril/01 Preprocessing/03 CFA Signals and Channels"
